from django.db import models
from django.db.models import Q

from apps.order_models import DocumentNumber, Order, OrderLine


class SalesOrder(Order):
    class Status(models.TextChoices):
        DRAFT = "SZKIC", "Szkic"
        WAITING = "OCZEKUJE_NA_TOWAR", "Oczekuje na towar"
        READY = "GOTOWE_DO_WYDANIA", "Gotowe do wydania"
        ISSUED = "WYDANE", "Wydane"
        CANCELLED = "ANULOWANE", "Anulowane"

    number = models.CharField(max_length=32, unique=True, db_default=DocumentNumber("ZS", "sales_number_seq"))
    customer = models.ForeignKey("catalog.Customer", on_delete=models.PROTECT)
    status = models.CharField(max_length=24, choices=Status, default=Status.DRAFT)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["SZKIC", "OCZEKUJE_NA_TOWAR", "GOTOWE_DO_WYDANIA", "WYDANE", "ANULOWANE"]),
                name="sales_order_valid_status",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "created_at", "id"]),
            models.Index(fields=["author", "created_at", "id"]),
            models.Index(fields=["customer", "created_at", "id"]),
            models.Index(fields=["status", "confirmed_at", "id"]),
            models.Index(fields=["issued_at", "id"], condition=Q(status="WYDANE"), name="sales_issued_date_idx"),
        ]


class SalesOrderLine(OrderLine):
    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="lines")
