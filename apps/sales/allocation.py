from django.db.models import Q, Sum

from apps.audit.models import DomainEvent
from apps.sales.models import SalesOrder, SalesOrderLine
from apps.warehouse.models import StockReservation
from apps.warehouse.transactions import LockSetChanged

OPEN_STATUSES = (SalesOrder.Status.WAITING, SalesOrder.Status.READY)


def affected_sales_ids(product_ids):
    return set(
        SalesOrderLine.objects.filter(product_id__in=product_ids, order__status__in=OPEN_STATUSES)
        .values_list("order_id", flat=True)
    )


def sales_product_ids(order_ids):
    return set(SalesOrderLine.objects.filter(order_id__in=order_ids).values_list("product_id", flat=True))


def lock_sales_orders(order_ids, locked_products):
    orders = {
        order.pk: order
        for order in SalesOrder.objects.filter(pk__in=order_ids).order_by("pk").select_for_update()
    }
    if not sales_product_ids(orders) <= locked_products:
        raise LockSetChanged
    return orders


def record_status(order, actor, previous_status, event_type):
    DomainEvent.objects.create(
        event_type=event_type, sales_order=order, actor=actor,
        previous_status=previous_status, new_status=order.status,
    )


def allocate_available(product_ids, stocks, orders):
    active = StockReservation.objects.filter(status=StockReservation.Status.ACTIVE)
    for product_id in sorted(product_ids):
        already_reserved = active.filter(order_line__product_id=product_id).aggregate(total=Sum("quantity"))["total"] or 0
        remaining = stocks[product_id].physical_quantity - already_reserved
        if remaining <= 0:
            continue

        candidates = (
            SalesOrderLine.objects.filter(
                order_id__in=orders, order__status=SalesOrder.Status.WAITING, product_id=product_id,
            )
            .filter(Q(reservation__isnull=True) | Q(reservation__status=StockReservation.Status.ACTIVE))
            .select_related("reservation")
            .order_by("order__confirmed_at", "order_id")
        )
        for line in candidates:
            reservation = getattr(line, "reservation", None)
            reserved = reservation.quantity if reservation else 0
            granted = min(remaining, line.quantity - reserved)
            if granted <= 0:
                continue
            if reservation:
                reservation.quantity += granted
                reservation.save(update_fields=["quantity"])
            else:
                StockReservation.objects.create(order_line=line, quantity=granted)
            remaining -= granted
            if not remaining:
                break

    for order in orders.values():
        if order.status != SalesOrder.Status.WAITING:
            continue
        lines = order.lines.select_related("reservation")
        if lines and all(line_is_covered(line) for line in lines):
            previous = order.status
            order.status = SalesOrder.Status.READY
            order.save(update_fields=["status", "updated_at"])
            record_status(order, None, previous, "sales_ready")


def line_is_covered(line):
    reservation = getattr(line, "reservation", None)
    return (
        reservation is not None
        and reservation.status == StockReservation.Status.ACTIVE
        and reservation.quantity == line.quantity
    )
