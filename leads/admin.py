from django.contrib import admin

# Register your models here.
from .models import Lead, LeadConversion, LeadNote, LeadSource


class LeadNoteInline(admin.TabularInline):
    model = LeadNote
    extra = 1
    fields = ("author", "content", "is_pinned", "created_at")
    readonly_fields = ("created_at",)
    autocomplete_fields = ("author",)


class LeadConversionInline(admin.StackedInline):
    model = LeadConversion
    extra = 0
    can_delete = False
    readonly_fields = (
        "converted_by",
        "converted_at",
        "converted_account_id",
        "converted_contact_id",
        "converted_deal_id",
    )


@admin.register(LeadSource)
class LeadSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "channel", "is_active", "created_at")
    list_filter = ("channel", "is_active")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "company_name",
        "segment",
        "status",
        "priority",
        "score",
        "interested_model",
        "estimated_quantity",
        "assigned_to",
        "next_follow_up_at",
        "created_at",
    )
    list_filter = (
        "status",
        "segment",
        "priority",
        "source",
        "is_archived",
        "created_at",
    )
    search_fields = (
        "full_name",
        "email",
        "phone",
        "company_name",
        "interested_model",
    )
    list_select_related = ("source", "assigned_to", "created_by")
    autocomplete_fields = ("source", "assigned_to", "created_by")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")
    inlines = [LeadNoteInline, LeadConversionInline]

    fieldsets = (
        (
            "Contact & Company Information",
            {
                "fields": (
                    ("full_name", "job_title"),
                    ("email", "phone"),
                    ("company_name", "country", "city"),
                )
            },
        ),
        (
            "Qualification & Pipeline Status",
            {
                "fields": (
                    ("segment", "status", "priority"),
                    ("score", "source"),
                    "disqualification_reason",
                    "is_archived",
                )
            },
        ),
        (
            "Smartphone Interest & Deal Estimate",
            {
                "fields": (
                    "interested_model",
                    ("estimated_quantity", "estimated_budget"),
                )
            },
        ),
        (
            "Ownership & Follow-up",
            {
                "fields": (
                    ("assigned_to", "created_by"),
                    ("last_contacted_at", "next_follow_up_at"),
                )
            },
        ),
        (
            "Timestamps",
            {
                "classes": ("collapse",),
                "fields": ("created_at", "updated_at"),
            },
        ),
    )

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(LeadNote)
class LeadNoteAdmin(admin.ModelAdmin):
    list_display = ("lead", "author", "is_pinned", "created_at")
    list_filter = ("is_pinned", "created_at")
    search_fields = ("lead__full_name", "lead__email", "content")
    list_select_related = ("lead", "author")
    autocomplete_fields = ("lead", "author")
    readonly_fields = ("created_at", "updated_at")


@admin.register(LeadConversion)
class LeadConversionAdmin(admin.ModelAdmin):
    list_display = (
        "lead",
        "converted_by",
        "converted_at",
        "converted_account_id",
        "converted_contact_id",
        "converted_deal_id",
    )
    list_filter = ("converted_at",)
    search_fields = ("lead__full_name", "lead__email", "lead__company_name")
    list_select_related = ("lead", "converted_by")
    readonly_fields = ("converted_at",)
