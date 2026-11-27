from typing import Optional

from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from ninja import Router

from .models import Accountant, AccountantAssignment, AccountingFirm
from .schemas import (
    AccountantCreateSchema,
    AccountantOutSchema,
    AccountantsSummarySchema,
    AccountantUpdateSchema,
    AccountingFirmCreateSchema,
    AccountingFirmOutSchema,
    AccountingFirmUpdateSchema,
    AssignmentCreateSchema,
    ErrorSchema,
    MaintenanceDispatchSchema,
)
from .service import (
    assign_accountant_from_schema,
    create_accountant,
    create_accounting_firm,
    deactivate_assignment_by_id,
    delete_accountant,
    delete_accounting_firm,
    get_summary_metrics,
    list_active_accountants,
    list_target_assignments,
    trigger_maintenance_jobs,
    update_accountant,
    update_accounting_firm,
)

router = Router(tags=["Accountants"])


def _serialize_assignment(item: AccountantAssignment) -> dict:
    return {
        "id": item.id,
        "accountant_id": item.accountant_id,
        "accountant_name": item.accountant.full_name,
        "role": item.role,
        "content_type_id": item.content_type_id,
        "model_name": item.content_type.model,
        "object_id": item.object_id,
        "start_date": item.start_date,
        "end_date": item.end_date,
        "is_active": item.is_active,
        "notes": item.notes,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


# ---------- Summary & Maintenance ----------

@router.get("/summary", response=AccountantsSummarySchema)
def summary_endpoint(request):
    return get_summary_metrics()


@router.post("/maintenance/dispatch", response=MaintenanceDispatchSchema)
def dispatch_maintenance_endpoint(request):
    return trigger_maintenance_jobs()


# ---------- Accounting Firms ----------

@router.get("/firms", response=list[AccountingFirmOutSchema])
def list_firms_endpoint(
    request,
    status: Optional[str] = None,
    country: Optional[str] = None,
    is_active: Optional[bool] = None,
):
    qs = AccountingFirm.objects.all()
    if status:
        qs = qs.filter(status=status)
    if country:
        qs = qs.filter(country__iexact=country)
    if is_active is not None:
        qs = qs.filter(is_active=is_active)
    return list(qs)


@router.post(
    "/firms",
    response={201: AccountingFirmOutSchema, 404: ErrorSchema},
)
def create_firm_endpoint(request, payload: AccountingFirmCreateSchema):
    try:
        firm = create_accounting_firm(payload)
        return 201, firm
    except Http404 as exc:
        return 404, {"detail": str(exc)}


@router.get(
    "/firms/{firm_id}",
    response={200: AccountingFirmOutSchema, 404: ErrorSchema},
)
def get_firm_endpoint(request, firm_id: int):
    try:
        return 200, get_object_or_404(AccountingFirm, pk=firm_id)
    except Http404 as exc:
        return 404, {"detail": str(exc)}


@router.patch(
    "/firms/{firm_id}",
    response={200: AccountingFirmOutSchema, 404: ErrorSchema},
)
def update_firm_endpoint(request, firm_id: int, payload: AccountingFirmUpdateSchema):
    try:
        return 200, update_accounting_firm(firm_id, payload)
    except Http404 as exc:
        return 404, {"detail": str(exc)}


@router.delete(
    "/firms/{firm_id}",
    response={204: None, 404: ErrorSchema},
)
def delete_firm_endpoint(request, firm_id: int):
    try:
        delete_accounting_firm(firm_id)
        return 204, None
    except Http404 as exc:
        return 404, {"detail": str(exc)}


# ---------- Accountants ----------

@router.get("/", response=list[AccountantOutSchema])
def list_accountants_endpoint(
    request,
    employment_type: Optional[str] = None,
    specialization: Optional[str] = None,
    firm_id: Optional[int] = None,
    is_active: Optional[bool] = None,
):
    qs = Accountant.objects.select_related("user", "firm", "supervisor")
    if employment_type:
        qs = qs.filter(employment_type=employment_type)
    if specialization:
        qs = qs.filter(specialization=specialization)
    if firm_id is not None:
        qs = qs.filter(firm_id=firm_id)
    if is_active is not None:
        qs = qs.filter(is_active=is_active)
    return list(qs)


@router.get("/active/cached", response=list[dict])
def list_cached_active_accountants_endpoint(
    request,
    employment_type: Optional[str] = None,
    specialization: Optional[str] = None,
    firm_id: Optional[int] = None,
):
    return list_active_accountants(
        employment_type=employment_type,
        specialization=specialization,
        firm_id=firm_id,
    )


@router.post(
    "/",
    response={201: AccountantOutSchema, 404: ErrorSchema},
)
def create_accountant_endpoint(request, payload: AccountantCreateSchema):
    try:
        accountant = create_accountant(payload)
        return 201, accountant
    except Http404 as exc:
        return 404, {"detail": str(exc)}


@router.get(
    "/{accountant_id}",
    response={200: AccountantOutSchema, 404: ErrorSchema},
)
def get_accountant_endpoint(request, accountant_id: int):
    try:
        return 200, get_object_or_404(Accountant, pk=accountant_id)
    except Http404 as exc:
        return 404, {"detail": str(exc)}


@router.patch(
    "/{accountant_id}",
    response={200: AccountantOutSchema, 404: ErrorSchema},
)
def update_accountant_endpoint(
    request,
    accountant_id: int,
    payload: AccountantUpdateSchema,
):
    try:
        return 200, update_accountant(accountant_id, payload)
    except Http404 as exc:
        return 404, {"detail": str(exc)}


@router.delete(
    "/{accountant_id}",
    response={204: None, 404: ErrorSchema},
)
def delete_accountant_endpoint(request, accountant_id: int):
    try:
        delete_accountant(accountant_id)
        return 204, None
    except Http404 as exc:
        return 404, {"detail": str(exc)}


# ---------- Assignments ----------

@router.get("/assignments/target", response={200: list[dict], 404: ErrorSchema})
def list_target_assignments_endpoint(
    request,
    app_label: str,
    model_name: str,
    object_id: int,
):
    try:
        return 200, list_target_assignments(
            app_label=app_label,
            model_name=model_name,
            object_id=object_id,
        )
    except Http404 as exc:
        return 404, {"detail": str(exc)}


@router.post(
    "/assignments",
    response={201: dict, 400: ErrorSchema, 404: ErrorSchema},
)
def create_assignment_endpoint(request, payload: AssignmentCreateSchema):
    try:
        assignment = assign_accountant_from_schema(payload)
        return 201, _serialize_assignment(assignment)
    except ValidationError as exc:
        return 400, {"detail": "; ".join(exc.messages)}
    except Http404 as exc:
        return 404, {"detail": str(exc)}


@router.post(
    "/assignments/{assignment_id}/deactivate",
    response={200: dict, 404: ErrorSchema},
)
def deactivate_assignment_endpoint(request, assignment_id: int):
    try:
        assignment = deactivate_assignment_by_id(assignment_id)
        return 200, _serialize_assignment(assignment)
    except Http404 as exc:
        return 404, {"detail": str(exc)}