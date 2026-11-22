from django.conf import settings
from django.db import models
from django.db.models import Q


class ProductStock(models.Model):
    product = models.OneToOneField("catalog.Product", on_delete=models.PROTECT, related_name="stock")
    physical_quantity = models.PositiveIntegerField(default=0, db_default=0)


class StockReservation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "AKTYWNA", "Aktywna"
        RELEASED = "ZWOLNIONA", "Zwolniona"
        CONSUMED = "ROZLICZONA", "Rozliczona"

    order_line = models.OneToOneField("sales.SalesOrderLine", on_delete=models.PROTECT, related_name="reservation")
    quantity = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=12, choices=Status, default=Status.ACTIVE)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["AKTYWNA", "ZWOLNIONA", "ROZLICZONA"]),
                name="reservation_valid_status",
            ),
        ]
        indexes = [
            models.Index(fields=["order_line"], condition=Q(status="AKTYWNA"), name="active_reservation_line_idx"),
        ]


class GoodsReceipt(models.Model):
    purchase_order = models.ForeignKey("purchasing.PurchaseOrder", on_delete=models.PROTECT, related_name="receipts")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class GoodsReceiptLine(models.Model):
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.PROTECT, related_name="lines")
    order_line = models.ForeignKey("purchasing.PurchaseOrderLine", on_delete=models.PROTECT, related_name="receipts")
    quantity = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["receipt", "order_line"], name="receipt_line_source_uniq"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="receipt_line_positive_qty"),
        ]


class GoodsIssue(models.Model):
    sales_order = models.OneToOneField("sales.SalesOrder", on_delete=models.PROTECT, related_name="issue")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class GoodsIssueLine(models.Model):
    issue = models.ForeignKey(GoodsIssue, on_delete=models.PROTECT, related_name="lines")
    order_line = models.OneToOneField("sales.SalesOrderLine", on_delete=models.PROTECT, related_name="issue_line")
    quantity = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="issue_line_positive_qty"),
        ]


class ReceiptOperation(models.Model):
    purchase_order = models.ForeignKey("purchasing.PurchaseOrder", on_delete=models.PROTECT)
    operation_key = models.UUIDField()
    payload_digest = models.CharField(max_length=64)
    receipt = models.OneToOneField(GoodsReceipt, on_delete=models.PROTECT, related_name="operation")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["purchase_order", "operation_key"], name="receipt_operation_key_uniq"),
        ]


class StockMovement(models.Model):
    class Kind(models.TextChoices):
        INITIAL = "POCZATKOWY", "Stan początkowy"
        RECEIPT = "PRZYJECIE", "Przyjęcie"
        ISSUE = "WYDANIE", "Wydanie"

    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT)
    kind = models.CharField(max_length=12, choices=Kind)
    quantity = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    receipt_line = models.OneToOneField(GoodsReceiptLine, null=True, on_delete=models.PROTECT)
    issue_line = models.OneToOneField(GoodsIssueLine, null=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="movement_positive_qty"),
            models.CheckConstraint(
                condition=(
                    Q(kind="POCZATKOWY", receipt_line__isnull=True, issue_line__isnull=True)
                    | Q(kind="PRZYJECIE", receipt_line__isnull=False, issue_line__isnull=True, actor__isnull=False)
                    | Q(kind="WYDANIE", receipt_line__isnull=True, issue_line__isnull=False, actor__isnull=False)
                ),
                name="movement_source_matches_kind",
            ),
            models.UniqueConstraint(fields=["product"], condition=Q(kind="POCZATKOWY"), name="initial_movement_per_product"),
        ]
        indexes = [
            models.Index(fields=["created_at", "id"], name="movement_date_idx"),
            models.Index(fields=["product", "created_at", "id"]),
            models.Index(fields=["kind", "created_at", "id"]),
            models.Index(fields=["actor", "created_at", "id"]),
        ]
