from django.db import transaction
from django.utils import timezone

from .models import Lead, LeadConversion, LeadNote, LeadSource
from .tasks import (
    invalidate_leads_cache_task,
    notify_lead_assigned_task,
    recalculate_lead_score_task,
)


def create_lead(
    *,
    full_name: str,
    email: str,
    created_by,
    phone: str = "",
    job_title: str = "",
    company_name: str = "",
    country: str = "",
    city: str = "",
    segment: str = Lead.SegmentType.B2C,
    priority: str = Lead.Priority.MEDIUM,
    interested_model: str = "",
    estimated_quantity: int = 1,
    estimated_budget=None,
    source: LeadSource | None = None,
    assigned_to=None,
    next_follow_up_at=None,
) -> Lead:
    """إنشاء Lead جديد وإطلاق مهام حساب النقاط، الإشعار، وتحديث الكاش بعد Commit."""
    with transaction.atomic():
        lead = Lead.objects.create(
            full_name=full_name,
            email=email,
            phone=phone,
            job_title=job_title,
            company_name=company_name,
            country=country,
            city=city,
            segment=segment,
            priority=priority,
            interested_model=interested_model,
            estimated_quantity=estimated_quantity,
            estimated_budget=estimated_budget,
            source=source,
            assigned_to=assigned_to,
            created_by=created_by,
            next_follow_up_at=next_follow_up_at,
        )

        lead_id = lead.pk
        assignee_id = assigned_to.pk if assigned_to else None

        def _dispatch_tasks():
            recalculate_lead_score_task.delay(lead_id)
            if assignee_id:
                notify_lead_assigned_task.delay(lead_id, assignee_id)
            invalidate_leads_cache_task.delay(user_id=assignee_id)

        transaction.on_commit(_dispatch_tasks)

    return lead


def assign_lead(*, lead: Lead, assignee) -> Lead:
    """تعيين أو إعادة تعيين Lead لمندوب مبيعات وإرسال إشعار في الخلفية."""
    previous_assignee_id = lead.assigned_to_id

    with transaction.atomic():
        lead.assigned_to = assignee
        if lead.status == Lead.Status.NEW:
            lead.status = Lead.Status.CONTACTED
            lead.last_contacted_at = timezone.now()
        lead.save(
            update_fields=["assigned_to", "status", "last_contacted_at", "updated_at"]
        )

        lead_id = lead.pk
        new_assignee_id = assignee.pk if assignee else None

        def _dispatch_tasks():
            if new_assignee_id and new_assignee_id != previous_assignee_id:
                notify_lead_assigned_task.delay(lead_id, new_assignee_id)
            invalidate_leads_cache_task.delay(user_id=previous_assignee_id)
            invalidate_leads_cache_task.delay(user_id=new_assignee_id)

        transaction.on_commit(_dispatch_tasks)

    return lead


def add_lead_note(
    *, lead: Lead, author, content: str, is_pinned: bool = False
) -> LeadNote:
    """إضافة ملاحظة للـ Lead وتحديث وقت آخر تواصل."""
    with transaction.atomic():
        note = LeadNote.objects.create(
            lead=lead,
            author=author,
            content=content,
            is_pinned=is_pinned,
        )
        lead.last_contacted_at = timezone.now()
        if lead.status == Lead.Status.NEW:
            lead.status = Lead.Status.CONTACTED
        lead.save(update_fields=["last_contacted_at", "status", "updated_at"])

        lead_id = lead.pk
        assignee_id = lead.assigned_to_id

        transaction.on_commit(
            lambda: (
                recalculate_lead_score_task.delay(lead_id),
                invalidate_leads_cache_task.delay(user_id=assignee_id),
            )
        )

    return note


def mark_lead_converted(
    *,
    lead: Lead,
    converted_by,
    account_id: int | None = None,
    contact_id: int | None = None,
    deal_id: int | None = None,
    notes: str = "",
) -> LeadConversion:
    """توثيق تحويل Lead إلى سجل تحويلي وتحديث حالته."""
    if hasattr(lead, "conversion"):
        raise ValueError("This lead has already been converted.")

    with transaction.atomic():
        conversion = LeadConversion.objects.create(
            lead=lead,
            converted_by=converted_by,
            converted_account_id=account_id,
            converted_contact_id=contact_id,
            converted_deal_id=deal_id,
            notes=notes,
        )
        lead.status = Lead.Status.CONVERTED
        lead.save(update_fields=["status", "updated_at"])

        assignee_id = lead.assigned_to_id
        transaction.on_commit(
            lambda: invalidate_leads_cache_task.delay(user_id=assignee_id)
        )

    return conversion
