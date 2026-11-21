from django.db import models
from django.db.models import Q

from apps.order_models import DocumentNumber, Order, OrderLine


class PurchaseOrder(Order):
    class Status(models.TextChoices):
        DRAFT = "SZKIC", "Szkic"
        ORDERED = "ZAMOWIONE", "Zamówione"
        PARTIAL = "CZESCIOWO_PRZYJETE", "Częściowo przyjęte"
        RECEIVED = "PRZYJETE", "Przyjęte"
        CANCELLED = "ANULOWANE", "Anulowane"

    number = models.CharField(max_length=32, unique=True, db_default=DocumentNumber("ZZ", "purchase_number_seq"))
    supplier = models.ForeignKey("catalog.Supplier", on_delete=models.PROTECT)
    status = models.CharField(max_length=24, choices=Status, default=Status.DRAFT)
    ordered_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["SZKIC", "ZAMOWIONE", "CZESCIOWO_PRZYJETE", "PRZYJETE", "ANULOWANE"]),
                name="purchase_order_valid_status",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "created_at", "id"]),
            models.Index(fields=["supplier", "created_at", "id"]),
            models.Index(fields=["author", "created_at", "id"]),
        ]


class PurchaseOrderLine(OrderLine):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
