from time import sleep

from django.core.exceptions import ValidationError
from django.db import OperationalError, transaction

from apps.warehouse.models import ProductStock


class LockSetChanged(Exception):
    """The operation must acquire a fresh, ordered set of locks."""


def run_stock_transaction(operation):
    for attempt in range(4):
        try:
            with transaction.atomic():
                return operation()
        except LockSetChanged:
            pass
        except OperationalError as error:
            if getattr(error.__cause__, "sqlstate", None) not in {"40P01", "40001"}:
                raise
        if attempt < 3:
            sleep(0.01 * (attempt + 1))
    raise ValidationError("Dane zmieniły się w trakcie operacji. Odśwież stronę i spróbuj ponownie.")


def lock_stocks(product_ids):
    stocks = {
        stock.product_id: stock
        for stock in ProductStock.objects.filter(product_id__in=product_ids)
        .order_by("pk")
        .select_for_update()
    }
    if stocks.keys() != product_ids:
        raise ValidationError("Brakuje stanu magazynowego dla jednego z produktów.")
    return stocks
