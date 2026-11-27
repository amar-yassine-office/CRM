from decimal import Decimal

from celery import shared_task
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from .cache import invalidate_marketing_cache, set_marketing_summary
from .models import (
    LaunchAllocation,
    MarketingCampaign,
    ProductLaunch,
)


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def sync_scheduled_campaigns_task(self) -> dict:
    """Activates scheduled campaigns whose start_date has arrived and completes past end_date."""
    today = timezone.localdate()
    now = timezone.now()

    activated_count = MarketingCampaign.objects.filter(
        status=MarketingCampaign.CampaignStatus.SCHEDULED,
        start_date__isnull=False,
        start_date__lte=today,
    ).update(
        status=MarketingCampaign.CampaignStatus.ACTIVE,
        updated_at=now,
    )

    completed_count = MarketingCampaign.objects.filter(
        status=MarketingCampaign.CampaignStatus.ACTIVE,
        end_date__isnull=False,
        end_date__lt=today,
    ).update(
        status=MarketingCampaign.CampaignStatus.COMPLETED,
        updated_at=now,
    )

    if activated_count or completed_count:
        invalidate_marketing_cache()
        refresh_marketing_summary_task.delay()

    return {
        "activated_campaigns": activated_count,
        "completed_campaigns": completed_count,
        "checked_date": str(today),
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def audit_campaigns_and_launches_task(self) -> dict:
    """Audits campaigns exceeding budget, zero-budget active campaigns, and over-allocated launches."""
    over_budget_campaigns = list(
        MarketingCampaign.objects.filter(
            spent_amount__gt=F("budget_amount"),
        ).values_list("campaign_code", flat=True)
    )

    active_zero_budget_campaigns = list(
        MarketingCampaign.objects.filter(
            status=MarketingCampaign.CampaignStatus.ACTIVE,
            budget_amount__lte=Decimal("0.00"),
        ).values_list("campaign_code", flat=True)
    )

    launches_exceeding_target_units = []
    for launch in ProductLaunch.objects.filter(is_active=True, target_units__gt=0):
        allocated_sum = (
            launch.allocations.aggregate(total=Sum("allocated_units"))["total"] or 0
        )
        if allocated_sum > launch.target_units:
            launches_exceeding_target_units.append(launch.launch_code)

    return {
        "over_budget_campaign_codes": over_budget_campaigns,
        "active_zero_budget_campaign_codes": active_zero_budget_campaigns,
        "launches_exceeding_target_units_codes": launches_exceeding_target_units,
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def refresh_marketing_summary_task(self) -> dict:
    """Recomputes and stores aggregated launch, campaign, and allocation metrics in cache."""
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
    set_marketing_summary(summary)
    return summary


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def sync_marketing_cache_task(
    self,
    launch_id: int | None = None,
) -> None:
    """Invalidates affected marketing_launches cache keys and refreshes summary."""
    invalidate_marketing_cache(launch_id=launch_id)
    refresh_marketing_summary_task.delay()
