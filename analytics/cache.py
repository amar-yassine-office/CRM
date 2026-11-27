from __future__ import annotations

from typing import Any

from django.core.cache import cache
from django.utils import timezone

from .models import AnalyticsSnapshot, KPIDefinition

DEFAULT_TIMEOUT = 60 * 15  # 15 minutes
DASHBOARD_TIMEOUT = 60 * 30  # 30 minutes


def _executive_dashboard_key() -> str:
    return "analytics:executive_dashboard:v1"


def _kpi_series_key(
    kpi_code: str,
    granularity: str = AnalyticsSnapshot.Granularity.DAILY,
    dimension_key: str = "GLOBAL",
    limit: int = 30,
) -> str:
    return (
        f"analytics:kpi_series:v1:"
        f"code={kpi_code.upper()}:"
        f"gran={granularity}:"
        f"dim={dimension_key.upper()}:"
        f"limit={limit}"
    )


def _active_kpis_key(domain: str | None = None) -> str:
    return f"analytics:active_kpis:v1:domain={domain or 'all'}"


def set_executive_dashboard(
    data: dict[str, Any],
    timeout: int = DASHBOARD_TIMEOUT,
) -> dict[str, Any]:
    cache.set(_executive_dashboard_key(), data, timeout=timeout)
    return data


def get_executive_dashboard_cached(
    timeout: int = DASHBOARD_TIMEOUT,
) -> dict[str, Any] | None:
    return cache.get(_executive_dashboard_key())


def get_active_kpis_cached(
    domain: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _active_kpis_key(domain=domain)
    cached = cache.get(key)
    if cached is not None:
        return cached

    qs = KPIDefinition.objects.filter(is_active=True).order_by("domain", "name")
    if domain:
        qs = qs.filter(domain=domain)

    payload = [
        {
            "id": kpi.id,
            "code": kpi.code,
            "name": kpi.name,
            "domain": kpi.domain,
            "aggregation_type": kpi.aggregation_type,
            "unit": kpi.unit,
            "target_value": str(kpi.target_value)
            if kpi.target_value is not None
            else None,
        }
        for kpi in qs
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def get_kpi_series_cached(
    kpi_code: str,
    granularity: str = AnalyticsSnapshot.Granularity.DAILY,
    dimension_key: str = "GLOBAL",
    limit: int = 30,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _kpi_series_key(
        kpi_code=kpi_code,
        granularity=granularity,
        dimension_key=dimension_key,
        limit=limit,
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    snapshots = (
        AnalyticsSnapshot.objects.filter(
            kpi__code__iexact=kpi_code,
            kpi__is_active=True,
            granularity=granularity,
            dimension_key__iexact=dimension_key,
        )
        .select_related("kpi")
        .order_by("-period_start")[:limit]
    )

    payload = [
        {
            "id": snap.id,
            "kpi_code": snap.kpi.code,
            "unit": snap.kpi.unit,
            "granularity": snap.granularity,
            "dimension_key": snap.dimension_key,
            "period_start": snap.period_start.isoformat(),
            "period_end": snap.period_end.isoformat(),
            "value": str(snap.value),
            "computed_at": timezone.now().isoformat(),
        }
        for snap in reversed(list(snapshots))
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def invalidate_analytics_cache(
    kpi_code: str | None = None,
    domain: str | None = None,
) -> None:
    keys_to_delete: list[str] = [_executive_dashboard_key()]

    domains: list[str | None] = [None] + [
        choice for choice, _ in KPIDefinition.Domain.choices
    ]
    if domain and domain not in domains:
        domains.append(domain)

    for dom in domains:
        keys_to_delete.append(_active_kpis_key(domain=dom))

    if kpi_code:
        granularities = [choice for choice, _ in AnalyticsSnapshot.Granularity.choices]
        for gran in granularities:
            for lim in (7, 14, 30, 90):
                keys_to_delete.append(
                    _kpi_series_key(
                        kpi_code=kpi_code,
                        granularity=gran,
                        dimension_key="GLOBAL",
                        limit=lim,
                    )
                )

    cache.delete_many(list(dict.fromkeys(keys_to_delete)))
