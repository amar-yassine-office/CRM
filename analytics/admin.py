from django.contrib import admin

# Register your models here.
from unfold.admin import ModelAdmin, TabularInline

from .models import (
    AnalyticsAlertRule,
    AnalyticsSnapshot,
    KPIDefinition,
    ReportExportJob,
)


class AnalyticsSnapshotInline(TabularInline):
    model = AnalyticsSnapshot
    extra = 0
    fields = (
        "granularity",
        "period_start",
        "period_end",
        "dimension_key",
        "value",
    )
    show_change_link = True


class AnalyticsAlertRuleInline(TabularInline):
    model = AnalyticsAlertRule
    extra = 0
    fields = (
        "name",
        "condition",
        "threshold_value",
        "severity",
        "notify_user",
        "is_active",
    )
    autocomplete_fields = ("notify_user",)
    show_change_link = True


@admin.register(KPIDefinition)
class KPIDefinitionAdmin(ModelAdmin):
    list_display = (
        "code",
        "name",
        "domain",
        "aggregation_type",
        "unit",
        "target_value",
        "is_active",
    )
    list_filter = ("domain", "aggregation_type", "is_active")
    search_fields = ("code", "name", "description")
    readonly_fields = ("created_at", "updated_at")
    inlines = (AnalyticsAlertRuleInline, AnalyticsSnapshotInline)
    list_per_page = 25


@admin.register(AnalyticsSnapshot)
class AnalyticsSnapshotAdmin(ModelAdmin):
    list_display = (
        "kpi",
        "granularity",
        "period_start",
        "period_end",
        "dimension_key",
        "value",
    )
    list_filter = ("granularity", "kpi__domain", "kpi", "period_start")
    search_fields = ("kpi__code", "kpi__name", "dimension_key")
    autocomplete_fields = ("kpi",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(AnalyticsAlertRule)
class AnalyticsAlertRuleAdmin(ModelAdmin):
    list_display = (
        "name",
        "kpi",
        "condition",
        "threshold_value",
        "severity",
        "notify_user",
        "last_triggered_at",
        "is_active",
    )
    list_filter = ("severity", "condition", "is_active", "kpi__domain")
    search_fields = ("name", "kpi__code", "kpi__name")
    autocomplete_fields = ("kpi", "notify_user")
    readonly_fields = ("last_triggered_at", "created_at", "updated_at")
    list_per_page = 25


@admin.register(ReportExportJob)
class ReportExportJobAdmin(ModelAdmin):
    list_display = (
        "job_code",
        "domain",
        "export_format",
        "status",
        "row_count",
        "requested_by",
        "date_from",
        "date_to",
        "completed_at",
    )
    list_filter = ("status", "domain", "export_format")
    search_fields = ("job_code", "file_path", "error_message")
    autocomplete_fields = ("requested_by",)
    readonly_fields = ("completed_at", "created_at", "updated_at")
    list_per_page = 25
