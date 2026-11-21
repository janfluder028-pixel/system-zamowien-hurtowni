from django.conf import settings
from django.db import models
from django.db.models import Q


class DocumentNumber(models.Func):
    """A PostgreSQL sequence provides a unique number even for concurrent inserts."""

    template = "concat('%(prefix)s-', nextval('%(sequence)s'))"
    output_field = models.CharField(max_length=32)

    def __init__(self, prefix, sequence):
        super().__init__(prefix=prefix, sequence=sequence)


class Order(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return str(self.number)


class OrderLine(models.Model):
    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        abstract = True
        constraints = [
            models.UniqueConstraint(fields=["order", "product"], name="%(app_label)s_line_product_uniq"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="%(app_label)s_line_qty_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="%(app_label)s_line_price_nonnegative"),
        ]
