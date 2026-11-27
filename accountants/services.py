from __future__ import annotations

from datetime import date
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction

from .cache import (
    get_accountants_summary,
    get_active_accountants_cached,
    get_target_assignments_cached,
)
from .models import Accountant, AccountantAssignment
from .tasks import (
    audit_accountants_compliance_task,
    expire_stale_assignments_task,
    refresh_accountants_summary_task,
    sync_accountant_cache_task,
)


@transaction.atomic
def assign_accountant_to_target(
    *,
    accountant: Accountant,
    target: Any,
    role: str = AccountantAssignment.AssignmentRole.LEAD,
    start_date: date | None = None,
    end_date: date | None = None,
    notes: str = "",
) -> AccountantAssignment:
    if not accountant.is_active:
        raise ValidationError("Cannot assign an inactive accountant.")

    if start_date and end_date and end_date < start_date:
        raise ValidationError("end_date cannot be earlier than start_date.")

    content_type = ContentType.objects.get_for_model(target, for_concrete_model=True)
    object_id = target.pk

    assignment, _ = AccountantAssignment.objects.update_or_create(
        accountant=accountant,
        content_type=content_type,
        object_id=object_id,
        role=role,
        defaults={
            "start_date": start_date,
            "end_date": end_date,
            "is_active": True,
            "notes": notes,
        },
    )

    transaction.on_commit(
        lambda: sync_accountant_cache_task.delay(
            accountant_id=accountant.id,
            firm_id=accountant.firm_id,
            content_type_id=content_type.id,
            object_id=object_id,
        )
    )
    return assignment


@transaction.atomic
def deactivate_assignment(assignment: AccountantAssignment) -> AccountantAssignment:
    if assignment.is_active:
        assignment.is_active = False
        assignment.save(update_fields=["is_active", "updated_at"])

        transaction.on_commit(
            lambda: sync_accountant_cache_task.delay(
                accountant_id=assignment.accountant_id,
                firm_id=assignment.accountant.firm_id,
                content_type_id=assignment.content_type_id,
                object_id=assignment.object_id,
            )
        )
    return assignment


def list_active_accountants(
    *,
    employment_type: str | None = None,
    specialization: str | None = None,
    firm_id: int | None = None,
) -> list[dict[str, Any]]:
    return get_active_accountants_cached(
        employment_type=employment_type,
        specialization=specialization,
        firm_id=firm_id,
    )


def list_target_assignments(target: Any) -> list[dict[str, Any]]:
    content_type = ContentType.objects.get_for_model(target, for_concrete_model=True)
    return get_target_assignments_cached(
        content_type_id=content_type.id,
        object_id=target.pk,
    )


def get_summary_metrics() -> dict[str, Any]:
    return get_accountants_summary()


def trigger_maintenance_jobs() -> dict[str, str]:
    """Dispatches periodic/maintenance Celery tasks on demand."""
    expire_job = expire_stale_assignments_task.delay()
    audit_job = audit_accountants_compliance_task.delay()
    refresh_job = refresh_accountants_summary_task.delay()
    return {
        "expire_task_id": expire_job.id,
        "audit_task_id": audit_job.id,
        "refresh_task_id": refresh_job.id,
    }
