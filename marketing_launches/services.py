from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from .cache import (
    get_campaigns_cached,
    get_launch_detail_cached,
    get_marketing_summary,
)
from .models import CampaignMetricSnapshot, MarketingCampaign
from .tasks import (
    audit_campaigns_and_launches_task,
    refresh_marketing_summary_task,
    sync_marketing_cache_task,
    sync_scheduled_campaigns_task,
)


@transaction.atomic
def record_campaign_metric_snapshot(
    *,
    campaign: MarketingCampaign,
    snapshot_date: date,
    impressions: int = 0,
    clicks: int = 0,
    leads_captured: int = 0,
    qualified_deals: int = 0,
    attributed_revenue: Decimal = Decimal("0.00"),
    spend_delta: Decimal = Decimal("0.00"),
) -> CampaignMetricSnapshot:
    if spend_delta < Decimal("0.00") or attributed_revenue < Decimal("0.00"):
        raise ValidationError("Spend delta and attributed revenue cannot be negative.")

    previous_snapshot = CampaignMetricSnapshot.objects.filter(
        campaign=campaign,
        snapshot_date=snapshot_date,
    ).first()
    previous_spend = (
        previous_snapshot.spend_delta if previous_snapshot else Decimal("0.00")
    )
    previous_leads = previous_snapshot.leads_captured if previous_snapshot else 0

    snapshot, _ = CampaignMetricSnapshot.objects.update_or_create(
        campaign=campaign,
        snapshot_date=snapshot_date,
        defaults={
            "impressions": impressions,
            "clicks": clicks,
            "leads_captured": leads_captured,
            "qualified_deals": qualified_deals,
            "attributed_revenue": attributed_revenue,
            "spend_delta": spend_delta,
        },
    )

    campaign.spent_amount = max(
        Decimal("0.00"),
        (campaign.spent_amount - previous_spend + spend_delta).quantize(
            Decimal("0.01")
        ),
    )
    campaign.generated_leads = max(
        0, campaign.generated_leads - previous_leads + leads_captured
    )
    campaign.save(update_fields=["spent_amount", "generated_leads", "updated_at"])

    transaction.on_commit(
        lambda: sync_marketing_cache_task.delay(launch_id=campaign.launch_id)
    )
    return snapshot


def list_campaigns(
    *,
    status: str | None = None,
    campaign_type: str | None = None,
    launch_id: int | None = None,
) -> list[dict[str, Any]]:
    return get_campaigns_cached(
        status=status,
        campaign_type=campaign_type,
        launch_id=launch_id,
    )


def get_launch_overview(launch_id: int) -> dict[str, Any] | None:
    return get_launch_detail_cached(launch_id=launch_id)


def get_summary_metrics() -> dict[str, Any]:
    return get_marketing_summary()


def dispatch_marketing_maintenance() -> dict[str, str]:
    schedule_job = sync_scheduled_campaigns_task.delay()
    audit_job = audit_campaigns_and_launches_task.delay()
    refresh_job = refresh_marketing_summary_task.delay()
    return {
        "schedule_sync_task_id": schedule_job.id,
        "audit_task_id": audit_job.id,
        "refresh_summary_task_id": refresh_job.id,
    }
