from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.cache import cache
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import (
    LaunchAllocation,
    MarketingCampaign,
    ProductLaunch,
)

DEFAULT_TIMEOUT = 60 * 15  # 15 minutes
SUMMARY_TIMEOUT = 60 * 30  # 30 minutes


def _marketing_summary_key() -> str:
    return "marketing_launches:summary:v1"


def _campaigns_list_key(
    status: str | None = None,
    campaign_type: str | None = None,
    launch_id: int | None = None,
) -> str:
    return (
        f"marketing_launches:campaigns:v1:"
        f"status={status or 'all'}:"
        f"type={campaign_type or 'all'}:"
        f"launch={launch_id or 'all'}"
    )


def _launch_detail_key(launch_id: int) -> str:
    return f"marketing_launches:launch:v1:id={launch_id}"


def set_marketing_summary(
    data: dict[str, Any], timeout: int = SUMMARY_TIMEOUT
) -> dict[str, Any]:
    cache.set(_marketing_summary_key(), data, timeout=timeout)
    return data


def get_marketing_summary(timeout: int = SUMMARY_TIMEOUT) -> dict[str, Any]:
    cached = cache.get(_marketing_summary_key())
    if cached is not None:
        return cached

    launch_stats = ProductLaunch.objects.aggregate(
        total_launches=Count("id"),
        live_launches=Count(
            "id",
            filter=Q(is_active=True, status=ProductLaunch.LaunchStatus.LIVE),
        ),
        pre_order_launches=Count(
            "id",
            filter=Q(is_active=True, status=ProductLaunch.LaunchStatus.PRE_ORDER),
        ),
        total_target_units=Sum("target_units", filter=Q(is_active=True)),
        total_launch_budget=Sum("launch_budget", filter=Q(is_active=True)),
    )

    campaign_stats = MarketingCampaign.objects.aggregate(
        total_campaigns=Count("id"),
        active_campaigns=Count(
            "id",
            filter=Q(status=MarketingCampaign.CampaignStatus.ACTIVE),
        ),
        total_campaign_budget=Sum("budget_amount"),
        total_campaign_spent=Sum("spent_amount"),
        total_generated_leads=Sum("generated_leads"),
    )

    allocation_stats = LaunchAllocation.objects.aggregate(
        total_allocated_units=Sum("allocated_units"),
        total_fulfilled_units=Sum("fulfilled_units"),
    )

    summary = {
        "total_launches": launch_stats["total_launches"] or 0,
        "live_launches": launch_stats["live_launches"] or 0,
        "pre_order_launches": launch_stats["pre_order_launches"] or 0,
        "total_target_units": launch_stats["total_target_units"] or 0,
        "total_launch_budget": str(
            launch_stats["total_launch_budget"] or Decimal("0.00")
        ),
        "total_campaigns": campaign_stats["total_campaigns"] or 0,
        "active_campaigns": campaign_stats["active_campaigns"] or 0,
        "total_campaign_budget": str(
            campaign_stats["total_campaign_budget"] or Decimal("0.00")
        ),
        "total_campaign_spent": str(
            campaign_stats["total_campaign_spent"] or Decimal("0.00")
        ),
        "total_generated_leads": campaign_stats["total_generated_leads"] or 0,
        "total_allocated_units": allocation_stats["total_allocated_units"] or 0,
        "total_fulfilled_units": allocation_stats["total_fulfilled_units"] or 0,
        "computed_at": timezone.now().isoformat(),
    }
    return set_marketing_summary(summary, timeout=timeout)


def get_campaigns_cached(
    status: str | None = None,
    campaign_type: str | None = None,
    launch_id: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _campaigns_list_key(
        status=status,
        campaign_type=campaign_type,
        launch_id=launch_id,
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    qs = MarketingCampaign.objects.select_related("launch", "owner").order_by(
        "-start_date", "name"
    )
    if status:
        qs = qs.filter(status=status)
    if campaign_type:
        qs = qs.filter(campaign_type=campaign_type)
    if launch_id is not None:
        qs = qs.filter(launch_id=launch_id)

    payload = [
        {
            "id": camp.id,
            "campaign_code": camp.campaign_code,
            "name": camp.name,
            "launch_id": camp.launch_id,
            "launch_code": camp.launch.launch_code,
            "campaign_type": camp.campaign_type,
            "status": camp.status,
            "budget_amount": str(camp.budget_amount),
            "spent_amount": str(camp.spent_amount),
            "remaining_budget": str(camp.remaining_budget),
            "currency": camp.currency,
            "generated_leads": camp.generated_leads,
            "target_leads": camp.target_leads,
        }
        for camp in qs
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def get_launch_detail_cached(
    launch_id: int,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any] | None:
    key = _launch_detail_key(launch_id)
    cached = cache.get(key)
    if cached is not None:
        return cached

    launch = (
        ProductLaunch.objects.filter(pk=launch_id)
        .select_related("smartphone_model", "smartphone_model__brand", "owner")
        .prefetch_related("campaigns", "allocations")
        .first()
    )
    if not launch:
        return None

    payload = {
        "id": launch.id,
        "launch_code": launch.launch_code,
        "name": launch.name,
        "model_name": launch.smartphone_model.name,
        "brand_name": launch.smartphone_model.brand.name,
        "region_code": launch.region_code,
        "status": launch.status,
        "target_units": launch.target_units,
        "launch_budget": str(launch.launch_budget),
        "currency": launch.currency,
        "launch_date": launch.launch_date.isoformat() if launch.launch_date else None,
        "campaigns_count": launch.campaigns.count(),
        "allocations_count": launch.allocations.count(),
    }
    cache.set(key, payload, timeout=timeout)
    return payload


def invalidate_marketing_cache(
    launch_id: int | None = None,
) -> None:
    keys_to_delete: list[str] = [_marketing_summary_key()]

    if launch_id is not None:
        keys_to_delete.append(_launch_detail_key(launch_id))

    statuses: list[str | None] = [None] + [
        choice for choice, _ in MarketingCampaign.CampaignStatus.choices
    ]
    types: list[str | None] = [None] + [
        choice for choice, _ in MarketingCampaign.CampaignType.choices
    ]
    launch_ids: list[int | None] = (
        [None, launch_id] if launch_id is not None else [None]
    )

    for st in statuses:
        for ctype in types:
            for lid in launch_ids:
                keys_to_delete.append(
                    _campaigns_list_key(
                        status=st,
                        campaign_type=ctype,
                        launch_id=lid,
                    )
                )

    cache.delete_many(list(dict.fromkeys(keys_to_delete)))
