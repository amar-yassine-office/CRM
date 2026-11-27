from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.cache import cache
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import RMARequest, SupportTicket

DEFAULT_TIMEOUT = 60 * 15  # 15 minutes
SUMMARY_TIMEOUT = 60 * 30  # 30 minutes


def _support_rma_summary_key() -> str:
    return "support_rma:summary:v1"


def _tickets_list_key(
    status: str | None = None,
    priority: str | None = None,
    agent_id: int | None = None,
    only_breached: bool = False,
) -> str:
    return (
        f"support_rma:tickets:v1:"
        f"status={status or 'all'}:"
        f"prio={priority or 'all'}:"
        f"agent={agent_id or 'all'}:"
        f"breached={int(only_breached)}"
    )


def _rma_list_key(
    status: str | None = None,
    disposition: str | None = None,
) -> str:
    return f"support_rma:rmas:v1:status={status or 'all'}:disp={disposition or 'all'}"


def _rma_detail_key(rma_id: int) -> str:
    return f"support_rma:rma:v1:id={rma_id}"


def set_support_rma_summary(
    data: dict[str, Any], timeout: int = SUMMARY_TIMEOUT
) -> dict[str, Any]:
    cache.set(_support_rma_summary_key(), data, timeout=timeout)
    return data


def get_support_rma_summary(timeout: int = SUMMARY_TIMEOUT) -> dict[str, Any]:
    cached = cache.get(_support_rma_summary_key())
    if cached is not None:
        return cached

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
    return set_support_rma_summary(summary, timeout=timeout)


def get_tickets_cached(
    status: str | None = None,
    priority: str | None = None,
    agent_id: int | None = None,
    only_breached: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _tickets_list_key(
        status=status,
        priority=priority,
        agent_id=agent_id,
        only_breached=only_breached,
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    qs = SupportTicket.objects.select_related("device", "assigned_agent").order_by(
        "-created_at"
    )
    if status:
        qs = qs.filter(status=status)
    if priority:
        qs = qs.filter(priority=priority)
    if agent_id is not None:
        qs = qs.filter(assigned_agent_id=agent_id)
    if only_breached:
        qs = qs.filter(is_sla_breached=True)

    payload = [
        {
            "id": t.id,
            "ticket_number": t.ticket_number,
            "subject": t.subject,
            "status": t.status,
            "priority": t.priority,
            "channel": t.channel,
            "device_id": t.device_id,
            "imei_1": t.device.imei_1 if t.device else None,
            "agent_id": t.assigned_agent_id,
            "is_sla_breached": t.is_sla_breached,
            "sla_due_at": t.sla_due_at.isoformat() if t.sla_due_at else None,
        }
        for t in qs
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def get_rma_requests_cached(
    status: str | None = None,
    disposition: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _rma_list_key(status=status, disposition=disposition)
    cached = cache.get(key)
    if cached is not None:
        return cached

    qs = RMARequest.objects.select_related("device", "ticket").order_by("-created_at")
    if status:
        qs = qs.filter(status=status)
    if disposition:
        qs = qs.filter(disposition=disposition)

    payload = [
        {
            "id": rma.id,
            "rma_number": rma.rma_number,
            "status": rma.status,
            "disposition": rma.disposition,
            "device_id": rma.device_id,
            "imei_1": rma.device.imei_1,
            "serial_number": rma.device.serial_number,
            "ticket_id": rma.ticket_id,
            "credit_or_fee_amount": str(rma.credit_or_fee_amount),
            "currency": rma.currency,
        }
        for rma in qs
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def get_rma_detail_cached(
    rma_id: int, timeout: int = DEFAULT_TIMEOUT
) -> dict[str, Any] | None:
    key = _rma_detail_key(rma_id)
    cached = cache.get(key)
    if cached is not None:
        return cached

    rma = (
        RMARequest.objects.filter(pk=rma_id)
        .select_related("device", "ticket", "approved_by")
        .prefetch_related("shipments")
        .first()
    )
    if not rma:
        return None

    payload = {
        "id": rma.id,
        "rma_number": rma.rma_number,
        "status": rma.status,
        "disposition": rma.disposition,
        "imei_1": rma.device.imei_1,
        "serial_number": rma.device.serial_number,
        "reason_summary": rma.reason_summary,
        "credit_or_fee_amount": str(rma.credit_or_fee_amount),
        "currency": rma.currency,
        "shipments_count": rma.shipments.count(),
    }
    cache.set(key, payload, timeout=timeout)
    return payload


def invalidate_support_rma_cache(
    rma_id: int | None = None,
    agent_id: int | None = None,
) -> None:
    keys_to_delete: list[str] = [_support_rma_summary_key()]

    if rma_id is not None:
        keys_to_delete.append(_rma_detail_key(rma_id))

    ticket_statuses: list[str | None] = [None] + [
        choice for choice, _ in SupportTicket.TicketStatus.choices
    ]
    priorities: list[str | None] = [None] + [
        choice for choice, _ in SupportTicket.Priority.choices
    ]
    agent_ids: list[int | None] = [None, agent_id] if agent_id is not None else [None]

    for st in ticket_statuses:
        for pr in priorities:
            for aid in agent_ids:
                for breached in (False, True):
                    keys_to_delete.append(
                        _tickets_list_key(
                            status=st,
                            priority=pr,
                            agent_id=aid,
                            only_breached=breached,
                        )
                    )

    rma_statuses: list[str | None] = [None] + [
        choice for choice, _ in RMARequest.RMAStatus.choices
    ]
    dispositions: list[str | None] = [None] + [
        choice for choice, _ in RMARequest.DispositionType.choices
    ]

    for rst in rma_statuses:
        for disp in dispositions:
            keys_to_delete.append(_rma_list_key(status=rst, disposition=disp))

    cache.delete_many(list(dict.fromkeys(keys_to_delete)))
