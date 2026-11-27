from django.contrib import admin

# Register your models here.
from unfold.admin import ModelAdmin, TabularInline

from .models import (
    CampaignMetricSnapshot,
    LaunchAllocation,
    MarketingCampaign,
    ProductLaunch,
)


class MarketingCampaignInline(TabularInline):
    model = MarketingCampaign
    extra = 0
    fields = (
        "campaign_code",
        "name",
        "campaign_type",
        "status",
        "budget_amount",
        "spent_amount",
        "start_date",
        "end_date",
    )
    show_change_link = True


class LaunchAllocationInline(TabularInline):
    model = LaunchAllocation
    extra = 0
    fields = (
        "purpose",
        "campaign",
        "target_account_id_ref",
        "allocated_units",
        "fulfilled_units",
    )
    autocomplete_fields = ("campaign",)
    show_change_link = True


class CampaignMetricSnapshotInline(TabularInline):
    model = CampaignMetricSnapshot
    extra = 0
    fields = (
        "snapshot_date",
        "impressions",
        "clicks",
        "leads_captured",
        "qualified_deals",
        "attributed_revenue",
        "spend_delta",
    )
    show_change_link = True


@admin.register(ProductLaunch)
class ProductLaunchAdmin(ModelAdmin):
    list_display = (
        "launch_code",
        "name",
        "smartphone_model",
        "region_code",
        "status",
        "target_units",
        "launch_budget",
        "currency",
        "launch_date",
        "owner",
        "is_active",
    )
    list_filter = (
        "status",
        "region_code",
        "is_active",
        "smartphone_model__brand",
        "owner",
    )
    search_fields = (
        "launch_code",
        "name",
        "region_code",
        "smartphone_model__name",
        "smartphone_model__model_code",
    )
    autocomplete_fields = ("smartphone_model", "owner")
    readonly_fields = ("created_at", "updated_at")
    inlines = (MarketingCampaignInline, LaunchAllocationInline)
    list_per_page = 25

    fieldsets = (
        (
            "Launch Identity & Model",
            {
                "fields": (
                    ("launch_code", "name"),
                    ("smartphone_model", "region_code"),
                    ("status", "owner", "is_active"),
                )
            },
        ),
        (
            "Targets, Budget & Schedule",
            {
                "fields": (
                    ("target_units", "launch_budget", "currency"),
                    ("pre_order_start_date", "launch_date", "end_date"),
                )
            },
        ),
        (
            "Summary & Timestamps",
            {
                "fields": (
                    "summary",
                    ("created_at", "updated_at"),
                )
            },
        ),
    )


@admin.register(MarketingCampaign)
class MarketingCampaignAdmin(ModelAdmin):
    list_display = (
        "campaign_code",
        "name",
        "launch",
        "campaign_type",
        "status",
        "budget_amount",
        "spent_amount",
        "currency",
        "generated_leads",
        "target_leads",
        "owner",
    )
    list_filter = (
        "status",
        "campaign_type",
        "currency",
        "launch",
        "owner",
    )
    search_fields = (
        "campaign_code",
        "name",
        "launch__name",
        "launch__launch_code",
    )
    autocomplete_fields = ("launch", "owner")
    readonly_fields = ("created_at", "updated_at")
    inlines = (LaunchAllocationInline, CampaignMetricSnapshotInline)
    list_per_page = 25

    fieldsets = (
        (
            "Campaign Identity & Launch",
            {
                "fields": (
                    ("campaign_code", "name"),
                    ("launch", "owner"),
                    ("campaign_type", "status"),
                )
            },
        ),
        (
            "Budget, Leads & Dates",
            {
                "fields": (
                    ("budget_amount", "spent_amount", "currency"),
                    ("target_leads", "generated_leads"),
                    ("start_date", "end_date"),
                )
            },
        ),
        (
            "Notes & Timestamps",
            {
                "fields": (
                    "notes",
                    ("created_at", "updated_at"),
                )
            },
        ),
    )


@admin.register(LaunchAllocation)
class LaunchAllocationAdmin(ModelAdmin):
    list_display = (
        "id",
        "launch",
        "campaign",
        "purpose",
        "target_account_id_ref",
        "allocated_units",
        "fulfilled_units",
    )
    list_filter = ("purpose", "launch")
    search_fields = (
        "launch__launch_code",
        "launch__name",
        "campaign__campaign_code",
        "notes",
    )
    autocomplete_fields = ("launch", "campaign")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(CampaignMetricSnapshot)
class CampaignMetricSnapshotAdmin(ModelAdmin):
    list_display = (
        "campaign",
        "snapshot_date",
        "impressions",
        "clicks",
        "leads_captured",
        "qualified_deals",
        "attributed_revenue",
        "spend_delta",
    )
    list_filter = ("snapshot_date", "campaign__campaign_type")
    search_fields = ("campaign__campaign_code", "campaign__name")
    autocomplete_fields = ("campaign",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
