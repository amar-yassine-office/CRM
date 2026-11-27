from django.core.cache import cache
from django.db.models import Avg, Count, Q
from django.utils import timezone

from .models import Lead, LeadSource

ACTIVE_SOURCES_CACHE_KEY = "leads:active_sources:v1"
GLOBAL_SUMMARY_CACHE_KEY = "leads:summary:global:v1"

ACTIVE_SOURCES_TTL = 60 * 60  # ساعة واحدة
SUMMARY_TTL = 60 * 5  # 5 دقائق


def assigned_summary_cache_key(user_id: int) -> str:
    """مفتاح كاش معزول لكل مستخدم/مندوب لتجنب تسريب أو خلط البيانات."""
    return f"leads:summary:assignee:{user_id}:v1"


def get_active_lead_sources(*, force_refresh: bool = False):
    """جلب مصادر العملاء المحتملين النشطة من الكاش أو قاعدة البيانات."""
    if not force_refresh:
        cached = cache.get(ACTIVE_SOURCES_CACHE_KEY)
        if cached is not None:
            return cached

    sources = list(
        LeadSource.objects.filter(is_active=True)
        .order_by("name")
        .values("id", "name", "slug", "channel")
    )
    cache.set(ACTIVE_SOURCES_CACHE_KEY, sources, timeout=ACTIVE_SOURCES_TTL)
    return sources


def get_leads_summary(*, force_refresh: bool = False) -> dict:
    """حساب وتخزين ملخص إحصائيات الـ Leads على مستوى النظام."""
    if not force_refresh:
        cached = cache.get(GLOBAL_SUMMARY_CACHE_KEY)
        if cached is not None:
            return cached

    now = timezone.now()
    aggregates = Lead.objects.filter(is_archived=False).aggregate(
        total=Count("id"),
        b2b_count=Count("id", filter=Q(segment=Lead.SegmentType.B2B)),
        b2c_count=Count("id", filter=Q(segment=Lead.SegmentType.B2C)),
        new_count=Count("id", filter=Q(status=Lead.Status.NEW)),
        contacted_count=Count("id", filter=Q(status=Lead.Status.CONTACTED)),
        qualified_count=Count("id", filter=Q(status=Lead.Status.QUALIFIED)),
        converted_count=Count("id", filter=Q(status=Lead.Status.CONVERTED)),
        overdue_follow_ups=Count(
            "id",
            filter=Q(next_follow_up_at__lt=now)
            & ~Q(status__in=[Lead.Status.CONVERTED, Lead.Status.UNQUALIFIED]),
        ),
        avg_score=Avg("score"),
    )

    summary = {
        "total": aggregates["total"] or 0,
        "b2b_count": aggregates["b2b_count"] or 0,
        "b2c_count": aggregates["b2c_count"] or 0,
        "by_status": {
            "new": aggregates["new_count"] or 0,
            "contacted": aggregates["contacted_count"] or 0,
            "qualified": aggregates["qualified_count"] or 0,
            "converted": aggregates["converted_count"] or 0,
        },
        "overdue_follow_ups": aggregates["overdue_follow_ups"] or 0,
        "avg_score": round(float(aggregates["avg_score"] or 0.0), 2),
    }

    cache.set(GLOBAL_SUMMARY_CACHE_KEY, summary, timeout=SUMMARY_TTL)
    return summary


def get_assigned_leads_summary(user_id: int, *, force_refresh: bool = False) -> dict:
    """حساب وتخزين ملخص الـ Leads الخاصة بمندوب مبيعات محدد."""
    key = assigned_summary_cache_key(user_id)
    if not force_refresh:
        cached = cache.get(key)
        if cached is not None:
            return cached

    now = timezone.now()
    aggregates = Lead.objects.filter(
        is_archived=False,
        assigned_to_id=user_id,
    ).aggregate(
        assigned_total=Count("id"),
        qualified_count=Count("id", filter=Q(status=Lead.Status.QUALIFIED)),
        converted_count=Count("id", filter=Q(status=Lead.Status.CONVERTED)),
        overdue_follow_ups=Count(
            "id",
            filter=Q(next_follow_up_at__lt=now)
            & ~Q(status__in=[Lead.Status.CONVERTED, Lead.Status.UNQUALIFIED]),
        ),
    )

    summary = {
        "user_id": user_id,
        "assigned_total": aggregates["assigned_total"] or 0,
        "qualified_count": aggregates["qualified_count"] or 0,
        "converted_count": aggregates["converted_count"] or 0,
        "overdue_follow_ups": aggregates["overdue_follow_ups"] or 0,
    }

    cache.set(key, summary, timeout=SUMMARY_TTL)
    return summary


def invalidate_leads_cache(user_id: int | None = None):
    """إبطال مفاتيح الكاش عند إنشاء أو تعديل أو تحويل Lead أو مصدر."""
    keys_to_delete = [
        ACTIVE_SOURCES_CACHE_KEY,
        GLOBAL_SUMMARY_CACHE_KEY,
    ]
    if user_id is not None:
        keys_to_delete.append(assigned_summary_cache_key(user_id))

    cache.delete_many(keys_to_delete)
