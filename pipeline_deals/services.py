from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .cache import (
    get_deal_detail_cached,
    get_deals_cached,
    get_pipeline_summary,
)
from .models import Deal, DealStageHistory, PipelineStage
from .tasks import (
    audit_pipeline_deals_task,
    flag_stale_deals_task,
    refresh_pipeline_summary_task,
    sync_pipeline_cache_task,
)


@transaction.atomic
def recalculate_deal_totals(deal: Deal) -> Deal:
    """Recalculates deal amount and expected_units from its line items."""
    total_units = 0
    total_amount = Decimal("0.00")

    for item in deal.line_items.select_related("sku").all():
        total_units += item.quantity
        total_amount += item.line_total

    deal.expected_units = total_units
    deal.amount = total_amount.quantize(Decimal("0.01"))
    deal.save(update_fields=["expected_units", "amount", "updated_at"])

    transaction.on_commit(
        lambda: sync_pipeline_cache_task.delay(
            deal_id=deal.id,
            stage_id=deal.stage_id,
            owner_id=deal.owner_id,
        )
    )
    return deal


@transaction.atomic
def transition_deal_stage(
    *,
    deal: Deal,
    to_stage: PipelineStage,
    changed_by: Any = None,
    reason: str = "",
    loss_reason: str = "",
) -> Deal:
    if not to_stage.is_active:
        raise ValidationError("Cannot move a deal to an inactive pipeline stage.")

    previous_stage = deal.stage
    now = timezone.now()

    deal.stage = to_stage
    deal.probability = to_stage.win_probability
    deal.stage_entered_at = now
    deal.is_stale = False

    if to_stage.is_won:
        deal.status = Deal.DealStatus.WON
        deal.closed_at = now
    elif to_stage.is_lost:
        deal.status = Deal.DealStatus.LOST
        deal.closed_at = now
        if loss_reason:
            deal.loss_reason = loss_reason
    else:
        deal.status = Deal.DealStatus.OPEN
        deal.closed_at = None

    deal.save(
        update_fields=[
            "stage",
            "probability",
            "stage_entered_at",
            "is_stale",
            "status",
            "closed_at",
            "loss_reason",
            "updated_at",
        ]
    )

    DealStageHistory.objects.create(
        deal=deal,
        from_stage=previous_stage,
        to_stage=to_stage,
        changed_by=changed_by
        if getattr(changed_by, "is_authenticated", False)
        else None,
        reason=reason,
    )

    transaction.on_commit(
        lambda: sync_pipeline_cache_task.delay(
            deal_id=deal.id,
            stage_id=to_stage.id,
            owner_id=deal.owner_id,
        )
    )
    return deal


def list_deals(
    *,
    status: str | None = None,
    stage_id: int | None = None,
    owner_id: int | None = None,
    only_stale: bool = False,
) -> list[dict[str, Any]]:
    return get_deals_cached(
        status=status,
        stage_id=stage_id,
        owner_id=owner_id,
        only_stale=only_stale,
    )


def get_deal_overview(deal_id: int) -> dict[str, Any] | None:
    return get_deal_detail_cached(deal_id=deal_id)


def get_summary_metrics() -> dict[str, Any]:
    return get_pipeline_summary()


def dispatch_pipeline_maintenance() -> dict[str, str]:
    stale_job = flag_stale_deals_task.delay()
    audit_job = audit_pipeline_deals_task.delay()
    refresh_job = refresh_pipeline_summary_task.delay()
    return {
        "stale_check_task_id": stale_job.id,
        "audit_task_id": audit_job.id,
        "refresh_task_id": refresh_job.id,
    }
