from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from .cache import (
    get_active_skus_cached,
    get_catalog_summary,
    get_model_detail_cached,
)
from .models import ProductPriceTier, ProductSKU
from .tasks import (
    audit_catalog_integrity_task,
    refresh_catalog_summary_task,
    sync_catalog_cache_task,
    sync_sku_stock_statuses_task,
)


def _compute_stock_status(available_quantity: int, reorder_threshold: int) -> str:
    if available_quantity <= 0:
        return ProductSKU.StockStatus.OUT_OF_STOCK
    if available_quantity <= reorder_threshold:
        return ProductSKU.StockStatus.LOW_STOCK
    return ProductSKU.StockStatus.IN_STOCK


@transaction.atomic
def update_sku_inventory_and_price(
    *,
    sku: ProductSKU,
    available_quantity: int | None = None,
    wholesale_price: Decimal | None = None,
) -> ProductSKU:
    if available_quantity is not None and available_quantity < 0:
        raise ValidationError("available_quantity cannot be negative.")
    if wholesale_price is not None and wholesale_price < Decimal("0.00"):
        raise ValidationError("wholesale_price cannot be negative.")

    fields_to_update: list[str] = ["updated_at"]

    if available_quantity is not None:
        sku.available_quantity = available_quantity
        sku.stock_status = _compute_stock_status(
            available_quantity=sku.available_quantity,
            reorder_threshold=sku.reorder_threshold,
        )
        fields_to_update.extend(["available_quantity", "stock_status"])

    if wholesale_price is not None:
        sku.wholesale_price = wholesale_price
        fields_to_update.append("wholesale_price")

    sku.save(update_fields=list(dict.fromkeys(fields_to_update)))

    transaction.on_commit(
        lambda: sync_catalog_cache_task.delay(
            model_id=sku.smartphone_model_id,
            region_code=sku.region_code,
        )
    )
    return sku


def resolve_tier_unit_price(
    *,
    sku: ProductSKU,
    buyer_segment: str,
    quantity: int,
) -> Decimal:
    if quantity < 1:
        raise ValidationError("quantity must be at least 1.")

    tier = (
        ProductPriceTier.objects.filter(
            sku=sku,
            buyer_segment=buyer_segment,
            is_active=True,
            min_quantity__lte=quantity,
        )
        .filter(
            Q_max_qty := (
                (
                    models_q := __import__("django.db.models", fromlist=["Q"]).Q(
                        max_quantity__isnull=True
                    )
                )
                | __import__("django.db.models", fromlist=["Q"]).Q(
                    max_quantity__gte=quantity
                )
            )
        )
        .order_by("-min_quantity")
        .first()
    )
    _ = Q_max_qty
    if tier:
        return tier.unit_price
    return sku.wholesale_price


def list_active_skus(
    *,
    model_id: int | None = None,
    region_code: str | None = None,
    stock_status: str | None = None,
) -> list[dict[str, Any]]:
    return get_active_skus_cached(
        model_id=model_id,
        region_code=region_code,
        stock_status=stock_status,
    )


def get_model_overview(model_id: int) -> dict[str, Any] | None:
    return get_model_detail_cached(model_id=model_id)


def get_summary_metrics() -> dict[str, Any]:
    return get_catalog_summary()


def dispatch_catalog_maintenance() -> dict[str, str]:
    stock_job = sync_sku_stock_statuses_task.delay()
    audit_job = audit_catalog_integrity_task.delay()
    refresh_job = refresh_catalog_summary_task.delay()
    return {
        "stock_sync_task_id": stock_job.id,
        "audit_task_id": audit_job.id,
        "refresh_task_id": refresh_job.id,
    }
