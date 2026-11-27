from celery import shared_task
from django.db.models import Count, Q
from django.utils import timezone

from .cache import (
    invalidate_accountants_cache,
    set_accountants_summary,
)
from .models import Accountant, AccountantAssignment, AccountingFirm


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def expire_stale_assignments_task(self) -> dict:
    """Deactivates active assignments whose end_date has passed."""
    today = timezone.localdate()
    stale_qs = AccountantAssignment.objects.filter(
        is_active=True,
        end_date__isnull=False,
        end_date__lt=today,
    )
    updated_count = stale_qs.update(is_active=False, updated_at=timezone.now())

    if updated_count > 0:
        invalidate_accountants_cache()
        refresh_accountants_summary_task.delay()

    return {"expired_assignments": updated_count, "checked_date": str(today)}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def audit_accountants_compliance_task(self) -> dict:
    """Audits firms and accountants for missing licenses, inactive firms, or overlapping roles."""
    external_missing_license = list(
        Accountant.objects.filter(
            is_active=True,
            employment_type__in=[
                Accountant.EmploymentType.EXTERNAL_FIRM,
                Accountant.EmploymentType.FREELANCE,
            ],
            license_number="",
        ).values_list("employee_code", flat=True)
    )

    active_on_hold_firms = list(
        AccountingFirm.objects.filter(
            is_active=True,
            status__in=[
                AccountingFirm.FirmStatus.ON_HOLD,
                AccountingFirm.FirmStatus.INACTIVE,
            ],
        ).values_list("firm_code", flat=True)
    )

    duplicate_active_roles = list(
        AccountantAssignment.objects.filter(is_active=True)
        .values("content_type_id", "object_id", "role")
        .annotate(total=Count("id"))
        .filter(total__gt=1)
    )

    return {
        "external_missing_license_codes": external_missing_license,
        "non_active_firms_codes": active_on_hold_firms,
        "duplicate_active_role_groups": len(duplicate_active_roles),
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def refresh_accountants_summary_task(self) -> dict:
    """Recomputes and stores aggregated accountant & firm metrics in cache."""
    firms_stats = AccountingFirm.objects.aggregate(
        total_firms=Count("id"),
        active_firms=Count(
            "id", filter=Q(is_active=True, status=AccountingFirm.FirmStatus.ACTIVE)
        ),
    )

    accountants_stats = Accountant.objects.aggregate(
        total_accountants=Count("id"),
        active_accountants=Count("id", filter=Q(is_active=True)),
        internal_count=Count(
            "id",
            filter=Q(
                is_active=True, employment_type=Accountant.EmploymentType.INTERNAL
            ),
        ),
        external_count=Count(
            "id",
            filter=Q(
                is_active=True,
                employment_type__in=[
                    Accountant.EmploymentType.EXTERNAL_FIRM,
                    Accountant.EmploymentType.FREELANCE,
                ],
            ),
        ),
    )

    assignments_stats = AccountantAssignment.objects.aggregate(
        active_assignments=Count("id", filter=Q(is_active=True)),
        expired_pending_review=Count(
            "id",
            filter=Q(
                is_active=True,
                end_date__isnull=False,
                end_date__lt=timezone.localdate(),
            ),
        ),
    )

    summary = {
        **firms_stats,
        **accountants_stats,
        **assignments_stats,
        "computed_at": timezone.now().isoformat(),
    }
    set_accountants_summary(summary)
    return summary


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def sync_accountant_cache_task(
    self,
    accountant_id: int | None = None,
    firm_id: int | None = None,
    content_type_id: int | None = None,
    object_id: int | None = None,
) -> None:
    """Invalidates affected cache keys and refreshes summary after write operations."""
    invalidate_accountants_cache(
        accountant_id=accountant_id,
        firm_id=firm_id,
        content_type_id=content_type_id,
        object_id=object_id,
    )
    refresh_accountants_summary_task.delay()
