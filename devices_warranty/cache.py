from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.cache import cache
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import DeviceUnit, WarrantyClaim, WarrantyPolicy

DEFAULT_TIMEOUT = 60 * 15  # 15 minutes
SUMMARY_TIMEOUT = 60 * 30  # 30 minutes


def _warranty_summary_key() -> str:
    return "warranty:summary:v1"


def _device_lookup_key(identifier: str) -> str:
    normalized = identifier.strip().upper()
    return f"warranty:device:v1:id={normalized}"


def _claims_list_key(
    status: str | None = None,
    issue_category: str | None = None,
    technician_id: int | None = None,
) -> str:
    return (
        f"warranty:claims:v1:"
        f"status={status or 'all'}:"
        f"cat={issue_category or 'all'}:"
        f"tech={technician_id or 'all'}"
    )


def set_warranty_summary(
    data: dict[str, Any], timeout: int = SUMMARY_TIMEOUT
) -> dict[str, Any]:
    cache.set(_warranty_summary_key(), data, timeout=timeout)
    return data


def get_warranty_summary(timeout: int = SUMMARY_TIMEOUT) -> dict[str, Any]:
    cached = cache.get(_warranty_summary_key())
    if cached is not None:
        return cached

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
    return set_warranty_summary(summary, timeout=timeout)


def get_device_by_identifier_cached(
    identifier: str,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any] | None:
    key = _device_lookup_key(identifier)
    cached = cache.get(key)
    if cached is not None:
        return cached

    clean_id = identifier.strip()
    device = (
        DeviceUnit.objects.filter(
            Q(imei_1__iexact=clean_id)
            | Q(imei_2__iexact=clean_id)
            | Q(serial_number__iexact=clean_id)
        )
        .select_related("sku", "sku__smartphone_model", "warranty_policy")
        .first()
    )
    if not device:
        return None

    payload = {
        "id": device.id,
        "serial_number": device.serial_number,
        "imei_1": device.imei_1,
        "imei_2": device.imei_2,
        "sku_code": device.sku.sku_code,
        "model_name": device.sku.smartphone_model.name,
        "policy_name": device.warranty_policy.name,
        "warranty_status": device.warranty_status,
        "warranty_start_date": (
            device.warranty_start_date.isoformat()
            if device.warranty_start_date
            else None
        ),
        "warranty_end_date": (
            device.warranty_end_date.isoformat() if device.warranty_end_date else None
        ),
        "claims_count": device.claims.count(),
    }
    cache.set(key, payload, timeout=timeout)
    return payload


def get_claims_cached(
    status: str | None = None,
    issue_category: str | None = None,
    technician_id: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _claims_list_key(
        status=status,
        issue_category=issue_category,
        technician_id=technician_id,
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    qs = WarrantyClaim.objects.select_related("device", "assigned_technician").order_by(
        "-created_at"
    )
    if status:
        qs = qs.filter(status=status)
    if issue_category:
        qs = qs.filter(issue_category=issue_category)
    if technician_id is not None:
        qs = qs.filter(assigned_technician_id=technician_id)

    payload = [
        {
            "id": claim.id,
            "claim_number": claim.claim_number,
            "device_id": claim.device_id,
            "imei_1": claim.device.imei_1,
            "serial_number": claim.device.serial_number,
            "issue_category": claim.issue_category,
            "status": claim.status,
            "is_covered_by_warranty": claim.is_covered_by_warranty,
            "estimated_cost": str(claim.estimated_cost),
            "technician_id": claim.assigned_technician_id,
        }
        for claim in qs
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def invalidate_warranty_cache(
    device: DeviceUnit | None = None,
    technician_id: int | None = None,
) -> None:
    keys_to_delete: list[str] = [_warranty_summary_key()]

    if device is not None:
        for ident in (device.serial_number, device.imei_1, device.imei_2):
            if ident:
                keys_to_delete.append(_device_lookup_key(ident))

    statuses: list[str | None] = [None] + [
        choice for choice, _ in WarrantyClaim.ClaimStatus.choices
    ]
    categories: list[str | None] = [None] + [
        choice for choice, _ in WarrantyClaim.IssueCategory.choices
    ]
    tech_ids: list[int | None] = (
        [None, technician_id] if technician_id is not None else [None]
    )

    for st in statuses:
        for cat in categories:
            for tid in tech_ids:
                keys_to_delete.append(
                    _claims_list_key(
                        status=st,
                        issue_category=cat,
                        technician_id=tid,
                    )
                )

    cache.delete_many(list(dict.fromkeys(keys_to_delete)))
