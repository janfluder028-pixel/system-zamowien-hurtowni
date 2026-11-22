from django.core.exceptions import ValidationError

from apps.catalog.models import Product

MAX_QUANTITY = 2_147_483_647


def validate_quantities(quantities):
    if any(type(quantity) is not int or not 0 < quantity <= MAX_QUANTITY for quantity in quantities.values()):
        raise ValidationError("Ilość każdej pozycji musi być dodatnią liczbą całkowitą.")


def active_products(quantities):
    products = Product.objects.filter(is_active=True).in_bulk(quantities)
    if products.keys() != quantities.keys():
        raise ValidationError("Wybierz aktywne produkty.")
    return products


def replace_lines(order, quantities, products):
    existing = {line.product_id: line for line in order.lines.all()}
    order.lines.exclude(product_id__in=quantities).delete()
    for product_id, quantity in quantities.items():
        if line := existing.get(product_id):
            if line.quantity != quantity:
                line.quantity = quantity
                line.save(update_fields=["quantity"])
        else:
            order.lines.create(
                product_id=product_id, quantity=quantity, unit_price=products[product_id].list_price,
            )
