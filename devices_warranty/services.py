from __future__ import annotations

from datetime import date
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .cache import (
    get_claims_cached,
    get_device_by_identifier_cached,
    get_warranty_summary,
)
from .models import DeviceUnit, WarrantyClaim
from .tasks import (
    audit_warranty_claims_task,
    expire_warranties_task,
    refresh_warranty_summary_task,
    sync_warranty_cache_task,
)


def _add_months(start_date: date, months: int) -> date:
    year = start_date.year + (start_date.month - 1 + months) // 12
    month = (start_date.month - 1 + months) % 12 + 1
    # Clamp day safely for shorter months
    month_days = [
        31,
        29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28,
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ]
    day = min(start_date.day, month_days[month - 1])
    return date(year, month, day)


@transaction.atomic
def activate_device_warranty(
    *,
    device: DeviceUnit,
    activation_date: date | None = None,
) -> DeviceUnit:
    if device.warranty_status == DeviceUnit.WarrantyStatus.VOID:
        raise ValidationError("Cannot activate warranty for a voided device.")

    start_dt = activation_date or timezone.localdate()
    end_dt = _add_months(start_dt, device.warranty_policy.duration_months)

    device.activated_at = start_dt
    device.warranty_start_date = start_dt
    device.warranty_end_date = end_dt
    device.warranty_status = (
        DeviceUnit.WarrantyStatus.EXPIRED
        if end_dt < timezone.localdate()
        else DeviceUnit.WarrantyStatus.ACTIVE
    )
    device.save(
        update_fields=[
            "activated_at",
            "warranty_start_date",
            "warranty_end_date",
            "warranty_status",
            "updated_at",
        ]
    )

    transaction.on_commit(lambda: sync_warranty_cache_task.delay(device_id=device.id))
    return device


@transaction.atomic
def update_claim_status(
    *,
    claim: WarrantyClaim,
    new_status: str,
    resolution_notes: str = "",
) -> WarrantyClaim:
    valid_statuses = {choice for choice, _ in WarrantyClaim.ClaimStatus.choices}
    if new_status not in valid_statuses:
        raise ValidationError("Invalid warranty claim status.")

    claim.status = new_status
    if resolution_notes:
        claim.resolution_notes = resolution_notes

    if new_status in {
        WarrantyClaim.ClaimStatus.RESOLVED,
        WarrantyClaim.ClaimStatus.CLOSED,
    }:
        claim.resolved_at = timezone.now()
    else:
        claim.resolved_at = None

    claim.save(
        update_fields=[
            "status",
            "resolution_notes",
            "resolved_at",
            "updated_at",
        ]
    )

    transaction.on_commit(
        lambda: sync_warranty_cache_task.delay(
            device_id=claim.device_id,
            technician_id=claim.assigned_technician_id,
        )
    )
    return claim


def lookup_device(identifier: str) -> dict[str, Any] | None:
    return get_device_by_identifier_cached(identifier=identifier)


def list_claims(
    *,
    status: str | None = None,
    issue_category: str | None = None,
    technician_id: int | None = None,
) -> list[dict[str, Any]]:
    return get_claims_cached(
        status=status,
        issue_category=issue_category,
        technician_id=technician_id,
    )


def get_summary_metrics() -> dict[str, Any]:
    return get_warranty_summary()


def dispatch_warranty_maintenance() -> dict[str, str]:
    expire_job = expire_warranties_task.delay()
    audit_job = audit_warranty_claims_task.delay()
    refresh_job = refresh_warranty_summary_task.delay()
    return {
        "expire_warranties_task_id": expire_job.id,
        "audit_claims_task_id": audit_job.id,
        "refresh_summary_task_id": refresh_job.id,
    }
