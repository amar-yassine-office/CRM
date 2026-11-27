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


class PipelineStage(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True, db_index=True)
    code = models.CharField(max_length=32, unique=True)
    order = models.PositiveSmallIntegerField(default=1, db_index=True)
    win_probability = models.PositiveSmallIntegerField(
        default=10,
        help_text=_("Default probability percentage (0 - 100)."),
    )
    stale_after_days = models.PositiveSmallIntegerField(
        default=14,
        help_text=_("Days without stage progress before a deal is flagged as stale."),
    )
    is_won = models.BooleanField(default=False, db_index=True)
    is_lost = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("Pipeline Stage")
        verbose_name_plural = _("Pipeline Stages")

    def __str__(self) -> str:
        return f"{self.order}. {self.name} ({self.win_probability}%)"


class Deal(TimeStampedModel):
    class DealType(models.TextChoices):
        NEW_BUSINESS = "new_business", _("New Business")
        EXPANSION = "expansion", _("Volume Expansion")
        RENEWAL = "renewal", _("Contract Renewal")
        PILOT_ORDER = "pilot_order", _("Pilot / Sample Batch")

    class DealStatus(models.TextChoices):
        OPEN = "open", _("Open")
        WON = "won", _("Won")
        LOST = "lost", _("Lost")
        ON_HOLD = "on_hold", _("On Hold")

    title = models.CharField(max_length=255, db_index=True)
    deal_code = models.CharField(max_length=40, unique=True)

    stage = models.ForeignKey(
        PipelineStage,
        on_delete=models.PROTECT,
        related_name="deals",
    )
    deal_type = models.CharField(
        max_length=24,
        choices=DealType.choices,
        default=DealType.NEW_BUSINESS,
        db_index=True,
    )
    status = models.CharField(
        max_length=16,
        choices=DealStatus.choices,
        default=DealStatus.OPEN,
        db_index=True,
    )

    # Optional cross-app links (enable or keep nullable until target apps are wired)
    account_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text=_("Optional reference ID to Account record."),
    )
    primary_contact_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        help_text=_("Optional reference ID to primary Contact record."),
    )
    assigned_accountant_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        help_text=_("Optional reference ID to assigned Accountant record."),
    )

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_deals",
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="USD")
    probability = models.PositiveSmallIntegerField(default=10)
    expected_units = models.PositiveIntegerField(
        default=0,
        help_text=_("Total smartphone units in this deal."),
    )
    expected_close_date = models.DateField(null=True, blank=True, db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    stage_entered_at = models.DateTimeField(auto_now_add=True, db_index=True)
    is_stale = models.BooleanField(default=False, db_index=True)
    loss_reason = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-updated_at", "title"]
        indexes = [
            models.Index(fields=["status", "stage"]),
            models.Index(fields=["owner", "status"]),
            models.Index(fields=["status", "is_stale"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.deal_code})"

    @property
    def weighted_amount(self) -> Decimal:
        return (self.amount * Decimal(self.probability)) / Decimal(100)


class DealLineItem(TimeStampedModel):
    deal = models.ForeignKey(
        Deal,
        on_delete=models.CASCADE,
        related_name="line_items",
    )
    sku = models.ForeignKey(
        ProductSKU,
        on_delete=models.PROTECT,
        related_name="deal_line_items",
    )
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    class Meta:
        ordering = ["id"]
        verbose_name = _("Deal Line Item")
        verbose_name_plural = _("Deal Line Items")
        constraints = [
            models.UniqueConstraint(
                fields=["deal", "sku"],
                name="unique_sku_per_deal",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.deal.deal_code} — {self.sku.sku_code} x{self.quantity}"

    @property
    def line_total(self) -> Decimal:
        gross = self.unit_price * Decimal(self.quantity)
        discount_multiplier = Decimal("1.00") - (self.discount_percent / Decimal(100))
        discount_multiplier = max(discount_multiplier, Decimal("0.00"))
        return (gross * discount_multiplier).quantize(Decimal("0.01"))


class DealStageHistory(TimeStampedModel):
    deal = models.ForeignKey(
        Deal,
        on_delete=models.CASCADE,
        related_name="stage_history",
    )
    from_stage = models.ForeignKey(
        PipelineStage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exited_deal_histories",
    )
    to_stage = models.ForeignKey(
        PipelineStage,
        on_delete=models.PROTECT,
        related_name="entered_deal_histories",
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deal_stage_changes",
    )
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Deal Stage History")
        verbose_name_plural = _("Deal Stage Histories")

    def __str__(self) -> str:
        from_label = self.from_stage.name if self.from_stage else "Start"
        return f"{self.deal.deal_code}: {from_label} -> {self.to_stage.name}"
