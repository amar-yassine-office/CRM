# Create your models here.
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Brand(TimeStampedModel):
    name = models.CharField(max_length=150, unique=True, db_index=True)
    slug = models.SlugField(max_length=160, unique=True)
    code = models.CharField(max_length=24, unique=True)
    country_of_origin = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class ProductCategory(TimeStampedModel):
    name = models.CharField(max_length=150, db_index=True)
    slug = models.SlugField(max_length=160, unique=True)
    code = models.CharField(max_length=24, unique=True)
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subcategories",
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("Product Category")
        verbose_name_plural = _("Product Categories")
        constraints = [
            models.UniqueConstraint(
                fields=["parent", "name"],
                name="unique_category_name_per_parent",
            ),
        ]

    def __str__(self) -> str:
        if self.parent:
            return f"{self.parent.name} / {self.name}"
        return self.name


class SmartphoneModel(TimeStampedModel):
    class LifecycleStage(models.TextChoices):
        DRAFT = "draft", _("Draft / Pre-Launch")
        ACTIVE = "active", _("Active / In Production")
        END_OF_SALE = "end_of_sale", _("End of Sale")
        DISCONTINUED = "discontinued", _("Discontinued")

    brand = models.ForeignKey(
        Brand,
        on_delete=models.PROTECT,
        related_name="smartphone_models",
    )
    category = models.ForeignKey(
        ProductCategory,
        on_delete=models.PROTECT,
        related_name="smartphone_models",
    )
    name = models.CharField(max_length=200, db_index=True)
    model_code = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(max_length=220, unique=True)

    # Hardware & Connectivity Specs
    chipset = models.CharField(max_length=120, blank=True)
    display_specs = models.CharField(max_length=180, blank=True)
    battery_mah = models.PositiveIntegerField(default=5000)
    network_support = models.CharField(
        max_length=64,
        default="5G",
        help_text=_("e.g., 5G, 4G LTE, Dual-SIM"),
    )
    os_version = models.CharField(max_length=80, blank=True)

    lifecycle_stage = models.CharField(
        max_length=24,
        choices=LifecycleStage.choices,
        default=LifecycleStage.DRAFT,
        db_index=True,
    )
    launch_date = models.DateField(null=True, blank=True)
    base_msrp = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="USD")
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-launch_date", "name"]
        indexes = [
            models.Index(fields=["brand", "lifecycle_stage"]),
            models.Index(fields=["category", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.brand.name} {self.name} ({self.model_code})"


class ProductSKU(TimeStampedModel):
    class StockStatus(models.TextChoices):
        IN_STOCK = "in_stock", _("In Stock")
        LOW_STOCK = "low_stock", _("Low Stock")
        OUT_OF_STOCK = "out_of_stock", _("Out of Stock")
        BACKORDER = "backorder", _("Backorder")

    smartphone_model = models.ForeignKey(
        SmartphoneModel,
        on_delete=models.CASCADE,
        related_name="skus",
    )
    sku_code = models.CharField(max_length=64, unique=True)
    color_name = models.CharField(max_length=80, db_index=True)
    ram_gb = models.PositiveSmallIntegerField(default=8)
    storage_gb = models.PositiveSmallIntegerField(default=128)
    region_code = models.CharField(
        max_length=16,
        default="GLOBAL",
        db_index=True,
        help_text=_("e.g., GLOBAL, MENA, EU, LATAM"),
    )
    ean_barcode = models.CharField(max_length=32, blank=True, db_index=True)

    unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    wholesale_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    available_quantity = models.PositiveIntegerField(default=0)
    reorder_threshold = models.PositiveIntegerField(default=50)
    stock_status = models.CharField(
        max_length=20,
        choices=StockStatus.choices,
        default=StockStatus.OUT_OF_STOCK,
        db_index=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["smartphone_model__name", "sku_code"]
        verbose_name = _("Product SKU")
        verbose_name_plural = _("Product SKUs")
        indexes = [
            models.Index(fields=["smartphone_model", "is_active"]),
            models.Index(fields=["stock_status", "is_active"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "smartphone_model",
                    "color_name",
                    "ram_gb",
                    "storage_gb",
                    "region_code",
                ],
                name="unique_variant_specs_per_model",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.sku_code} — {self.ram_gb}GB/{self.storage_gb}GB ({self.color_name})"
        )


class ProductPriceTier(TimeStampedModel):
    class BuyerSegment(models.TextChoices):
        DISTRIBUTOR = "distributor", _("Distributor")
        RETAIL_CHAIN = "retail_chain", _("Retail Chain")
        CARRIER = "carrier", _("Telecom Carrier")
        ENTERPRISE = "enterprise", _("Enterprise / B2B")

    sku = models.ForeignKey(
        ProductSKU,
        on_delete=models.CASCADE,
        related_name="price_tiers",
    )
    buyer_segment = models.CharField(
        max_length=24,
        choices=BuyerSegment.choices,
        db_index=True,
    )
    min_quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    max_quantity = models.PositiveIntegerField(null=True, blank=True)
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="USD")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sku__sku_code", "buyer_segment", "min_quantity"]
        constraints = [
            models.UniqueConstraint(
                fields=["sku", "buyer_segment", "min_quantity"],
                name="unique_price_tier_min_qty_per_sku_segment",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.sku.sku_code} [{self.buyer_segment}] >= {self.min_quantity}: {self.unit_price} {self.currency}"
