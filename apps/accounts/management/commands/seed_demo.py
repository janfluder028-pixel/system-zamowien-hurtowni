import os
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.accounts.roles import DEMO_ACCOUNTS
from apps.audit.models import DomainEvent
from apps.catalog.models import Customer, Product, Supplier
from apps.warehouse.models import ProductStock, StockMovement


class Command(BaseCommand):
    help = "Load fictional demo accounts and the initial stock movement."

    def handle(self, *args, **options):
        if settings.ENVIRONMENT not in {"demo", "test"}:
            raise CommandError("Demo data can only be loaded in demo or test environments.")
        if any(not os.environ.get(variable) for _, variable in DEMO_ACCOUNTS.values()):
            raise CommandError("Missing demo account passwords. Generate local configuration first.")

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(73, 1)")
            self.create_accounts()
            if not Customer.objects.filter(email="klient@example.test").exists():
                Customer.objects.create(name="Pracownia Rzeczna", email="klient@example.test")
            if not Supplier.objects.filter(email="dostawca@example.test").exists():
                Supplier.objects.create(name="Dostawy Północ", email="dostawca@example.test")
            product, created = Product.objects.get_or_create(
                sku="DEMO-001",
                defaults={"name": "Pojemnik magazynowy 20 l", "list_price": Decimal("35.00")},
            )
            if created:
                stock = ProductStock.objects.get(product=product)
                stock.physical_quantity = 6
                stock.save(update_fields=["physical_quantity"])
                StockMovement.objects.create(product=product, kind=StockMovement.Kind.INITIAL, quantity=6)
                DomainEvent.objects.create(
                    event_type="initial_stock", product=product, context={"quantity": 6},
                )

        self.stdout.write(self.style.SUCCESS("Dane demonstracyjne są gotowe."))

    def create_accounts(self):
        user_model = get_user_model()
        for role, (username, variable) in DEMO_ACCOUNTS.items():
            if user_model.objects.filter(username=username).exists():
                continue
            user = user_model.objects.create_user(username=username, password=os.environ[variable])
            user.groups.add(Group.objects.get(name=role.value))
