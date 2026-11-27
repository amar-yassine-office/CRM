from __future__ import annotations

from typing import Any

from django.core.cache import cache
from django.db.models import Count, Q
from django.utils import timezone

from .models import (
    Brand,
    ProductCategory,
    ProductSKU,
    SmartphoneModel,
)

DEFAULT_TIMEOUT = 60 * 15  # 15 minutes
SUMMARY_TIMEOUT = 60 * 30  # 30 minutes


def _catalog_summary_key() -> str:
    return "catalog:summary:v1"


def _active_skus_key(
    model_id: int | None = None,
    region_code: str | None = None,
    stock_status: str | None = None,
) -> str:
    return (
        f"catalog:skus:v1:"
        f"model={model_id or 'all'}:"
        f"region={(region_code or 'all').upper()}:"
        f"stock={stock_status or 'all'}"
    )


def _model_detail_key(model_id: int) -> str:
    return f"catalog:model:v1:id={model_id}"


def set_catalog_summary(
    data: dict[str, Any], timeout: int = SUMMARY_TIMEOUT
) -> dict[str, Any]:
    cache.set(_catalog_summary_key(), data, timeout=timeout)
    return data


def get_catalog_summary(timeout: int = SUMMARY_TIMEOUT) -> dict[str, Any]:
    cached = cache.get(_catalog_summary_key())
    if cached is not None:
        return cached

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
    return set_catalog_summary(summary, timeout=timeout)


def get_active_skus_cached(
    model_id: int | None = None,
    region_code: str | None = None,
    stock_status: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    key = _active_skus_key(
        model_id=model_id,
        region_code=region_code,
        stock_status=stock_status,
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    qs = (
        ProductSKU.objects.filter(is_active=True, smartphone_model__is_active=True)
        .select_related("smartphone_model", "smartphone_model__brand")
        .order_by("smartphone_model__name", "sku_code")
    )
    if model_id is not None:
        qs = qs.filter(smartphone_model_id=model_id)
    if region_code:
        qs = qs.filter(region_code__iexact=region_code)
    if stock_status:
        qs = qs.filter(stock_status=stock_status)

    payload = [
        {
            "id": sku.id,
            "sku_code": sku.sku_code,
            "model_id": sku.smartphone_model_id,
            "model_name": sku.smartphone_model.name,
            "brand_name": sku.smartphone_model.brand.name,
            "color_name": sku.color_name,
            "ram_gb": sku.ram_gb,
            "storage_gb": sku.storage_gb,
            "region_code": sku.region_code,
            "wholesale_price": str(sku.wholesale_price),
            "available_quantity": sku.available_quantity,
            "stock_status": sku.stock_status,
        }
        for sku in qs
    ]
    cache.set(key, payload, timeout=timeout)
    return payload


def get_model_detail_cached(
    model_id: int, timeout: int = DEFAULT_TIMEOUT
) -> dict[str, Any] | None:
    key = _model_detail_key(model_id)
    cached = cache.get(key)
    if cached is not None:
        return cached

    model_obj = (
        SmartphoneModel.objects.filter(pk=model_id)
        .select_related("brand", "category")
        .prefetch_related("skus", "skus__price_tiers")
        .first()
    )
    if not model_obj:
        return None

    payload = {
        "id": model_obj.id,
        "name": model_obj.name,
        "model_code": model_obj.model_code,
        "brand": model_obj.brand.name,
        "category": model_obj.category.name,
        "lifecycle_stage": model_obj.lifecycle_stage,
        "base_msrp": str(model_obj.base_msrp),
        "currency": model_obj.currency,
        "skus_count": model_obj.skus.count(),
    }
    cache.set(key, payload, timeout=timeout)
    return payload


def invalidate_catalog_cache(
    model_id: int | None = None,
    region_code: str | None = None,
) -> None:
    keys_to_delete: list[str] = [_catalog_summary_key()]

    if model_id is not None:
        keys_to_delete.append(_model_detail_key(model_id))

    model_ids: list[int | None] = [None, model_id] if model_id is not None else [None]
    regions: list[str | None] = [None, region_code] if region_code else [None]
    stock_statuses: list[str | None] = [None] + [
        choice for choice, _ in ProductSKU.StockStatus.choices
    ]

    for mid in model_ids:
        for reg in regions:
            for st in stock_statuses:
                keys_to_delete.append(
                    _active_skus_key(
                        model_id=mid,
                        region_code=reg,
                        stock_status=st,
                    )
                )

    cache.delete_many(list(dict.fromkeys(keys_to_delete)))
