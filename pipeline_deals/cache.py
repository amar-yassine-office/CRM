from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.cache import cache
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import Deal

DEFAULT_TIMEOUT = 60 * 15  # 15 minutes
SUMMARY_TIMEOUT = 60 * 30  # 30 minutes


def _pipeline_summary_key() -> str:
    return "pipeline:summary:v1"


def _deals_list_key(
    status: str | None = None,
    stage_id: int | None = None,
    owner_id: int | None = None,
    only_stale: bool = False,
) -> str:
    return (
        f"pipeline:deals:v1:"
        f"status={status or 'all'}:"
        f"stage={stage_id or 'all'}:"
        f"owner={owner_id or 'all'}:"
        f"stale={int(only_stale)}"
    )


def _deal_detail_key(deal_id: int) -> str:
    return f"pipeline:deal:v1:id={deal_id}"


def set_pipeline_summary(
    data: dict[str, Any], timeout: int = SUMMARY_TIMEOUT
) -> dict[str, Any]:
    cache.set(_pipeline_summary_key(), data, timeout=timeout)
    return data


def get_pipeline_summary(timeout: int = SUMMARY_TIMEOUT) -> dict[str, Any]:
    cached = cache.get(_pipeline_summary_key())
    if cached is not None:
        return cached

    agg = Deal.objects.aggregate(
        total_deals=Count("id"),
        open_deals=Count("id", filter=Q(status=Deal.DealStatus.OPEN)),
        won_deals=Count("id", filter=Q(status=Deal.DealStatus.WON)),
        lost_deals=Count("id", filter=Q(status=Deal.DealStatus.LOST)),
        stale_open_deals=Count(
            "id", filter=Q(status=Deal.DealStatus.OPEN, is_stale=True)
        ),
        open_pipeline_amount=Sum("amount", filter=Q(status=Deal.DealStatus.OPEN)),
        won_amount=Sum("amount", filter=Q(status=Deal.DealStatus.WON)),
        expected_open_units=Sum(
            "expected_units", filter=Q(status=Deal.DealStatus.OPEN)
        ),
    )

    summary = {
        "total_deals": agg["total_deals"] or 0,
        "open_deals": agg["open_deals"] or 0,
        "won_deals": agg["won_deals"] or 0,
        "lost_deals": agg["lost_deals"] or 0,
        "stale_open_deals": agg["stale_open_deals"] or 0,
        "open_pipeline_amount": str(agg["open_pipeline_amount"] or Decimal("0.00")),
        "won_amount": str(agg["won_amount"] or Decimal("0.00")),
        "expected_open_units": agg["expected_open_units"] or 0,
        "computed_at": timezone.now().isoformat(),
    }
    return set_pipeline_summary(summary, timeout=timeout)


def get_deals_cached(
    status: str | None = None,
    stage_id: int | None = None,
    owner_id: int | None = None,
    only_stale: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _deals_list_key(
        status=status,
        stage_id=stage_id,
        owner_id=owner_id,
        only_stale=only_stale,
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    qs = Deal.objects.select_related("stage", "owner").order_by("-updated_at", "title")
    if status:
        qs = qs.filter(status=status)
    if stage_id is not None:
        qs = qs.filter(stage_id=stage_id)
    if owner_id is not None:
        qs = qs.filter(owner_id=owner_id)
    if only_stale:
        qs = qs.filter(is_stale=True)

    payload = [
        {
            "id": deal.id,
            "deal_code": deal.deal_code,
            "title": deal.title,
            "status": deal.status,
            "deal_type": deal.deal_type,
            "stage_id": deal.stage_id,
            "stage_name": deal.stage.name,
            "owner_id": deal.owner_id,
            "amount": str(deal.amount),
            "currency": deal.currency,
            "probability": deal.probability,
            "expected_units": deal.expected_units,
            "is_stale": deal.is_stale,
            "expected_close_date": (
                deal.expected_close_date.isoformat()
                if deal.expected_close_date
                else None
            ),
        }
        for deal in qs
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def get_deal_detail_cached(
    deal_id: int, timeout: int = DEFAULT_TIMEOUT
) -> dict[str, Any] | None:
    key = _deal_detail_key(deal_id)
    cached = cache.get(key)
    if cached is not None:
        return cached

    deal = (
        Deal.objects.filter(pk=deal_id)
        .select_related("stage", "owner")
        .prefetch_related("line_items", "line_items__sku")
        .first()
    )
    if not deal:
        return None

    payload = {
        "id": deal.id,
        "deal_code": deal.deal_code,
        "title": deal.title,
        "status": deal.status,
        "stage": deal.stage.name,
        "amount": str(deal.amount),
        "currency": deal.currency,
        "probability": deal.probability,
        "weighted_amount": str(deal.weighted_amount),
        "expected_units": deal.expected_units,
        "line_items_count": deal.line_items.count(),
    }
    cache.set(key, payload, timeout=timeout)
    return payload


def invalidate_pipeline_cache(
    deal_id: int | None = None,
    stage_id: int | None = None,
    owner_id: int | None = None,
) -> None:
    keys_to_delete: list[str] = [_pipeline_summary_key()]

    if deal_id is not None:
        keys_to_delete.append(_deal_detail_key(deal_id))

    statuses: list[str | None] = [None] + [
        choice for choice, _ in Deal.DealStatus.choices
    ]
    stage_ids: list[int | None] = [None, stage_id] if stage_id is not None else [None]
    owner_ids: list[int | None] = [None, owner_id] if owner_id is not None else [None]

    for st in statuses:
        for sid in stage_ids:
            for oid in owner_ids:
                for stale_flag in (False, True):
                    keys_to_delete.append(
                        _deals_list_key(
                            status=st,
                            stage_id=sid,
                            owner_id=oid,
                            only_stale=stale_flag,
                        )
                    )

    cache.delete_many(list(dict.fromkeys(keys_to_delete)))
