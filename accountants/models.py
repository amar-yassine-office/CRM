# Create your models here.
from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AccountingFirm(TimeStampedModel):
    class FirmStatus(models.TextChoices):
        ACTIVE = "active", _("Active")
        ON_HOLD = "on_hold", _("On Hold")
        INACTIVE = "inactive", _("Inactive")

    name = models.CharField(max_length=255, db_index=True)
    legal_name = models.CharField(max_length=255, blank=True)
    firm_code = models.CharField(max_length=32, unique=True)
    registration_number = models.CharField(max_length=64, blank=True, db_index=True)
    tax_id = models.CharField(max_length=64, blank=True, db_index=True)

    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    website = models.URLField(blank=True)

    country = models.CharField(max_length=100, blank=True, db_index=True)
    city = models.CharField(max_length=120, blank=True)
    address = models.TextField(blank=True)

    status = models.CharField(
        max_length=24,
        choices=FirmStatus.choices,
        default=FirmStatus.ACTIVE,
        db_index=True,
    )
    parent_firm = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="branches",
    )
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("Accounting Firm")
        verbose_name_plural = _("Accounting Firms")

    def __str__(self) -> str:
        return f"{self.name} ({self.firm_code})"


class Accountant(TimeStampedModel):
    class Specialization(models.TextChoices):
        GENERAL_LEDGER = "general_ledger", _("General Ledger & Bookkeeping")
        TAX = "tax", _("Tax & Compliance")
        AUDIT = "audit", _("Audit & Assurance")
        COST_INVENTORY = "cost_inventory", _("Cost, BOM & Inventory Accounting")
        TREASURY_AR_AP = "treasury_ar_ap", _("AR / AP & Treasury")
        FINANCIAL_REPORTING = "financial_reporting", _("Financial Reporting & FP&A")

    class EmploymentType(models.TextChoices):
        INTERNAL = "internal", _("Internal Staff")
        EXTERNAL_FIRM = "external_firm", _("External Firm Consultant")
        FREELANCE = "freelance", _("Independent / Freelance")

    phone_validator = RegexValidator(
        regex=r"^\+?[0-9\s\-()]{7,25}$",
        message=_("Enter a valid phone number."),
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accountant_profile",
    )
    firm = models.ForeignKey(
        AccountingFirm,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accountants",
    )
    supervisor = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subordinates",
    )

    employee_code = models.CharField(max_length=32, unique=True)
    first_name = models.CharField(max_length=120, db_index=True)
    last_name = models.CharField(max_length=120, db_index=True)
    job_title = models.CharField(max_length=150, blank=True)
    license_number = models.CharField(max_length=64, blank=True, db_index=True)

    employment_type = models.CharField(
        max_length=24,
        choices=EmploymentType.choices,
        default=EmploymentType.INTERNAL,
        db_index=True,
    )
    specialization = models.CharField(
        max_length=32,
        choices=Specialization.choices,
        default=Specialization.GENERAL_LEDGER,
        db_index=True,
    )

    email = models.EmailField(unique=True, db_index=True)
    phone = models.CharField(max_length=25, validators=[phone_validator], blank=True)
    hourly_rate = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    currency = models.CharField(max_length=3, default="USD")

    is_primary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-is_primary", "last_name", "first_name"]
        indexes = [
            models.Index(fields=["employment_type", "is_active"]),
            models.Index(fields=["specialization", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.employee_code})"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


class AccountantAssignment(TimeStampedModel):
    class AssignmentRole(models.TextChoices):
        LEAD = "lead", _("Lead Accountant")
        REVIEWER = "reviewer", _("Reviewer / Approver")
        AUDITOR = "auditor", _("Auditor")
        SUPPORT = "support", _("Support")

    accountant = models.ForeignKey(
        Accountant,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    role = models.CharField(
        max_length=24,
        choices=AssignmentRole.choices,
        default=AssignmentRole.LEAD,
    )

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    target = GenericForeignKey("content_type", "object_id")

    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-is_active", "-created_at"]
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["accountant", "content_type", "object_id", "role"],
                condition=models.Q(is_active=True),
                name="unique_active_accountant_role_per_target",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.accountant.full_name} [{self.get_role_display()}] -> {self.content_type.model}#{self.object_id}"
