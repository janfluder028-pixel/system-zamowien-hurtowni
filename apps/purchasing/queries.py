from django.db.models import BigIntegerField, Case, F, OuterRef, Q, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce, Greatest

from apps.catalog.models import Product
from apps.purchasing.models import PurchaseOrder, PurchaseOrderLine
from apps.sales.models import SalesOrder, SalesOrderLine
from apps.warehouse.models import GoodsReceiptLine, StockReservation

OPEN_PURCHASES = (PurchaseOrder.Status.ORDERED, PurchaseOrder.Status.PARTIAL)


def total_for_product(lines, product_field, expression):
    totals = (
        lines.filter(**{product_field: OuterRef("pk")}).order_by().values(product_field)
        .annotate(total=Sum(expression)).values("total")
    )
    return Coalesce(Subquery(totals, output_field=BigIntegerField()), Value(0), output_field=BigIntegerField())


def shortages():
    demand = SalesOrderLine.objects.filter(order__status=SalesOrder.Status.WAITING)
    reserved = Case(
        When(reservation__status=StockReservation.Status.ACTIVE, then=F("reservation__quantity")),
        default=Value(0),
    )
    ordered = PurchaseOrderLine.objects.filter(order__status__in=OPEN_PURCHASES)
    received = GoodsReceiptLine.objects.filter(order_line__order__status__in=OPEN_PURCHASES)
    return (
        Product.objects.annotate(
            demand=total_for_product(demand, "product_id", F("quantity") - reserved),
            in_transit=(
                total_for_product(ordered, "product_id", "quantity")
                - total_for_product(received, "order_line__product_id", "quantity")
            ),
        )
        .annotate(suggested=Greatest(Value(0, output_field=BigIntegerField()), F("demand") - F("in_transit")))
        .filter(Q(demand__gt=0) | Q(in_transit__gt=0))
    )


def with_received_quantity(lines):
    return lines.annotate(received_quantity=Sum("receipts__quantity", default=0))
