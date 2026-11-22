from django.conf import settings
from django.db import models
from django.db.models import Q


class DomainEvent(models.Model):
    event_type = models.CharField(max_length=48)
    occurred_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    product = models.ForeignKey("catalog.Product", null=True, on_delete=models.PROTECT)
    sales_order = models.ForeignKey("sales.SalesOrder", null=True, on_delete=models.PROTECT)
    purchase_order = models.ForeignKey("purchasing.PurchaseOrder", null=True, on_delete=models.PROTECT)
    previous_status = models.CharField(max_length=24, blank=True)
    new_status = models.CharField(max_length=24, blank=True)
    context = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(product__isnull=False, sales_order__isnull=True, purchase_order__isnull=True)
                    | Q(product__isnull=True, sales_order__isnull=False, purchase_order__isnull=True)
                    | Q(product__isnull=True, sales_order__isnull=True, purchase_order__isnull=False)
                ),
                name="event_has_one_subject",
            ),
        ]
        indexes = [
            models.Index(fields=["occurred_at", "id"], name="event_date_idx"),
            models.Index(fields=["sales_order", "occurred_at", "id"]),
            models.Index(fields=["purchase_order", "occurred_at", "id"]),
            models.Index(fields=["event_type", "occurred_at", "id"]),
        ]
