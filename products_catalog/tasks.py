from celery import shared_task
from django.db.models import Count, F, Q
from django.utils import timezone

from .cache import invalidate_catalog_cache, set_catalog_summary
from .models import (
    Brand,
    ProductCategory,
    ProductSKU,
    SmartphoneModel,
)


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def sync_sku_stock_statuses_task(self) -> dict:
    """Synchronizes stock_status for active SKUs based on available_quantity & reorder_threshold."""
    out_of_stock_updated = (
        ProductSKU.objects.filter(
            is_active=True,
            available_quantity=0,
        )
        .exclude(stock_status=ProductSKU.StockStatus.OUT_OF_STOCK)
        .update(
            stock_status=ProductSKU.StockStatus.OUT_OF_STOCK,
            updated_at=timezone.now(),
        )
    )

    low_stock_updated = (
        ProductSKU.objects.filter(
            is_active=True,
            available_quantity__gt=0,
            available_quantity__lte=F("reorder_threshold"),
        )
        .exclude(stock_status=ProductSKU.StockStatus.LOW_STOCK)
        .update(
            stock_status=ProductSKU.StockStatus.LOW_STOCK,
            updated_at=timezone.now(),
        )
    )

    in_stock_updated = (
        ProductSKU.objects.filter(
            is_active=True,
            available_quantity__gt=F("reorder_threshold"),
        )
        .exclude(stock_status=ProductSKU.StockStatus.IN_STOCK)
        .update(
            stock_status=ProductSKU.StockStatus.IN_STOCK,
            updated_at=timezone.now(),
        )
    )

    total_changed = out_of_stock_updated + low_stock_updated + in_stock_updated
    if total_changed > 0:
        invalidate_catalog_cache()
        refresh_catalog_summary_task.delay()

    return {
        "out_of_stock_updated": out_of_stock_updated,
        "low_stock_updated": low_stock_updated,
        "in_stock_updated": in_stock_updated,
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=15, max_retries=3)
def audit_catalog_integrity_task(self) -> dict:
    """Audits SKUs and models for pricing anomalies, missing barcodes, or inactive parents."""
    skus_without_tiers = list(
        ProductSKU.objects.filter(is_active=True, price_tiers__isnull=True)
        .values_list("sku_code", flat=True)
        .distinct()
    )
    skus_below_cost = list(
        ProductSKU.objects.filter(
            is_active=True,
            wholesale_price__lt=F("unit_cost"),
        ).values_list("sku_code", flat=True)
    )
    active_models_under_inactive_brand_or_cat = list(
        SmartphoneModel.objects.filter(
            is_active=True,
        )
        .filter(Q(brand__is_active=False) | Q(category__is_active=False))
        .values_list("model_code", flat=True)
    )

    return {
        "active_skus_without_price_tiers": skus_without_tiers,
        "active_skus_wholesale_below_cost": skus_below_cost,
        "models_with_inactive_brand_or_category": active_models_under_inactive_brand_or_cat,
    }


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def refresh_catalog_summary_task(self) -> dict:
    """Recomputes and stores catalog summary metrics in cache."""
    brands_stats = Brand.objects.aggregate(
        total_brands=Count("id"),
        active_brands=Count("id", filter=Q(is_active=True)),
    )
    categories_stats = ProductCategory.objects.aggregate(
        total_categories=Count("id"),
        active_categories=Count("id", filter=Q(is_active=True)),
    )
    models_stats = SmartphoneModel.objects.aggregate(
        total_models=Count("id"),
        active_models=Count(
            "id",
            filter=Q(
                is_active=True, lifecycle_stage=SmartphoneModel.LifecycleStage.ACTIVE
            ),
        ),
    )
    skus_stats = ProductSKU.objects.aggregate(
        total_skus=Count("id"),
        active_skus=Count("id", filter=Q(is_active=True)),
        in_stock_skus=Count(
            "id",
            filter=Q(is_active=True, stock_status=ProductSKU.StockStatus.IN_STOCK),
        ),
        low_stock_skus=Count(
            "id",
            filter=Q(is_active=True, stock_status=ProductSKU.StockStatus.LOW_STOCK),
        ),
    )

    summary = {
        **brands_stats,
        **categories_stats,
        **models_stats,
        **skus_stats,
        "computed_at": timezone.now().isoformat(),
    }
    set_catalog_summary(summary)
    return summary


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=10, max_retries=3)
def sync_catalog_cache_task(
    self,
    model_id: int | None = None,
    region_code: str | None = None,
) -> None:
    """Invalidates affected catalog cache keys and refreshes summary."""
    invalidate_catalog_cache(model_id=model_id, region_code=region_code)
    refresh_catalog_summary_task.delay()
