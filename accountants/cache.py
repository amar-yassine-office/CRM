from __future__ import annotations

from typing import Any

from django.core.cache import cache
from django.db.models import Count, Q
from django.utils import timezone

from .models import Accountant, AccountantAssignment, AccountingFirm

DEFAULT_TIMEOUT = 60 * 15  # 15 minutes
SUMMARY_TIMEOUT = 60 * 30  # 30 minutes


def _summary_key() -> str:
    return "accountants:summary:v1"


def _active_accountants_key(
    employment_type: str | None = None,
    specialization: str | None = None,
    firm_id: int | None = None,
) -> str:
    return (
        f"accountants:active:v1:"
        f"emp={employment_type or 'all'}:"
        f"spec={specialization or 'all'}:"
        f"firm={firm_id or 'all'}"
    )


def _accountant_detail_key(accountant_id: int) -> str:
    return f"accountants:detail:v1:id={accountant_id}"


def _target_assignments_key(content_type_id: int, object_id: int) -> str:
    return f"accountants:assignments:v1:ct={content_type_id}:obj={object_id}"


def set_accountants_summary(
    data: dict[str, Any], timeout: int = SUMMARY_TIMEOUT
) -> dict[str, Any]:
    cache.set(_summary_key(), data, timeout=timeout)
    return data


def get_accountants_summary(timeout: int = SUMMARY_TIMEOUT) -> dict[str, Any]:
    cached = cache.get(_summary_key())
    if cached is not None:
        return cached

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
    return set_accountants_summary(summary, timeout=timeout)


def get_active_accountants_cached(
    employment_type: str | None = None,
    specialization: str | None = None,
    firm_id: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _active_accountants_key(
        employment_type=employment_type,
        specialization=specialization,
        firm_id=firm_id,
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    qs = (
        Accountant.objects.filter(is_active=True)
        .select_related("firm", "supervisor")
        .order_by("-is_primary", "last_name", "first_name")
    )
    if employment_type:
        qs = qs.filter(employment_type=employment_type)
    if specialization:
        qs = qs.filter(specialization=specialization)
    if firm_id is not None:
        qs = qs.filter(firm_id=firm_id)

    payload = [
        {
            "id": acc.id,
            "employee_code": acc.employee_code,
            "full_name": acc.full_name,
            "employment_type": acc.employment_type,
            "specialization": acc.specialization,
            "firm_id": acc.firm_id,
            "firm_name": acc.firm.name if acc.firm else None,
            "email": acc.email,
            "phone": acc.phone,
            "is_primary": acc.is_primary,
        }
        for acc in qs
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def get_target_assignments_cached(
    content_type_id: int,
    object_id: int,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _target_assignments_key(content_type_id=content_type_id, object_id=object_id)
    cached = cache.get(key)
    if cached is not None:
        return cached

    assignments = (
        AccountantAssignment.objects.filter(
            is_active=True,
            content_type_id=content_type_id,
            object_id=object_id,
        )
        .select_related("accountant", "accountant__firm")
        .order_by("role", "-created_at")
    )

    payload = [
        {
            "id": item.id,
            "accountant_id": item.accountant_id,
            "accountant_name": item.accountant.full_name,
            "employee_code": item.accountant.employee_code,
            "role": item.role,
            "start_date": item.start_date.isoformat() if item.start_date else None,
            "end_date": item.end_date.isoformat() if item.end_date else None,
        }
        for item in assignments
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def invalidate_accountants_cache(
    accountant_id: int | None = None,
    firm_id: int | None = None,
    content_type_id: int | None = None,
    object_id: int | None = None,
) -> None:
    keys_to_delete: list[str] = [_summary_key()]

    if accountant_id is not None:
        keys_to_delete.append(_accountant_detail_key(accountant_id))

    if content_type_id is not None and object_id is not None:
        keys_to_delete.append(_target_assignments_key(content_type_id, object_id))

    # Refresh/clear common active accountant list combinations
    employment_choices: list[str | None] = [None] + [
        choice for choice, _ in Accountant.EmploymentType.choices
    ]
    specialization_choices: list[str | None] = [None] + [
        choice for choice, _ in Accountant.Specialization.choices
    ]
    firm_ids: list[int | None] = [None, firm_id] if firm_id is not None else [None]

    for emp in employment_choices:
        for spec in specialization_choices:
            for fid in firm_ids:
                keys_to_delete.append(
                    _active_accountants_key(
                        employment_type=emp,
                        specialization=spec,
                        firm_id=fid,
                    )
                )

    cache.delete_many(list(dict.fromkeys(keys_to_delete)))
