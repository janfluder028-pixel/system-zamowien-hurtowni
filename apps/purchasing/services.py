import hashlib
import json
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.roles import Role, has_role
from apps.audit.models import DomainEvent
from apps.catalog.models import Supplier
from apps.order_lines import MAX_QUANTITY, active_products, replace_lines, validate_quantities
from apps.purchasing.models import PurchaseOrder, PurchaseOrderLine
from apps.purchasing.queries import OPEN_PURCHASES, with_received_quantity
from apps.sales.allocation import affected_sales_ids, allocate_available, lock_sales_orders, sales_product_ids
from apps.warehouse.models import GoodsReceipt, GoodsReceiptLine, ReceiptOperation, StockMovement
from apps.warehouse.transactions import LockSetChanged, lock_stocks, run_stock_transaction


def record_purchase_event(order, actor, previous_status, event_type, **context):
    DomainEvent.objects.create(
        event_type=event_type, purchase_order=order, actor=actor, previous_status=previous_status,
        new_status=order.status, context=context,
    )


def require_draft(order):
    if order.status != PurchaseOrder.Status.DRAFT:
        raise ValidationError("Operacja jest dostępna wyłącznie dla szkicu zakupu.")


@transaction.atomic
def save_purchase_draft(actor, *, supplier_id, quantities, order_id=None):
    if not has_role(actor, Role.PURCHASING):
        raise PermissionDenied
    validate_quantities(quantities)
    order = PurchaseOrder.objects.select_for_update().get(pk=order_id) if order_id is not None else None
    if order is not None:
        require_draft(order)
    if not Supplier.objects.filter(pk=supplier_id, is_active=True).exists():
        raise ValidationError("Wybierz aktywnego dostawcę.")
    products = active_products(quantities)
    if order is None:
        order = PurchaseOrder.objects.create(supplier_id=supplier_id, author=actor)
        record_purchase_event(order, actor, "", "purchase_draft_created")
    else:
        order.supplier_id = supplier_id
        order.save(update_fields=["supplier", "updated_at"])
    replace_lines(order, quantities, products)
    return order


@transaction.atomic
def place_purchase(actor, order_id):
    if not has_role(actor, Role.PURCHASING):
        raise PermissionDenied
    order = PurchaseOrder.objects.select_for_update().get(pk=order_id)
    require_draft(order)
    if not order.lines.exists():
        raise ValidationError("Dodaj co najmniej jedną pozycję zakupu.")
    previous = order.status
    order.status = PurchaseOrder.Status.ORDERED
    order.ordered_at = timezone.now()
    order.save(update_fields=["status", "ordered_at", "updated_at"])
    record_purchase_event(order, actor, previous, "purchase_ordered")
    return order


@transaction.atomic
def cancel_purchase(actor, order_id):
    if not has_role(actor, Role.PURCHASING):
        raise PermissionDenied
    order = PurchaseOrder.objects.select_for_update().get(pk=order_id)
    require_draft(order)
    previous = order.status
    order.status = PurchaseOrder.Status.CANCELLED
    order.cancelled_at = timezone.now()
    order.save(update_fields=["status", "cancelled_at", "updated_at"])
    record_purchase_event(order, actor, previous, "purchase_cancelled")
    return order


def receive_purchase(actor, order_id, *, quantities, operation_key):
    if not has_role(actor, Role.WAREHOUSE):
        raise PermissionDenied
    validate_quantities(quantities)
    if not quantities:
        raise ValidationError("Podaj dodatnią ilość co najmniej jednej pozycji.")
    try:
        key = UUID(str(operation_key))
    except ValueError as error:
        raise ValidationError("Nieprawidłowy klucz przyjęcia.") from error
    payload = json.dumps(sorted(quantities.items()), separators=(",", ":"))
    digest = hashlib.sha256(payload.encode()).hexdigest()

    def operation():
        product_ids = set(
            PurchaseOrderLine.objects.filter(order_id=order_id, pk__in=quantities).values_list("product_id", flat=True)
        )
        locked_products = product_ids | sales_product_ids(affected_sales_ids(product_ids))
        stocks = lock_stocks(locked_products)
        sales = lock_sales_orders(affected_sales_ids(product_ids), locked_products)
        order = PurchaseOrder.objects.select_for_update().get(pk=order_id)

        previous_operation = ReceiptOperation.objects.filter(
            purchase_order=order, operation_key=key,
        ).select_related("receipt").first()
        if previous_operation is not None:
            if previous_operation.payload_digest != digest:
                raise ValidationError("Klucz przyjęcia został już użyty z innymi ilościami.")
            return previous_operation.receipt

        if order.status not in OPEN_PURCHASES:
            raise ValidationError("Przyjęcie jest dostępne wyłącznie dla otwartego zakupu.")
        lines = {line.pk: line for line in with_received_quantity(order.lines.all())}
        if not quantities.keys() <= lines.keys():
            raise ValidationError("Wybrane pozycje nie należą do tego zakupu.")
        if {lines[pk].product_id for pk in quantities} != product_ids:
            raise LockSetChanged
        return _store_receipt(actor, order, lines, quantities, key, digest, stocks, sales)

    return run_stock_transaction(operation)


def _store_receipt(actor, order, lines, quantities, key, digest, stocks, sales):
    for line_id, quantity in quantities.items():
        line = lines[line_id]
        if quantity > line.quantity - line.received_quantity:
            raise ValidationError("Ilość przyjęcia przekracza pozostałość pozycji.")
        if stocks[line.product_id].physical_quantity + quantity > MAX_QUANTITY:
            raise ValidationError("Stan magazynowy przekroczyłby maksymalną ilość.")

    receipt = GoodsReceipt.objects.create(purchase_order=order, created_by=actor)
    product_ids = set()
    for line_id, quantity in quantities.items():
        line = lines[line_id]
        product_ids.add(line.product_id)
        stock = stocks[line.product_id]
        stock.physical_quantity += quantity
        stock.save(update_fields=["physical_quantity"])
        receipt_line = GoodsReceiptLine.objects.create(receipt=receipt, order_line=line, quantity=quantity)
        StockMovement.objects.create(
            product_id=line.product_id, kind=StockMovement.Kind.RECEIPT, quantity=quantity,
            actor=actor, receipt_line=receipt_line,
        )

    previous = order.status
    complete = all(line.received_quantity + quantities.get(line.pk, 0) == line.quantity for line in lines.values())
    order.status = PurchaseOrder.Status.RECEIVED if complete else PurchaseOrder.Status.PARTIAL
    order.received_at = timezone.now() if complete else None
    order.save(update_fields=["status", "received_at", "updated_at"])
    allocate_available(product_ids, stocks, sales)
    ReceiptOperation.objects.create(purchase_order=order, operation_key=key, payload_digest=digest, receipt=receipt)
    record_purchase_event(order, actor, previous, "purchase_received", receipt_id=receipt.pk)
    return receipt
