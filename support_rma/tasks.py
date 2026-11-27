from datetime import timedelta
from decimal import Decimal

from celery import shared_task
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .cache import invalidate_support_rma_cache, set_support_rma_summary
from .models import RMARequest, SupportTicket


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def check_ticket_sla_breaches_task(self) -> dict:
    """Flags open tickets whose sla_due_at has passed as is_sla_breached=True."""
    now = timezone.now()
    open_statuses = [
        SupportTicket.TicketStatus.OPEN,
        SupportTicket.TicketStatus.IN_PROGRESS,
        SupportTicket.TicketStatus.WAITING_CUSTOMER,
        SupportTicket.TicketStatus.ESCALATED,
    ]
    updated_count = SupportTicket.objects.filter(
        status__in=open_statuses,
        is_sla_breached=False,
        sla_due_at__isnull=False,
        sla_due_at__lt=now,
    ).update(
        is_sla_breached=True,
        updated_at=now,
    )

    if updated_count > 0:
        invalidate_support_rma_cache()
        refresh_support_rma_summary_task.delay()

    return {"sla_breached_flagged": updated_count, "checked_at": now.isoformat()}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def audit_stuck_rmas_task(self) -> dict:
    """Audits RMA requests stuck in authorized/in-transit states beyond expected window."""
    cutoff = timezone.now() - timedelta(days=14)
    stuck_rma_numbers = list(
        RMARequest.objects.filter(
            status__in=[
                RMARequest.RMAStatus.AUTHORIZED,
                RMARequest.RMAStatus.IN_TRANSIT_BACK,
                RMARequest.RMAStatus.RECEIVED,
            ],
            updated_at__lte=cutoff,
        ).values_list("rma_number", flat=True)
    )
    return {
        "stuck_rma_numbers": stuck_rma_numbers,
        "stuck_count": len(stuck_rma_numbers),
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def refresh_support_rma_summary_task(self) -> dict:
    """Recomputes and stores aggregated support ticket and RMA metrics in cache."""
    open_ticket_statuses = [
        SupportTicket.TicketStatus.OPEN,
        SupportTicket.TicketStatus.IN_PROGRESS,
        SupportTicket.TicketStatus.WAITING_CUSTOMER,
        SupportTicket.TicketStatus.ESCALATED,
    ]
    ticket_stats = SupportTicket.objects.aggregate(
        total_tickets=Count("id"),
        open_tickets=Count("id", filter=Q(status__in=open_ticket_statuses)),
        breached_open_tickets=Count(
            "id",
            filter=Q(status__in=open_ticket_statuses, is_sla_breached=True),
        ),
        resolved_tickets=Count(
            "id",
            filter=Q(
                status__in=[
                    SupportTicket.TicketStatus.RESOLVED,
                    SupportTicket.TicketStatus.CLOSED,
                ]
            ),
        ),
    )

    active_rma_statuses = [
        RMARequest.RMAStatus.REQUESTED,
        RMARequest.RMAStatus.AUTHORIZED,
        RMARequest.RMAStatus.IN_TRANSIT_BACK,
        RMARequest.RMAStatus.RECEIVED,
        RMARequest.RMAStatus.APPROVED_DISPOSITION,
    ]
    rma_stats = RMARequest.objects.aggregate(
        total_rmas=Count("id"),
        active_rmas=Count("id", filter=Q(status__in=active_rma_statuses)),
        completed_rmas=Count("id", filter=Q(status=RMARequest.RMAStatus.COMPLETED)),
        total_credit_or_fee=Sum("credit_or_fee_amount"),
    )

    summary = {
        "total_tickets": ticket_stats["total_tickets"] or 0,
        "open_tickets": ticket_stats["open_tickets"] or 0,
        "breached_open_tickets": ticket_stats["breached_open_tickets"] or 0,
        "resolved_tickets": ticket_stats["resolved_tickets"] or 0,
        "total_rmas": rma_stats["total_rmas"] or 0,
        "active_rmas": rma_stats["active_rmas"] or 0,
        "completed_rmas": rma_stats["completed_rmas"] or 0,
        "total_credit_or_fee": str(rma_stats["total_credit_or_fee"] or Decimal("0.00")),
        "computed_at": timezone.now().isoformat(),
    }
    set_support_rma_summary(summary)
    return summary


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def sync_support_rma_cache_task(
    self,
    rma_id: int | None = None,
    agent_id: int | None = None,
) -> None:
    """Invalidates affected support_rma cache keys and refreshes summary."""
    invalidate_support_rma_cache(rma_id=rma_id, agent_id=agent_id)
    refresh_support_rma_summary_task.delay()
