import logging

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils import timezone

logger = logging.getLogger(__name__)


def invalidate_leads_cache(user_id: int | None = None):
    """يمسح مفاتيح الكاش المرتبطة بقوائم أو إحصائيات الـ Leads."""
    cache.delete("leads:summary:global")
    if user_id:
        cache.delete(f"leads:assigned:{user_id}")


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=10,
    retry_jitter=True,
    max_retries=3,
)
def notify_lead_assigned_task(self, lead_id: int, assignee_id: int):
    """إرسال إشعار/بريد إلكتروني لمندوب المبيعات عند تعيين Lead جديد له."""
    from django.contrib.auth import get_user_model

    from .models import Lead

    User = get_user_model()
    lead = (
        Lead.objects.select_related("source", "assigned_to").filter(pk=lead_id).first()
    )
    assignee = User.objects.filter(pk=assignee_id, is_active=True).first()

    if not lead or not assignee or not assignee.email:
        logger.warning(
            "Skipping lead assignment notification: lead=%s, assignee=%s",
            lead_id,
            assignee_id,
        )
        return

    subject = f"[CRM Lead] New Lead Assigned: {lead.full_name}"
    message = (
        f"Hello {assignee.get_full_name() or assignee.email},\n\n"
        f"A lead has been assigned to you:\n"
        f"- Name: {lead.full_name}\n"
        f"- Segment: {lead.get_segment_display()}\n"
        f"- Company: {lead.company_name or 'N/A'}\n"
        f"- Interested Model: {lead.interested_model or 'N/A'}\n"
        f"- Estimated Qty: {lead.estimated_quantity}\n"
        f"- Score: {lead.score}/100\n"
    )

    send_mail(
        subject=subject,
        message=message,
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@crm.local"),
        recipient_list=[assignee.email],
        fail_silently=False,
    )
    logger.info(
        "Sent assignment notification for lead=%s to user=%s", lead_id, assignee_id
    )


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=5,
    max_retries=3,
)
def recalculate_lead_score_task(self, lead_id: int):
    """حساب وتحديث نقاط التأهيل (Score) للـ Lead في الخلفية بناءً على معايير واضحة."""
    from .models import Lead

    lead = Lead.objects.select_related("source").filter(pk=lead_id).first()
    if not lead or lead.status == Lead.Status.CONVERTED:
        return

    score = 0
    if lead.email:
        score += 15
    if lead.phone:
        score += 15
    if lead.segment == Lead.SegmentType.B2B and lead.company_name:
        score += 25
    if lead.interested_model:
        score += 15
    if lead.estimated_quantity >= 50 and lead.segment == Lead.SegmentType.B2B:
        score += 20
    elif lead.estimated_quantity >= 1:
        score += 5
    if lead.source and lead.source.is_active:
        score += 10

    final_score = min(score, 100)
    if lead.score != final_score:
        Lead.objects.filter(pk=lead.pk).update(score=final_score)
        invalidate_leads_cache(user_id=lead.assigned_to_id)

    logger.info("Updated lead=%s score to %s", lead_id, final_score)


@shared_task
def scan_overdue_follow_ups_task():
    """مهمة مجدولة (Celery Beat) لفحص مواعيد المتابعة المتأخرة وتسجيل تنبيه لها."""
    from .models import Lead

    now = timezone.now()
    overdue_ids = list(
        Lead.objects.filter(
            is_archived=False,
            next_follow_up_at__lt=now,
        )
        .exclude(status__in=[Lead.Status.CONVERTED, Lead.Status.UNQUALIFIED])
        .values_list("id", flat=True)
    )

    logger.info("Found %s overdue leads for follow-up", len(overdue_ids))
    return {"overdue_count": len(overdue_ids), "lead_ids": overdue_ids}


@shared_task
def invalidate_leads_cache_task(user_id: int | None = None):
    """تنظيف الكاش في الخلفية بعد عمليات التعديل أو التحويل."""
    invalidate_leads_cache(user_id=user_id)
