from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction

from .cache import (
    get_active_kpis_cached,
    get_executive_dashboard_cached,
    get_kpi_series_cached,
)
from .models import AnalyticsSnapshot, KPIDefinition, ReportExportJob
from .tasks import (
    capture_daily_snapshots_task,
    evaluate_alert_rules_task,
    process_report_export_job_task,
    refresh_executive_dashboard_task,
    sync_analytics_cache_task,
)


@transaction.atomic
def record_kpi_snapshot(
    *,
    kpi: KPIDefinition,
    value: Decimal,
    period_start: date,
    period_end: date,
    granularity: str = AnalyticsSnapshot.Granularity.DAILY,
    dimension_key: str = "GLOBAL",
    metadata: dict[str, Any] | None = None,
) -> AnalyticsSnapshot:
    if period_end < period_start:
        raise ValidationError("period_end cannot be earlier than period_start.")

    snapshot, _ = AnalyticsSnapshot.objects.update_or_create(
        kpi=kpi,
        granularity=granularity,
        period_start=period_start,
        dimension_key=dimension_key.strip().upper() or "GLOBAL",
        defaults={
            "period_end": period_end,
            "value": value,
            "metadata": metadata or {},
        },
    )

    transaction.on_commit(
        lambda: sync_analytics_cache_task.delay(
            kpi_code=kpi.code,
            domain=kpi.domain,
        )
    )
    return snapshot


@transaction.atomic
def create_report_export_job(
    *,
    domain: str,
    export_format: str = ReportExportJob.ExportFormat.CSV,
    requested_by: Any = None,
    date_from: date | None = None,
    date_to: date | None = None,
    filters: dict[str, Any] | None = None,
) -> ReportExportJob:
    if date_from and date_to and date_to < date_from:
        raise ValidationError("date_to cannot be earlier than date_from.")

    job_code = f"EXP-{uuid4().hex[:10].upper()}"
    job = ReportExportJob.objects.create(
        job_code=job_code,
        domain=domain,
        export_format=export_format,
        status=ReportExportJob.JobStatus.PENDING,
        requested_by=requested_by
        if getattr(requested_by, "is_authenticated", False)
        else None,
        date_from=date_from,
        date_to=date_to,
        filters=filters or {},
    )

    transaction.on_commit(lambda: process_report_export_job_task.delay(job.id))
    return job


def get_executive_dashboard() -> dict[str, Any]:
    cached = get_executive_dashboard_cached()
    if cached is not None:
        return cached
    return refresh_executive_dashboard_task()


def list_active_kpis(*, domain: str | None = None) -> list[dict[str, Any]]:
    return get_active_kpis_cached(domain=domain)


def get_kpi_series(
    *,
    kpi_code: str,
    granularity: str = AnalyticsSnapshot.Granularity.DAILY,
    dimension_key: str = "GLOBAL",
    limit: int = 30,
) -> list[dict[str, Any]]:
    return get_kpi_series_cached(
        kpi_code=kpi_code,
        granularity=granularity,
        dimension_key=dimension_key,
        limit=limit,
    )


def dispatch_analytics_maintenance() -> dict[str, str]:
    dashboard_job = refresh_executive_dashboard_task.delay()
    snapshots_job = capture_daily_snapshots_task.delay()
    alerts_job = evaluate_alert_rules_task.delay()
    return {
        "dashboard_refresh_task_id": dashboard_job.id,
        "daily_snapshots_task_id": snapshots_job.id,
        "alert_evaluation_task_id": alerts_job.id,
    }
