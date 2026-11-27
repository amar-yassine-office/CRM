# Create your models here.
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from products_catalog.models import ProductSKU


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class WarrantyPolicy(TimeStampedModel):
    class CoverageType(models.TextChoices):
        STANDARD = "standard", _("Standard Manufacturer Warranty")
        EXTENDED = "extended", _("Extended Care Plan")
        CARRIER_CARE = "carrier_care", _("Carrier / Partner Care")
        REFURBISHED = "refurbished", _("Certified Refurbished Warranty")

    name = models.CharField(max_length=180, unique=True, db_index=True)
    code = models.CharField(max_length=40, unique=True)
    coverage_type = models.CharField(
        max_length=24,
        choices=CoverageType.choices,
        default=CoverageType.STANDARD,
        db_index=True,
    )
    duration_months = models.PositiveSmallIntegerField(
        default=12,
        validators=[MinValueValidator(1)],
    )
    covers_accidental_damage = models.BooleanField(default=False)
    covers_battery_degradation = models.BooleanField(default=True)
    max_claims_allowed = models.PositiveSmallIntegerField(
        default=3,
        help_text=_("Maximum warranty claims allowed per device."),
    )
    terms_summary = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("Warranty Policy")
        verbose_name_plural = _("Warranty Policies")

    def __str__(self) -> str:
        return f"{self.name} ({self.duration_months}m)"


class DeviceUnit(TimeStampedModel):
    class WarrantyStatus(models.TextChoices):
        PENDING_ACTIVATION = "pending_activation", _("Pending Activation")
        ACTIVE = "active", _("Under Warranty")
        EXPIRED = "expired", _("Warranty Expired")
        VOID = "void", _("Void")

    sku = models.ForeignKey(
        ProductSKU,
        on_delete=models.PROTECT,
        related_name="device_units",
    )
    warranty_policy = models.ForeignKey(
        WarrantyPolicy,
        on_delete=models.PROTECT,
        related_name="device_units",
    )

    serial_number = models.CharField(max_length=100, unique=True, db_index=True)
    imei_1 = models.CharField(max_length=20, unique=True, db_index=True)
    imei_2 = models.CharField(max_length=20, blank=True, db_index=True)

    # Optional cross-app reference IDs (e.g., Account / Order / Deal)
    owner_account_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        db_index=True,
    )
    source_order_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        db_index=True,
    )

    manufactured_date = models.DateField(null=True, blank=True)
    activated_at = models.DateField(null=True, blank=True, db_index=True)
    warranty_start_date = models.DateField(null=True, blank=True)
    warranty_end_date = models.DateField(null=True, blank=True, db_index=True)

    warranty_status = models.CharField(
        max_length=24,
        choices=WarrantyStatus.choices,
        default=WarrantyStatus.PENDING_ACTIVATION,
        db_index=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Device Unit")
        verbose_name_plural = _("Device Units")
        indexes = [
            models.Index(fields=["warranty_status", "warranty_end_date"]),
            models.Index(fields=["sku", "warranty_status"]),
        ]

    def __str__(self) -> str:
        return f"{self.sku.sku_code} | IMEI1: {self.imei_1} ({self.serial_number})"


class WarrantyClaim(TimeStampedModel):
    class ClaimStatus(models.TextChoices):
        OPEN = "open", _("Open")
        IN_REVIEW = "in_review", _("In Review")
        APPROVED = "approved", _("Approved for Repair / Replacement")
        REJECTED = "rejected", _("Rejected")
        RESOLVED = "resolved", _("Resolved")
        CLOSED = "closed", _("Closed")

    class IssueCategory(models.TextChoices):
        DISPLAY = "display", _("Display / Touch")
        BATTERY = "battery", _("Battery / Charging")
        MOTHERBOARD = "motherboard", _("Motherboard / Logic Board")
        CAMERA_AUDIO = "camera_audio", _("Camera / Speaker / Mic")
        SOFTWARE_MODEM = "software_modem", _("OS / Cellular / Network")
        PHYSICAL_WATER = "physical_water", _("Physical / Liquid Damage")

    claim_number = models.CharField(max_length=40, unique=True, db_index=True)
    device = models.ForeignKey(
        DeviceUnit,
        on_delete=models.CASCADE,
        related_name="claims",
    )
    issue_category = models.CharField(
        max_length=24,
        choices=IssueCategory.choices,
        default=IssueCategory.DISPLAY,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=ClaimStatus.choices,
        default=ClaimStatus.OPEN,
        db_index=True,
    )

    assigned_technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_warranty_claims",
    )

    issue_description = models.TextField()
    resolution_notes = models.TextField(blank=True)
    is_covered_by_warranty = models.BooleanField(default=True, db_index=True)
    estimated_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Warranty Claim")
        verbose_name_plural = _("Warranty Claims")
        indexes = [
            models.Index(fields=["status", "issue_category"]),
            models.Index(fields=["device", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.claim_number} — {self.device.imei_1} [{self.status}]"


class RepairLog(TimeStampedModel):
    class RepairOutcome(models.TextChoices):
        REPAIRED = "repaired", _("Repaired")
        PART_REPLACED = "part_replaced", _("Component Replaced")
        UNIT_REPLACED = "unit_replaced", _("Whole Device Replaced")
        NO_FAULT_FOUND = "no_fault_found", _("No Fault Found")
        FAILED = "failed", _("Failed / Escalated")

    claim = models.ForeignKey(
        WarrantyClaim,
        on_delete=models.CASCADE,
        related_name="repair_logs",
    )
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="device_repair_logs",
    )
    action_taken = models.CharField(max_length=255)
    parts_used = models.TextField(blank=True)
    labor_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    parts_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    outcome = models.CharField(
        max_length=24,
        choices=RepairOutcome.choices,
        default=RepairOutcome.REPAIRED,
        db_index=True,
    )
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Repair Log")
        verbose_name_plural = _("Repair Logs")

    def __str__(self) -> str:
        return f"Repair #{self.pk} ({self.claim.claim_number}) — {self.outcome}"

    @property
    def total_repair_cost(self) -> Decimal:
        return (self.labor_cost + self.parts_cost).quantize(Decimal("0.01"))
