from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.roles import Role, has_role
from apps.catalog.models import Customer, Product
from apps.sales.allocation import (
    OPEN_STATUSES, affected_sales_ids, allocate_available, line_is_covered,
    lock_sales_orders, record_status, sales_product_ids,
)
from apps.sales.models import SalesOrder, SalesOrderLine
from apps.warehouse.models import GoodsIssue, GoodsIssueLine, StockMovement, StockReservation
from apps.warehouse.transactions import LockSetChanged, lock_stocks, run_stock_transaction


def require_sales_owner(actor, order):
    if not has_role(actor) and not (has_role(actor, Role.SALES) and order.author_id == actor.pk):
        raise PermissionDenied


@transaction.atomic
def save_draft(actor, *, customer_id, quantities, order_id=None):
    if not has_role(actor, Role.SALES):
        raise PermissionDenied
    if any(type(quantity) is not int or not 0 < quantity <= 2147483647 for quantity in quantities.values()):
        raise ValidationError("Ilość każdej pozycji musi być dodatnią liczbą całkowitą.")

    order = None
    if order_id is not None:
        order = SalesOrder.objects.select_for_update().get(pk=order_id)
        require_sales_owner(actor, order)
        if order.status != SalesOrder.Status.DRAFT:
            raise ValidationError("Można edytować wyłącznie szkic.")

    if not Customer.objects.filter(pk=customer_id, is_active=True).exists():
        raise ValidationError("Wybierz aktywnego klienta.")
    products = Product.objects.filter(is_active=True).in_bulk(quantities)
    if products.keys() != quantities.keys():
        raise ValidationError("Wybierz aktywne produkty.")

    if order is None:
        order = SalesOrder.objects.create(customer_id=customer_id, author=actor)
        record_status(order, actor, "", "sales_draft_created")
    else:
        order.customer_id = customer_id
        order.save(update_fields=["customer", "updated_at"])

    existing = {line.product_id: line for line in order.lines.all()}
    order.lines.exclude(product_id__in=quantities).delete()
    for product_id, quantity in quantities.items():
        if line := existing.get(product_id):
            if line.quantity != quantity:
                line.quantity = quantity
                line.save(update_fields=["quantity"])
        else:
            SalesOrderLine.objects.create(
                order=order, product_id=product_id, quantity=quantity,
                unit_price=products[product_id].list_price,
            )
    return order


def _run_sales_operation(order_id, change, *, redistribute):
    def operation():
        original_products = sales_product_ids({order_id})
        locked_products = original_products.copy()
        if redistribute:
            locked_products.update(sales_product_ids(affected_sales_ids(original_products)))
        stocks = lock_stocks(locked_products)
        order_ids = {order_id}
        if redistribute:
            order_ids.update(affected_sales_ids(original_products))
        orders = lock_sales_orders(order_ids, locked_products)
        if sales_product_ids({order_id}) != original_products:
            raise LockSetChanged
        if order_id not in orders:
            raise SalesOrder.DoesNotExist
        return change(orders[order_id], original_products, stocks, orders)

    return run_stock_transaction(operation)


def confirm_order(actor, order_id):
    def change(order, products, stocks, orders):
        require_sales_owner(actor, order)
        if order.status != SalesOrder.Status.DRAFT:
            raise ValidationError("Potwierdzić można wyłącznie szkic.")
        if not products:
            raise ValidationError("Dodaj co najmniej jedną pozycję.")
        previous = order.status
        order.status = SalesOrder.Status.WAITING
        order.confirmed_at = timezone.now()
        order.save(update_fields=["status", "confirmed_at", "updated_at"])
        record_status(order, actor, previous, "sales_confirmed")
        allocate_available(products, stocks, orders)
        return order

    return _run_sales_operation(order_id, change, redistribute=True)


def cancel_order(actor, order_id):
    def change(order, products, stocks, orders):
        require_sales_owner(actor, order)
        previous = order.status
        if previous not in (SalesOrder.Status.DRAFT, *OPEN_STATUSES):
            raise ValidationError("Tego zamówienia nie można już anulować.")
        order.status = SalesOrder.Status.CANCELLED
        order.cancelled_at = timezone.now()
        order.save(update_fields=["status", "cancelled_at", "updated_at"])
        StockReservation.objects.filter(
            order_line__order=order, status=StockReservation.Status.ACTIVE,
        ).update(status=StockReservation.Status.RELEASED)
        record_status(order, actor, previous, "sales_cancelled")
        if previous in OPEN_STATUSES:
            allocate_available(products, stocks, orders)
        return order

    return _run_sales_operation(order_id, change, redistribute=True)


def issue_order(actor, order_id):
    if not has_role(actor, Role.WAREHOUSE):
        raise PermissionDenied

    def change(order, products, stocks, orders):
        lines = list(order.lines.select_related("reservation").order_by("product_id"))
        if order.status != SalesOrder.Status.READY or not lines or not all(map(line_is_covered, lines)):
            raise ValidationError("Wydanie wymaga pełnej rezerwacji wszystkich pozycji.")
        issue = GoodsIssue.objects.create(sales_order=order, created_by=actor)
        for line in lines:
            stock = stocks[line.product_id]
            stock.physical_quantity -= line.quantity
            stock.save(update_fields=["physical_quantity"])
            issue_line = GoodsIssueLine.objects.create(issue=issue, order_line=line, quantity=line.quantity)
            StockMovement.objects.create(
                product_id=line.product_id, kind=StockMovement.Kind.ISSUE, quantity=line.quantity,
                issue_line=issue_line, actor=actor,
            )
            line.reservation.status = StockReservation.Status.CONSUMED
            line.reservation.save(update_fields=["status"])

        previous = order.status
        order.status = SalesOrder.Status.ISSUED
        order.issued_at = timezone.now()
        order.save(update_fields=["status", "issued_at", "updated_at"])
        record_status(order, actor, previous, "sales_issued")
        return issue

    return _run_sales_operation(order_id, change, redistribute=False)
