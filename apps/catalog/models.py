from django.db import models
from django.db.models import Q


class CatalogEntry(models.Model):
    name = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.name


class Counterparty(CatalogEntry):
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)

    class Meta:
        abstract = True


class Customer(Counterparty):
    pass


class Supplier(Counterparty):
    pass


class Product(CatalogEntry):
    sku = models.CharField(max_length=64, unique=True)
    list_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(list_price__gte=0), name="product_price_nonnegative"),
        ]
