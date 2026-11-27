from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .cache import (
    get_rma_detail_cached,
    get_rma_requests_cached,
    get_support_rma_summary,
    get_tickets_cached,
)
from .models import RMARequest, SupportTicket, TicketComment
from .tasks import (
    audit_stuck_rmas_task,
    check_ticket_sla_breaches_task,
    refresh_support_rma_summary_task,
    sync_support_rma_cache_task,
)


@transaction.atomic
def add_ticket_comment(
    *,
    ticket: SupportTicket,
    body: str,
    author: Any = None,
    is_internal: bool = False,
) -> TicketComment:
    clean_body = body.strip()
    if not clean_body:
        raise ValidationError("Comment body cannot be empty.")

    now = timezone.now()
    comment = TicketComment.objects.create(
        ticket=ticket,
        author=author if getattr(author, "is_authenticated", False) else None,
        body=clean_body,
        is_internal=is_internal,
    )

    if not is_internal and ticket.first_responded_at is None:
        ticket.first_responded_at = now
        if ticket.status == SupportTicket.TicketStatus.OPEN:
            ticket.status = SupportTicket.TicketStatus.IN_PROGRESS
        ticket.save(update_fields=["first_responded_at", "status", "updated_at"])

        transaction.on_commit(
            lambda: sync_support_rma_cache_task.delay(agent_id=ticket.assigned_agent_id)
        )

    return comment


@transaction.atomic
def transition_rma_status(
    *,
    rma: RMARequest,
    new_status: str,
    approved_by: Any = None,
    inspection_notes: str = "",
) -> RMARequest:
    valid_statuses = {choice for choice, _ in RMARequest.RMAStatus.choices}
    if new_status not in valid_statuses:
        raise ValidationError("Invalid RMA status.")

    now = timezone.now()
    rma.status = new_status

    if inspection_notes:
        rma.inspection_notes = inspection_notes

    if new_status == RMARequest.RMAStatus.AUTHORIZED and rma.authorized_at is None:
        rma.authorized_at = now
        if getattr(approved_by, "is_authenticated", False):
            rma.approved_by = approved_by
    elif new_status == RMARequest.RMAStatus.RECEIVED and rma.received_at is None:
        rma.received_at = now
    elif new_status == RMARequest.RMAStatus.COMPLETED:
        rma.completed_at = now

    rma.save(
        update_fields=[
            "status",
            "inspection_notes",
            "authorized_at",
            "approved_by",
            "received_at",
            "completed_at",
            "updated_at",
        ]
    )

    transaction.on_commit(
        lambda: sync_support_rma_cache_task.delay(
            rma_id=rma.id,
            agent_id=rma.ticket.assigned_agent_id if rma.ticket else None,
        )
    )
    return rma


def list_tickets(
    *,
    status: str | None = None,
    priority: str | None = None,
    agent_id: int | None = None,
    only_breached: bool = False,
) -> list[dict[str, Any]]:
    return get_tickets_cached(
        status=status,
        priority=priority,
        agent_id=agent_id,
        only_breached=only_breached,
    )


def list_rma_requests(
    *,
    status: str | None = None,
    disposition: str | None = None,
) -> list[dict[str, Any]]:
    return get_rma_requests_cached(status=status, disposition=disposition)


def get_rma_overview(rma_id: int) -> dict[str, Any] | None:
    return get_rma_detail_cached(rma_id=rma_id)


def get_summary_metrics() -> dict[str, Any]:
    return get_support_rma_summary()


def dispatch_support_rma_maintenance() -> dict[str, str]:
    sla_job = check_ticket_sla_breaches_task.delay()
    audit_job = audit_stuck_rmas_task.delay()
    refresh_job = refresh_support_rma_summary_task.delay()
    return {
        "sla_check_task_id": sla_job.id,
        "stuck_rma_audit_task_id": audit_job.id,
        "refresh_summary_task_id": refresh_job.id,
    }
