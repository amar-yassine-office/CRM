from django.contrib import admin

# Register your models here.
from unfold.admin import ModelAdmin, TabularInline

from .models import (
    Brand,
    ProductCategory,
    ProductPriceTier,
    ProductSKU,
    SmartphoneModel,
)


class ProductSKUInline(TabularInline):
    model = ProductSKU
    extra = 0
    fields = (
        "sku_code",
        "color_name",
        "ram_gb",
        "storage_gb",
        "region_code",
        "wholesale_price",
        "available_quantity",
        "stock_status",
        "is_active",
    )
    show_change_link = True


class ProductPriceTierInline(TabularInline):
    model = ProductPriceTier
    extra = 0
    fields = (
        "buyer_segment",
        "min_quantity",
        "max_quantity",
        "unit_price",
        "currency",
        "is_active",
    )
    show_change_link = True


@admin.register(Brand)
class BrandAdmin(ModelAdmin):
    list_display = ("name", "code", "country_of_origin", "website", "is_active")
    list_filter = ("is_active", "country_of_origin")
    search_fields = ("name", "code", "country_of_origin")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(ProductCategory)
class ProductCategoryAdmin(ModelAdmin):
    list_display = ("name", "code", "parent", "is_active")
    list_filter = ("is_active", "parent")
    search_fields = ("name", "code", "parent__name")
    autocomplete_fields = ("parent",)
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(SmartphoneModel)
class SmartphoneModelAdmin(ModelAdmin):
    list_display = (
        "name",
        "model_code",
        "brand",
        "category",
        "lifecycle_stage",
        "network_support",
        "base_msrp",
        "currency",
        "launch_date",
        "is_active",
    )
    list_filter = (
        "lifecycle_stage",
        "brand",
        "category",
        "network_support",
        "is_active",
    )
    search_fields = (
        "name",
        "model_code",
        "chipset",
        "brand__name",
        "category__name",
    )
    autocomplete_fields = ("brand", "category")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    inlines = (ProductSKUInline,)
    list_per_page = 25

    fieldsets = (
        (
            "Model Identity & Classification",
            {
                "fields": (
                    ("name", "model_code", "slug"),
                    ("brand", "category"),
                    ("lifecycle_stage", "launch_date", "is_active"),
                )
            },
        ),
        (
            "Hardware Specifications",
            {
                "fields": (
                    ("chipset", "network_support"),
                    ("display_specs", "battery_mah", "os_version"),
                )
            },
        ),
        (
            "Pricing & Notes",
            {
                "fields": (
                    ("base_msrp", "currency"),
                    "description",
                    ("created_at", "updated_at"),
                )
            },
        ),
    )


@admin.register(ProductSKU)
class ProductSKUAdmin(ModelAdmin):
    list_display = (
        "sku_code",
        "smartphone_model",
        "color_name",
        "ram_gb",
        "storage_gb",
        "region_code",
        "wholesale_price",
        "available_quantity",
        "stock_status",
        "is_active",
    )
    list_filter = (
        "stock_status",
        "region_code",
        "is_active",
        "smartphone_model__brand",
        "smartphone_model__lifecycle_stage",
    )
    search_fields = (
        "sku_code",
        "ean_barcode",
        "color_name",
        "region_code",
        "smartphone_model__name",
        "smartphone_model__model_code",
    )
    autocomplete_fields = ("smartphone_model",)
    readonly_fields = ("created_at", "updated_at")
    inlines = (ProductPriceTierInline,)
    list_per_page = 25


@admin.register(ProductPriceTier)
class ProductPriceTierAdmin(ModelAdmin):
    list_display = (
        "sku",
        "buyer_segment",
        "min_quantity",
        "max_quantity",
        "unit_price",
        "currency",
        "is_active",
    )
    list_filter = ("buyer_segment", "currency", "is_active")
    search_fields = ("sku__sku_code", "sku__smartphone_model__name")
    autocomplete_fields = ("sku",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
