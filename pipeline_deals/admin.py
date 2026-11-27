from django.contrib import admin

# Register your models here.
from unfold.admin import ModelAdmin, TabularInline

from .models import Deal, DealLineItem, DealStageHistory, PipelineStage


class DealLineItemInline(TabularInline):
    model = DealLineItem
    extra = 0
    fields = ("sku", "quantity", "unit_price", "discount_percent")
    autocomplete_fields = ("sku",)
    show_change_link = True


class DealStageHistoryInline(TabularInline):
    model = DealStageHistory
    extra = 0
    fields = ("from_stage", "to_stage", "changed_by", "reason", "created_at")
    readonly_fields = ("from_stage", "to_stage", "changed_by", "reason", "created_at")
    can_delete = False
    show_change_link = False


@admin.register(PipelineStage)
class PipelineStageAdmin(ModelAdmin):
    list_display = (
        "order",
        "name",
        "code",
        "win_probability",
        "stale_after_days",
        "is_won",
        "is_lost",
        "is_active",
    )
    list_filter = ("is_won", "is_lost", "is_active")
    search_fields = ("name", "code")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(Deal)
class DealAdmin(ModelAdmin):
    list_display = (
        "title",
        "deal_code",
        "stage",
        "status",
        "deal_type",
        "amount",
        "currency",
        "probability",
        "expected_units",
        "expected_close_date",
        "is_stale",
        "owner",
    )
    list_filter = (
        "status",
        "deal_type",
        "stage",
        "is_stale",
        "currency",
        "owner",
    )
    search_fields = (
        "title",
        "deal_code",
        "stage__name",
        "owner__username",
        "owner__email",
    )
    autocomplete_fields = ("stage", "owner")
    readonly_fields = ("stage_entered_at", "closed_at", "created_at", "updated_at")
    inlines = (DealLineItemInline, DealStageHistoryInline)
    list_per_page = 25

    fieldsets = (
        (
            "Deal Identity & Stage",
            {
                "fields": (
                    ("title", "deal_code"),
                    ("stage", "status", "deal_type"),
                    ("owner", "is_stale"),
                )
            },
        ),
        (
            "Value, Volume & Timeline",
            {
                "fields": (
                    ("amount", "currency", "probability"),
                    ("expected_units", "expected_close_date"),
                    ("stage_entered_at", "closed_at"),
                )
            },
        ),
        (
            "External References & Notes",
            {
                "fields": (
                    (
                        "account_id_ref",
                        "primary_contact_id_ref",
                        "assigned_accountant_id_ref",
                    ),
                    "loss_reason",
                    "notes",
                    ("created_at", "updated_at"),
                )
            },
        ),
    )


@admin.register(DealLineItem)
class DealLineItemAdmin(ModelAdmin):
    list_display = ("deal", "sku", "quantity", "unit_price", "discount_percent")
    list_filter = ("sku__region_code", "sku__stock_status")
    search_fields = ("deal__deal_code", "deal__title", "sku__sku_code")
    autocomplete_fields = ("deal", "sku")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(DealStageHistory)
class DealStageHistoryAdmin(ModelAdmin):
    list_display = (
        "deal",
        "from_stage",
        "to_stage",
        "changed_by",
        "reason",
        "created_at",
    )
    list_filter = ("to_stage", "from_stage")
    search_fields = ("deal__deal_code", "deal__title", "reason")
    autocomplete_fields = ("deal", "from_stage", "to_stage", "changed_by")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
