# Create your models here.
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from products_catalog.models import SmartphoneModel


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ProductLaunch(TimeStampedModel):
    class LaunchStatus(models.TextChoices):
        PLANNED = "planned", _("Planned")
        PRE_ORDER = "pre_order", _("Pre-Order / Teaser")
        LIVE = "live", _("Live / In Market")
        COMPLETED = "completed", _("Completed")
        POSTPONED = "postponed", _("Postponed")

    name = models.CharField(max_length=220, db_index=True)
    launch_code = models.CharField(max_length=40, unique=True, db_index=True)
    smartphone_model = models.ForeignKey(
        SmartphoneModel,
        on_delete=models.PROTECT,
        related_name="product_launches",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_product_launches",
    )

    region_code = models.CharField(
        max_length=24,
        default="GLOBAL",
        db_index=True,
        help_text=_("Target market or region code (e.g., GLOBAL, MENA, EU)."),
    )
    status = models.CharField(
        max_length=24,
        choices=LaunchStatus.choices,
        default=LaunchStatus.PLANNED,
        db_index=True,
    )
    target_units = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0)],
        help_text=_("Planned launch shipment/sales target in smartphone units."),
    )
    launch_budget = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="USD")

    pre_order_start_date = models.DateField(null=True, blank=True)
    launch_date = models.DateField(null=True, blank=True, db_index=True)
    end_date = models.DateField(null=True, blank=True, db_index=True)
    summary = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-launch_date", "name"]
        verbose_name = _("Product Launch")
        verbose_name_plural = _("Product Launches")
        indexes = [
            models.Index(fields=["status", "launch_date"]),
            models.Index(fields=["smartphone_model", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.launch_code})"


class MarketingCampaign(TimeStampedModel):
    class CampaignType(models.TextChoices):
        KEYNOTE_LAUNCH = "keynote_launch", _("Launch Event / Keynote")
        PARTNER_ENABLEMENT = "partner_enablement", _("Distributor & Carrier Enablement")
        RETAIL_PROMO = "retail_promo", _("Retail / Carrier Promotion")
        PAID_MEDIA = "paid_media", _("Paid Digital / Social Media")
        INFLUENCER_PR = "influencer_pr", _("Creator / Tech Press Seeding")

    class CampaignStatus(models.TextChoices):
        DRAFT = "draft", _("Draft")
        SCHEDULED = "scheduled", _("Scheduled")
        ACTIVE = "active", _("Active")
        PAUSED = "paused", _("Paused")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")

    name = models.CharField(max_length=220, db_index=True)
    campaign_code = models.CharField(max_length=40, unique=True, db_index=True)
    launch = models.ForeignKey(
        ProductLaunch,
        on_delete=models.CASCADE,
        related_name="campaigns",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_marketing_campaigns",
    )

    campaign_type = models.CharField(
        max_length=28,
        choices=CampaignType.choices,
        default=CampaignType.PAID_MEDIA,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=CampaignStatus.choices,
        default=CampaignStatus.DRAFT,
        db_index=True,
    )

    budget_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    spent_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="USD")

    start_date = models.DateField(null=True, blank=True, db_index=True)
    end_date = models.DateField(null=True, blank=True, db_index=True)
    target_leads = models.PositiveIntegerField(default=0)
    generated_leads = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-start_date", "name"]
        verbose_name = _("Marketing Campaign")
        verbose_name_plural = _("Marketing Campaigns")
        indexes = [
            models.Index(fields=["status", "campaign_type"]),
            models.Index(fields=["launch", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.campaign_code})"

    @property
    def remaining_budget(self) -> Decimal:
        return (self.budget_amount - self.spent_amount).quantize(Decimal("0.01"))


class LaunchAllocation(TimeStampedModel):
    class AllocationPurpose(models.TextChoices):
        DEMO_UNIT = "demo_unit", _("Retail / Carrier Demo Unit")
        SEEDING_PR = "seeding_pr", _("Press / Creator Seeding")
        PROMO_STOCK = "promo_stock", _("Launch Promo / Bundle Stock")
        PARTNER_QUOTA = "partner_quota", _("Partner Launch Allocation")

    launch = models.ForeignKey(
        ProductLaunch,
        on_delete=models.CASCADE,
        related_name="allocations",
    )
    campaign = models.ForeignKey(
        MarketingCampaign,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="allocations",
    )
    target_account_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text=_("Optional reference ID to distributor/retailer Account."),
    )
    purpose = models.CharField(
        max_length=24,
        choices=AllocationPurpose.choices,
        default=AllocationPurpose.DEMO_UNIT,
        db_index=True,
    )
    allocated_units = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    fulfilled_units = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Launch Allocation")
        verbose_name_plural = _("Launch Allocations")

    def __str__(self) -> str:
        return f"{self.launch.launch_code} [{self.purpose}] -> {self.allocated_units} units"


class CampaignMetricSnapshot(TimeStampedModel):
    campaign = models.ForeignKey(
        MarketingCampaign,
        on_delete=models.CASCADE,
        related_name="metric_snapshots",
    )
    snapshot_date = models.DateField(db_index=True)
    impressions = models.PositiveBigIntegerField(default=0)
    clicks = models.PositiveBigIntegerField(default=0)
    leads_captured = models.PositiveIntegerField(default=0)
    qualified_deals = models.PositiveIntegerField(default=0)
    attributed_revenue = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    spend_delta = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    class Meta:
        ordering = ["-snapshot_date"]
        verbose_name = _("Campaign Metric Snapshot")
        verbose_name_plural = _("Campaign Metric Snapshots")
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "snapshot_date"],
                name="unique_campaign_snapshot_per_date",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.campaign.campaign_code} @ {self.snapshot_date}"
