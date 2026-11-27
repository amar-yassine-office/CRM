from django.contrib import admin

# Register your models here.
from unfold.admin import ModelAdmin, TabularInline

from .models import RMARequest, RMAShipment, SupportTicket, TicketComment


class TicketCommentInline(TabularInline):
    model = TicketComment
    extra = 0
    fields = ("author", "is_internal", "body", "created_at")
    readonly_fields = ("created_at",)
    autocomplete_fields = ("author",)
    show_change_link = True


class RMAShipmentInline(TabularInline):
    model = RMAShipment
    extra = 0
    fields = (
        "direction",
        "carrier_name",
        "tracking_number",
        "status",
        "shipping_cost",
        "shipped_at",
        "delivered_at",
    )
    show_change_link = True


@admin.register(SupportTicket)
class SupportTicketAdmin(ModelAdmin):
    list_display = (
        "ticket_number",
        "subject",
        "device",
        "status",
        "priority",
        "channel",
        "assigned_agent",
        "sla_due_at",
        "is_sla_breached",
        "resolved_at",
    )
    list_filter = (
        "status",
        "priority",
        "channel",
        "is_sla_breached",
        "assigned_agent",
    )
    search_fields = (
        "ticket_number",
        "subject",
        "description",
        "device__imei_1",
        "device__serial_number",
    )
    autocomplete_fields = ("device", "assigned_agent")
    readonly_fields = ("first_responded_at", "resolved_at", "created_at", "updated_at")
    inlines = (TicketCommentInline,)
    list_per_page = 25

    fieldsets = (
        (
            "Ticket Details & Device",
            {
                "fields": (
                    ("ticket_number", "subject"),
                    ("status", "priority", "channel"),
                    ("device", "assigned_agent"),
                    ("account_id_ref", "contact_id_ref"),
                )
            },
        ),
        (
            "SLA & Lifecycle Timestamps",
            {
                "fields": (
                    ("sla_due_at", "is_sla_breached"),
                    ("first_responded_at", "resolved_at"),
                )
            },
        ),
        (
            "Description & Audit",
            {
                "fields": (
                    "description",
                    ("created_at", "updated_at"),
                )
            },
        ),
    )


@admin.register(RMARequest)
class RMARequestAdmin(ModelAdmin):
    list_display = (
        "rma_number",
        "device",
        "ticket",
        "status",
        "disposition",
        "credit_or_fee_amount",
        "currency",
        "approved_by",
        "completed_at",
    )
    list_filter = (
        "status",
        "disposition",
        "currency",
        "approved_by",
    )
    search_fields = (
        "rma_number",
        "reason_summary",
        "device__imei_1",
        "device__serial_number",
        "ticket__ticket_number",
    )
    autocomplete_fields = ("ticket", "device", "approved_by")
    readonly_fields = (
        "authorized_at",
        "received_at",
        "completed_at",
        "created_at",
        "updated_at",
    )
    inlines = (RMAShipmentInline,)
    list_per_page = 25

    fieldsets = (
        (
            "RMA Identity & Links",
            {
                "fields": (
                    ("rma_number", "status", "disposition"),
                    ("device", "ticket"),
                    ("warranty_claim_id_ref", "approved_by"),
                )
            },
        ),
        (
            "Inspection & Financial Adjustment",
            {
                "fields": (
                    "reason_summary",
                    "inspection_notes",
                    ("credit_or_fee_amount", "currency"),
                )
            },
        ),
        (
            "Milestones & Timestamps",
            {
                "fields": (
                    ("authorized_at", "received_at", "completed_at"),
                    ("created_at", "updated_at"),
                )
            },
        ),
    )


@admin.register(RMAShipment)
class RMAShipmentAdmin(ModelAdmin):
    list_display = (
        "tracking_number",
        "rma_request",
        "direction",
        "carrier_name",
        "status",
        "shipping_cost",
        "shipped_at",
        "delivered_at",
    )
    list_filter = ("direction", "status", "carrier_name")
    search_fields = (
        "tracking_number",
        "carrier_name",
        "rma_request__rma_number",
        "rma_request__device__imei_1",
    )
    autocomplete_fields = ("rma_request",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(TicketComment)
class TicketCommentAdmin(ModelAdmin):
    list_display = ("id", "ticket", "author", "is_internal", "created_at")
    list_filter = ("is_internal", "author")
    search_fields = ("ticket__ticket_number", "body", "author__username")
    autocomplete_fields = ("ticket", "author")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
