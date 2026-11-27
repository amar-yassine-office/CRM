from django.contrib import admin

# Register your models here.
from unfold.admin import ModelAdmin, TabularInline

from .models import Accountant, AccountantAssignment, AccountingFirm


class AccountantInline(TabularInline):
    model = Accountant
    extra = 0
    fields = (
        "employee_code",
        "first_name",
        "last_name",
        "job_title",
        "specialization",
        "email",
        "is_primary",
        "is_active",
    )
    show_change_link = True


class AccountantAssignmentInline(TabularInline):
    model = AccountantAssignment
    extra = 0
    fields = (
        "role",
        "content_type",
        "object_id",
        "start_date",
        "end_date",
        "is_active",
    )
    show_change_link = True


@admin.register(AccountingFirm)
class AccountingFirmAdmin(ModelAdmin):
    list_display = (
        "name",
        "firm_code",
        "status",
        "country",
        "city",
        "email",
        "phone",
        "is_active",
    )
    list_filter = (
        "status",
        "country",
        "is_active",
    )
    search_fields = (
        "name",
        "legal_name",
        "firm_code",
        "registration_number",
        "tax_id",
        "email",
    )
    autocomplete_fields = ("parent_firm",)
    readonly_fields = ("created_at", "updated_at")
    inlines = (AccountantInline,)
    list_per_page = 25

    fieldsets = (
        (
            "Firm Identity & Status",
            {
                "fields": (
                    ("name", "firm_code"),
                    ("legal_name", "status", "is_active"),
                    ("registration_number", "tax_id"),
                    "parent_firm",
                )
            },
        ),
        (
            "Contact & Location",
            {
                "fields": (
                    ("email", "phone"),
                    "website",
                    ("country", "city"),
                    "address",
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


@admin.register(Accountant)
class AccountantAdmin(ModelAdmin):
    list_display = (
        "full_name",
        "employee_code",
        "employment_type",
        "specialization",
        "firm",
        "email",
        "phone",
        "is_primary",
        "is_active",
    )
    list_filter = (
        "employment_type",
        "specialization",
        "is_primary",
        "is_active",
        "firm",
    )
    search_fields = (
        "employee_code",
        "first_name",
        "last_name",
        "email",
        "phone",
        "license_number",
        "job_title",
        "firm__name",
    )
    autocomplete_fields = ("user", "firm", "supervisor")
    readonly_fields = ("created_at", "updated_at")
    inlines = (AccountantAssignmentInline,)
    list_per_page = 25

    fieldsets = (
        (
            "Profile & System Access",
            {
                "fields": (
                    ("first_name", "last_name"),
                    ("employee_code", "job_title"),
                    ("license_number", "is_primary", "is_active"),
                    ("user", "firm", "supervisor"),
                )
            },
        ),
        (
            "Role & Billing Rate",
            {
                "fields": (
                    ("employment_type", "specialization"),
                    ("hourly_rate", "currency"),
                )
            },
        ),
        (
            "Contact Details",
            {"fields": (("email", "phone"),)},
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


@admin.register(AccountantAssignment)
class AccountantAssignmentAdmin(ModelAdmin):
    list_display = (
        "accountant",
        "role",
        "content_type",
        "object_id",
        "start_date",
        "end_date",
        "is_active",
    )
    list_filter = (
        "role",
        "content_type",
        "is_active",
    )
    search_fields = (
        "accountant__first_name",
        "accountant__last_name",
        "accountant__employee_code",
        "notes",
    )
    autocomplete_fields = ("accountant",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
