from django.contrib import admin

# Register your models here.
from unfold.admin import ModelAdmin, TabularInline

from .models import DeviceUnit, RepairLog, WarrantyClaim, WarrantyPolicy


class WarrantyClaimInline(TabularInline):
    model = WarrantyClaim
    extra = 0
    fields = (
        "claim_number",
        "issue_category",
        "status",
        "is_covered_by_warranty",
        "estimated_cost",
        "assigned_technician",
    )
    show_change_link = True


class RepairLogInline(TabularInline):
    model = RepairLog
    extra = 0
    fields = (
        "action_taken",
        "outcome",
        "labor_cost",
        "parts_cost",
        "technician",
        "completed_at",
    )
    show_change_link = True


@admin.register(WarrantyPolicy)
class WarrantyPolicyAdmin(ModelAdmin):
    list_display = (
        "name",
        "code",
        "coverage_type",
        "duration_months",
        "max_claims_allowed",
        "covers_accidental_damage",
        "covers_battery_degradation",
        "is_active",
    )
    list_filter = (
        "coverage_type",
        "covers_accidental_damage",
        "covers_battery_degradation",
        "is_active",
    )
    search_fields = ("name", "code", "terms_summary")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(DeviceUnit)
class DeviceUnitAdmin(ModelAdmin):
    list_display = (
        "serial_number",
        "imei_1",
        "sku",
        "warranty_policy",
        "warranty_status",
        "warranty_start_date",
        "warranty_end_date",
        "is_active",
    )
    list_filter = (
        "warranty_status",
        "warranty_policy",
        "is_active",
        "sku__smartphone_model__brand",
    )
    search_fields = (
        "serial_number",
        "imei_1",
        "imei_2",
        "sku__sku_code",
        "sku__smartphone_model__name",
        "warranty_policy__name",
    )
    autocomplete_fields = ("sku", "warranty_policy")
    readonly_fields = ("created_at", "updated_at")
    inlines = (WarrantyClaimInline,)
    list_per_page = 25

    fieldsets = (
        (
            "Device & Policy Identity",
            {
                "fields": (
                    ("serial_number", "imei_1", "imei_2"),
                    ("sku", "warranty_policy"),
                    ("warranty_status", "is_active"),
                )
            },
        ),
        (
            "Warranty Dates & References",
            {
                "fields": (
                    ("manufactured_date", "activated_at"),
                    ("warranty_start_date", "warranty_end_date"),
                    ("owner_account_id_ref", "source_order_id_ref"),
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


@admin.register(WarrantyClaim)
class WarrantyClaimAdmin(ModelAdmin):
    list_display = (
        "claim_number",
        "device",
        "issue_category",
        "status",
        "is_covered_by_warranty",
        "estimated_cost",
        "assigned_technician",
        "resolved_at",
    )
    list_filter = (
        "status",
        "issue_category",
        "is_covered_by_warranty",
        "assigned_technician",
    )
    search_fields = (
        "claim_number",
        "device__serial_number",
        "device__imei_1",
        "device__imei_2",
        "issue_description",
    )
    autocomplete_fields = ("device", "assigned_technician")
    readonly_fields = ("resolved_at", "created_at", "updated_at")
    inlines = (RepairLogInline,)
    list_per_page = 25


@admin.register(RepairLog)
class RepairLogAdmin(ModelAdmin):
    list_display = (
        "id",
        "claim",
        "outcome",
        "labor_cost",
        "parts_cost",
        "technician",
        "completed_at",
    )
    list_filter = ("outcome", "technician")
    search_fields = (
        "claim__claim_number",
        "claim__device__imei_1",
        "claim__device__serial_number",
        "action_taken",
        "parts_used",
    )
    autocomplete_fields = ("claim", "technician")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
