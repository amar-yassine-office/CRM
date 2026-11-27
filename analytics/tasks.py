from datetime import timedelta
from decimal import Decimal

from celery import shared_task
from django.utils import timezone

from accountants.cache import get_accountants_summary
from devices_warranty.cache import get_warranty_summary
from marketing_launches.cache import get_marketing_summary
from pipeline_deals.cache import get_pipeline_summary
from products_catalog.cache import get_catalog_summary
from support_rma.cache import get_support_rma_summary

from .cache import (
    invalidate_analytics_cache,
    set_executive_dashboard,
)
from .models import (
    AnalyticsAlertRule,
    AnalyticsSnapshot,
    KPIDefinition,
    ReportExportJob,
)


def _evaluate_condition(value: Decimal, condition: str, threshold: Decimal) -> bool:
    if condition == AnalyticsAlertRule.Condition.GT:
        return value > threshold
    if condition == AnalyticsAlertRule.Condition.GTE:
        return value >= threshold
    if condition == AnalyticsAlertRule.Condition.LT:
        return value < threshold
    if condition == AnalyticsAlertRule.Condition.LTE:
        return value <= threshold
    return False


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def refresh_executive_dashboard_task(self) -> dict:
    """Aggregates cross-domain summaries into the cached executive dashboard."""
    dashboard = {
        "pipeline": get_pipeline_summary(),
        "catalog": get_catalog_summary(),
        "warranty": get_warranty_summary(),
        "support_rma": get_support_rma_summary(),
        "marketing": get_marketing_summary(),
        "accountants": get_accountants_summary(),
        "generated_at": timezone.now().isoformat(),
    }
    set_executive_dashboard(dashboard)
    return dashboard


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def capture_daily_snapshots_task(self) -> dict:
    """Records daily AnalyticsSnapshot entries for active KPIs from live domain metrics."""
    today = timezone.localdate()
    period_start = today - timedelta(days=1)
    period_end = period_start

    dashboard = refresh_executive_dashboard_task()
    domain_value_map: dict[str, Decimal] = {
        "OPEN_PIPELINE_AMOUNT": Decimal(
            str(dashboard["pipeline"].get("open_pipeline_amount", "0"))
        ),
        "WON_DEALS_AMOUNT": Decimal(str(dashboard["pipeline"].get("won_amount", "0"))),
        "ACTIVE_SKUS_COUNT": Decimal(str(dashboard["catalog"].get("active_skus", 0))),
        "ACTIVE_WARRANTY_DEVICES": Decimal(
            str(dashboard["warranty"].get("active_warranty_devices", 0))
        ),
        "OPEN_TICKETS_COUNT": Decimal(
            str(dashboard["support_rma"].get("open_tickets", 0))
        ),
        "ACTIVE_RMAS_COUNT": Decimal(
            str(dashboard["support_rma"].get("active_rmas", 0))
        ),
        "ACTIVE_CAMPAIGNS_COUNT": Decimal(
            str(dashboard["marketing"].get("active_campaigns", 0))
        ),
        "ACTIVE_ACCOUNTANTS_COUNT": Decimal(
            str(dashboard["accountants"].get("active_accountants", 0))
        ),
    }

    created_or_updated = 0
    for kpi in KPIDefinition.objects.filter(is_active=True):
        metric_val = domain_value_map.get(kpi.code.upper())
        if metric_val is None:
            continue

        AnalyticsSnapshot.objects.update_or_create(
            kpi=kpi,
            granularity=AnalyticsSnapshot.Granularity.DAILY,
            period_start=period_start,
            dimension_key="GLOBAL",
            defaults={
                "period_end": period_end,
                "value": metric_val,
                "metadata": {"source_task": "capture_daily_snapshots_task"},
            },
        )
        created_or_updated += 1
        invalidate_analytics_cache(kpi_code=kpi.code, domain=kpi.domain)

    return {
        "snapshots_upserted": created_or_updated,
        "period_start": str(period_start),
        "period_end": str(period_end),
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def evaluate_alert_rules_task(self) -> dict:
    """Evaluates active alert rules against the latest snapshot value for each KPI."""
    triggered_rules: list[str] = []
    now = timezone.now()

    rules = AnalyticsAlertRule.objects.filter(
        is_active=True,
        kpi__is_active=True,
    ).select_related("kpi")

    for rule in rules:
        latest_snap = (
            AnalyticsSnapshot.objects.filter(kpi=rule.kpi)
            .order_by("-period_start", "-created_at")
            .first()
        )
        if not latest_snap:
            continue

        if _evaluate_condition(latest_snap.value, rule.condition, rule.threshold_value):
            rule.last_triggered_at = now
            rule.save(update_fields=["last_triggered_at", "updated_at"])
            triggered_rules.append(rule.name)

    return {
        "triggered_rules": triggered_rules,
        "triggered_count": len(triggered_rules),
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def process_report_export_job_task(self, job_id: int) -> dict:
    """Processes a queued ReportExportJob and updates its status and row_count."""
    job = ReportExportJob.objects.filter(pk=job_id).first()
    if not job:
        return {"status": "missing", "job_id": job_id}

    job.status = ReportExportJob.JobStatus.PROCESSING
    job.save(update_fields=["status", "updated_at"])

    try:
        qs = AnalyticsSnapshot.objects.filter(kpi__domain=job.domain)
        if job.date_from:
            qs = qs.filter(period_start__gte=job.date_from)
        if job.date_to:
            qs = qs.filter(period_end__lte=job.date_to)

        count = qs.count()
        job.row_count = count
        job.file_path = f"exports/{job.job_code}.{job.export_format}"
        job.status = ReportExportJob.JobStatus.COMPLETED
        job.completed_at = timezone.now()
        job.error_message = ""
        job.save(
            update_fields=[
                "row_count",
                "file_path",
                "status",
                "completed_at",
                "error_message",
                "updated_at",
            ]
        )
        return {"job_code": job.job_code, "status": job.status, "row_count": count}
    except Exception as exc:
        job.status = ReportExportJob.JobStatus.FAILED
        job.error_message = str(exc)
        job.save(update_fields=["status", "error_message", "updated_at"])
        raise


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def sync_analytics_cache_task(
    self,
    kpi_code: str | None = None,
    domain: str | None = None,
) -> None:
    """Invalidates analytics cache keys and refreshes the executive dashboard."""
    invalidate_analytics_cache(kpi_code=kpi_code, domain=domain)
    refresh_executive_dashboard_task.delay()
