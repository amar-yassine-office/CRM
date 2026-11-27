from datetime import timedelta
from decimal import Decimal

from celery import shared_task
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .cache import invalidate_pipeline_cache, set_pipeline_summary
from .models import Deal


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def flag_stale_deals_task(self) -> dict:
    """Marks open deals as stale when time in current stage exceeds stage.stale_after_days."""
    now = timezone.now()
    flagged_count = 0
    unflagged_count = 0

    open_deals = Deal.objects.filter(status=Deal.DealStatus.OPEN).select_related(
        "stage"
    )
    for deal in open_deals.iterator(chunk_size=200):
        threshold = now - timedelta(days=deal.stage.stale_after_days)
        should_be_stale = deal.stage_entered_at <= threshold
        if should_be_stale and not deal.is_stale:
            deal.is_stale = True
            deal.save(update_fields=["is_stale", "updated_at"])
            flagged_count += 1
        elif not should_be_stale and deal.is_stale:
            deal.is_stale = False
            deal.save(update_fields=["is_stale", "updated_at"])
            unflagged_count += 1

    if flagged_count or unflagged_count:
        invalidate_pipeline_cache()
        refresh_pipeline_summary_task.delay()

    return {
        "flagged_stale": flagged_count,
        "cleared_stale": unflagged_count,
        "checked_at": now.isoformat(),
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def audit_pipeline_deals_task(self) -> dict:
    """Audits deals for missing close dates, zero amounts on open deals, or won/lost mismatches."""
    today = timezone.localdate()

    overdue_open_deals = list(
        Deal.objects.filter(
            status=Deal.DealStatus.OPEN,
            expected_close_date__isnull=False,
            expected_close_date__lt=today,
        ).values_list("deal_code", flat=True)
    )

    zero_value_open_deals = list(
        Deal.objects.filter(
            status=Deal.DealStatus.OPEN,
            amount__lte=Decimal("0.00"),
        ).values_list("deal_code", flat=True)
    )

    stage_status_mismatches = list(
        Deal.objects.filter(
            Q(status=Deal.DealStatus.WON, stage__is_won=False)
            | Q(status=Deal.DealStatus.LOST, stage__is_lost=False)
        ).values_list("deal_code", flat=True)
    )

    return {
        "overdue_open_deal_codes": overdue_open_deals,
        "zero_value_open_deal_codes": zero_value_open_deals,
        "stage_status_mismatch_codes": stage_status_mismatches,
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def refresh_pipeline_summary_task(self) -> dict:
    """Recomputes and stores aggregated pipeline metrics in cache."""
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
    set_pipeline_summary(summary)
    return summary


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def sync_pipeline_cache_task(
    self,
    deal_id: int | None = None,
    stage_id: int | None = None,
    owner_id: int | None = None,
) -> None:
    """Invalidates affected pipeline cache keys and refreshes summary."""
    invalidate_pipeline_cache(deal_id=deal_id, stage_id=stage_id, owner_id=owner_id)
    refresh_pipeline_summary_task.delay()
