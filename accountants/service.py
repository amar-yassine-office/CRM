from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404

from .cache import (
    get_accountants_summary,
    get_active_accountants_cached,
    get_target_assignments_cached,
)
from .models import Accountant, AccountantAssignment, AccountingFirm
from .schemas import (
    AccountantCreateSchema,
    AccountantUpdateSchema,
    AccountingFirmCreateSchema,
    AccountingFirmUpdateSchema,
    AssignmentCreateSchema,
)
from .tasks import (
    audit_accountants_compliance_task,
    expire_stale_assignments_task,
    refresh_accountants_summary_task,
    sync_accountant_cache_task,
)

User = get_user_model()


# ---------- Firms ----------

@transaction.atomic
def create_accounting_firm(payload: AccountingFirmCreateSchema) -> AccountingFirm:
    parent_firm = None
    if payload.parent_firm_id is not None:
        parent_firm = get_object_or_404(AccountingFirm, pk=payload.parent_firm_id)

    firm = AccountingFirm.objects.create(
        name=payload.name,
        legal_name=payload.legal_name,
        firm_code=payload.firm_code,
        registration_number=payload.registration_number,
        tax_id=payload.tax_id,
        email=payload.email,
        phone=payload.phone,
        website=payload.website,
        country=payload.country,
        city=payload.city,
        address=payload.address,
        status=payload.status,
        parent_firm=parent_firm,
        notes=payload.notes,
        is_active=payload.is_active,
    )
    transaction.on_commit(lambda: sync_accountant_cache_task.delay(firm_id=firm.id))
    return firm


@transaction.atomic
def update_accounting_firm(
    firm_id: int,
    payload: AccountingFirmUpdateSchema,
) -> AccountingFirm:
    firm = get_object_or_404(AccountingFirm, pk=firm_id)
    data = payload.model_dump(exclude_unset=True)

    if "parent_firm_id" in data:
        parent_id = data.pop("parent_firm_id")
        firm.parent_firm = (
            get_object_or_404(AccountingFirm, pk=parent_id) if parent_id is not None else None
        )

    for field, value in data.items():
        setattr(firm, field, value)

    firm.save()
    transaction.on_commit(lambda: sync_accountant_cache_task.delay(firm_id=firm.id))
    return firm


@transaction.atomic
def delete_accounting_firm(firm_id: int) -> None:
    firm = get_object_or_404(AccountingFirm, pk=firm_id)
    firm.delete()
    transaction.on_commit(lambda: sync_accountant_cache_task.delay(firm_id=firm_id))


# ---------- Accountants ----------

@transaction.atomic
def create_accountant(payload: AccountantCreateSchema) -> Accountant:
    user = get_object_or_404(User, pk=payload.user_id) if payload.user_id is not None else None
    firm = (
        get_object_or_404(AccountingFirm, pk=payload.firm_id)
        if payload.firm_id is not None
        else None
    )
    supervisor = (
        get_object_or_404(Accountant, pk=payload.supervisor_id)
        if payload.supervisor_id is not None
        else None
    )

    accountant = Accountant.objects.create(
        user=user,
        firm=firm,
        supervisor=supervisor,
        employee_code=payload.employee_code,
        first_name=payload.first_name,
        last_name=payload.last_name,
        job_title=payload.job_title,
        license_number=payload.license_number,
        employment_type=payload.employment_type,
        specialization=payload.specialization,
        email=payload.email,
        phone=payload.phone,
        hourly_rate=payload.hourly_rate,
        currency=payload.currency,
        is_primary=payload.is_primary,
        is_active=payload.is_active,
        notes=payload.notes,
    )
    transaction.on_commit(
        lambda: sync_accountant_cache_task.delay(
            accountant_id=accountant.id,
            firm_id=accountant.firm_id,
        )
    )
    return accountant


@transaction.atomic
def update_accountant(
    accountant_id: int,
    payload: AccountantUpdateSchema,
) -> Accountant:
    accountant = get_object_or_404(Accountant, pk=accountant_id)
    data = payload.model_dump(exclude_unset=True)

    if "user_id" in data:
        uid = data.pop("user_id")
        accountant.user = get_object_or_404(User, pk=uid) if uid is not None else None
    if "firm_id" in data:
        fid = data.pop("firm_id")
        accountant.firm = (
            get_object_or_404(AccountingFirm, pk=fid) if fid is not None else None
        )
    if "supervisor_id" in data:
        sid = data.pop("supervisor_id")
        accountant.supervisor = (
            get_object_or_404(Accountant, pk=sid) if sid is not None else None
        )

    for field, value in data.items():
        setattr(accountant, field, value)

    accountant.save()
    transaction.on_commit(
        lambda: sync_accountant_cache_task.delay(
            accountant_id=accountant.id,
            firm_id=accountant.firm_id,
        )
    )
    return accountant


@transaction.atomic
def delete_accountant(accountant_id: int) -> None:
    accountant = get_object_or_404(Accountant, pk=accountant_id)
    firm_id = accountant.firm_id
    accountant.delete()
    transaction.on_commit(
        lambda: sync_accountant_cache_task.delay(
            accountant_id=accountant_id,
            firm_id=firm_id,
        )
    )


# ---------- Assignments ----------

@transaction.atomic
def assign_accountant_from_schema(payload: AssignmentCreateSchema) -> AccountantAssignment:
    accountant = get_object_or_404(Accountant, pk=payload.accountant_id)
    if not accountant.is_active:
        raise ValidationError("Cannot assign an inactive accountant.")

    if payload.start_date and payload.end_date and payload.end_date < payload.start_date:
        raise ValidationError("end_date cannot be earlier than start_date.")

    content_type = get_object_or_404(
        ContentType,
        app_label=payload.app_label.lower(),
        model=payload.model_name.lower(),
    )

    assignment, _ = AccountantAssignment.objects.update_or_create(
        accountant=accountant,
        content_type=content_type,
        object_id=payload.object_id,
        role=payload.role,
        defaults={
            "start_date": payload.start_date,
            "end_date": payload.end_date,
            "is_active": True,
            "notes": payload.notes,
        },
    )

    transaction.on_commit(
        lambda: sync_accountant_cache_task.delay(
            accountant_id=accountant.id,
            firm_id=accountant.firm_id,
            content_type_id=content_type.id,
            object_id=payload.object_id,
        )
    )
    return assignment


@transaction.atomic
def deactivate_assignment_by_id(assignment_id: int) -> AccountantAssignment:
    assignment = get_object_or_404(
        AccountantAssignment.objects.select_related("accountant"),
        pk=assignment_id,
    )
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


def list_target_assignments(
    *,
    app_label: str,
    model_name: str,
    object_id: int,
) -> list[dict[str, Any]]:
    content_type = get_object_or_404(
        ContentType,
        app_label=app_label.lower(),
        model=model_name.lower(),
    )
    return get_target_assignments_cached(
        content_type_id=content_type.id,
        object_id=object_id,
    )


def get_summary_metrics() -> dict[str, Any]:
    return get_accountants_summary()


def trigger_maintenance_jobs() -> dict[str, str]:
    expire_job = expire_stale_assignments_task.delay()
    audit_job = audit_accountants_compliance_task.delay()
    refresh_job = refresh_accountants_summary_task.delay()
    return {
        "expire_task_id": expire_job.id,
        "audit_task_id": audit_job.id,
        "refresh_task_id": refresh_job.id,
    }