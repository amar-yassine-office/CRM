from datetime import timedelta
from decimal import Decimal

from celery import shared_task
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .cache import invalidate_warranty_cache, set_warranty_summary
from .models import DeviceUnit, WarrantyClaim, WarrantyPolicy


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def expire_warranties_task(self) -> dict:
    """Marks active warranties as expired when warranty_end_date is earlier than today."""
    today = timezone.localdate()
    expired_qs = DeviceUnit.objects.filter(
        warranty_status=DeviceUnit.WarrantyStatus.ACTIVE,
        warranty_end_date__isnull=False,
        warranty_end_date__lt=today,
    )
    updated_count = expired_qs.update(
        warranty_status=DeviceUnit.WarrantyStatus.EXPIRED,
        updated_at=timezone.now(),
    )

    if updated_count > 0:
        invalidate_warranty_cache()
        refresh_warranty_summary_task.delay()

    return {"expired_warranties": updated_count, "checked_date": str(today)}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def audit_warranty_claims_task(self) -> dict:
    """Audits open claims that are aging or attached to expired warranties."""
    stale_cutoff = timezone.now() - timedelta(days=7)

    aging_open_claims = list(
        WarrantyClaim.objects.filter(
            status__in=[
                WarrantyClaim.ClaimStatus.OPEN,
                WarrantyClaim.ClaimStatus.IN_REVIEW,
            ],
            created_at__lte=stale_cutoff,
        ).values_list("claim_number", flat=True)
    )

    claims_on_expired_warranty = list(
        WarrantyClaim.objects.filter(
            status__in=[
                WarrantyClaim.ClaimStatus.OPEN,
                WarrantyClaim.ClaimStatus.IN_REVIEW,
                WarrantyClaim.ClaimStatus.APPROVED,
            ],
            is_covered_by_warranty=True,
            device__warranty_status=DeviceUnit.WarrantyStatus.EXPIRED,
        ).values_list("claim_number", flat=True)
    )

    return {
        "aging_open_claim_numbers": aging_open_claims,
        "claims_on_expired_warranty_numbers": claims_on_expired_warranty,
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def refresh_warranty_summary_task(self) -> dict:
    """Recomputes and stores warranty & claims summary metrics in cache."""
    device_stats = DeviceUnit.objects.aggregate(
        total_devices=Count("id"),
        active_warranty_devices=Count(
            "id",
            filter=Q(is_active=True, warranty_status=DeviceUnit.WarrantyStatus.ACTIVE),
        ),
        expired_warranty_devices=Count(
            "id",
            filter=Q(warranty_status=DeviceUnit.WarrantyStatus.EXPIRED),
        ),
    )

    claim_stats = WarrantyClaim.objects.aggregate(
        total_claims=Count("id"),
        open_claims=Count(
            "id",
            filter=Q(
                status__in=[
                    WarrantyClaim.ClaimStatus.OPEN,
                    WarrantyClaim.ClaimStatus.IN_REVIEW,
                    WarrantyClaim.ClaimStatus.APPROVED,
                ]
            ),
        ),
        resolved_claims=Count(
            "id",
            filter=Q(
                status__in=[
                    WarrantyClaim.ClaimStatus.RESOLVED,
                    WarrantyClaim.ClaimStatus.CLOSED,
                ]
            ),
        ),
        estimated_claims_cost=Sum("estimated_cost"),
    )

    summary = {
        "total_devices": device_stats["total_devices"] or 0,
        "active_warranty_devices": device_stats["active_warranty_devices"] or 0,
        "expired_warranty_devices": device_stats["expired_warranty_devices"] or 0,
        "total_claims": claim_stats["total_claims"] or 0,
        "open_claims": claim_stats["open_claims"] or 0,
        "resolved_claims": claim_stats["resolved_claims"] or 0,
        "estimated_claims_cost": str(
            claim_stats["estimated_claims_cost"] or Decimal("0.00")
        ),
        "active_policies": WarrantyPolicy.objects.filter(is_active=True).count(),
        "computed_at": timezone.now().isoformat(),
    }
    set_warranty_summary(summary)
    return summary


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def sync_warranty_cache_task(
    self,
    device_id: int | None = None,
    technician_id: int | None = None,
) -> None:
    """Invalidates affected warranty cache keys and refreshes summary."""
    device = (
        DeviceUnit.objects.filter(pk=device_id).first()
        if device_id is not None
        else None
    )
    invalidate_warranty_cache(device=device, technician_id=technician_id)
    refresh_warranty_summary_task.delay()
