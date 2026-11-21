import os
from io import StringIO
from unittest.mock import patch

import psycopg
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.test import TransactionTestCase
from django.urls import reverse

from apps.accounts.roles import DEMO_ACCOUNTS
from apps.audit.models import DomainEvent
from apps.catalog.models import Customer, Product, Supplier
from apps.purchasing.models import PurchaseOrder
from apps.sales.models import SalesOrder, SalesOrderLine
from apps.warehouse.models import GoodsIssue, GoodsIssueLine, ProductStock, StockMovement


class PersistenceTests(TransactionTestCase):
    def test_db_01_repeat_seed_preserves_existing_data(self):
        credentials = {variable: f"test-password-{index}" for index, (_, variable) in enumerate(DEMO_ACCOUNTS.values())}
        with patch.dict(os.environ, credentials):
            for _ in range(2):
                call_command("setup_roles")
                call_command("seed_demo", stdout=StringIO())
            product = Product.objects.get(sku="DEMO-001")
            stock = ProductStock.objects.get(product=product)
            self.assertEqual(stock.physical_quantity, 6)
            self.assertEqual(StockMovement.objects.get(product=product).quantity, 6)
            user = get_user_model().objects.get(username="demo-magazyn")
            seller = get_user_model().objects.get(username="demo-handel")
            order = SalesOrder.objects.create(
                customer=Customer.objects.get(), author=seller, status=SalesOrder.Status.ISSUED,
            )
            line = SalesOrderLine.objects.create(order=order, product=product, quantity=2, unit_price="35.00")
            issue = GoodsIssue.objects.create(sales_order=order, created_by=user)
            issue_line = GoodsIssueLine.objects.create(issue=issue, order_line=line, quantity=2)
            StockMovement.objects.create(
                product=product, kind=StockMovement.Kind.ISSUE, quantity=2, actor=user, issue_line=issue_line,
            )
            stock.physical_quantity = 4
            stock.save(update_fields=["physical_quantity"])
            password_hash = user.password
            call_command("seed_demo", stdout=StringIO())

        stock.refresh_from_db()
        user.refresh_from_db()
        self.assertEqual(stock.physical_quantity, 4)
        self.assertEqual(user.password, password_hash)
        self.assertEqual(get_user_model().objects.count(), 5)
        self.assertEqual(Product.objects.count(), 1)
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(Supplier.objects.count(), 1)
        self.assertEqual(StockMovement.objects.count(), 2)
        self.assertEqual(StockMovement.objects.filter(kind=StockMovement.Kind.INITIAL).count(), 1)
        self.assertEqual(DomainEvent.objects.count(), 1)

    def test_db_02_constraints_and_document_numbers(self):
        user = get_user_model().objects.create_user("sprzedawca")
        customer = Customer.objects.create(name="Klient testowy")
        supplier = Supplier.objects.create(name="Dostawca testowy")
        product = Product.objects.create(name="Produkt testowy", sku="TEST-001", list_price="5.00")
        self.assertEqual(ProductStock.objects.get(product=product).physical_quantity, 0)
        orders = [SalesOrder.objects.create(customer=customer, author=user) for _ in range(2)]
        purchases = [PurchaseOrder.objects.create(supplier=supplier, author=user) for _ in range(2)]
        self.assertNotEqual(orders[0].number, orders[1].number)
        self.assertNotEqual(purchases[0].number, purchases[1].number)
        self.assertTrue(orders[0].number.startswith("ZS-"))
        self.assertTrue(purchases[0].number.startswith("ZZ-"))

        cases = {
            "zero line quantity": lambda: SalesOrderLine.objects.create(
                order=orders[0], product=product, quantity=0, unit_price="5.00",
            ),
            "negative price": lambda: Product.objects.create(name="Ujemna cena", sku="INVALID", list_price="-1.00"),
            "duplicate SKU": lambda: Product.objects.create(name="Duplikat", sku=product.sku, list_price="1.00"),
            "duplicate order number": lambda: SalesOrder.objects.create(
                customer=customer, author=user, number=orders[0].number,
            ),
            "missing customer": lambda: SalesOrder.objects.create(customer_id=customer.pk + 10000, author=user),
            "negative stock": lambda: ProductStock.objects.filter(product=product).update(physical_quantity=-1),
        }
        for label, operation in cases.items():
            with self.subTest(label=label), self.assertRaises(IntegrityError):
                operation()

    def test_db_03_runtime_permissions(self):
        database = connection.settings_dict
        with psycopg.connect(
            dbname=database["NAME"], host=database["HOST"], port=database["PORT"],
            user="warehouse_app", password=os.environ["DB_RUNTIME_PASSWORD"], autocommit=True,
        ) as runtime, runtime.cursor() as cursor:
            cursor.execute("SELECT current_user")
            self.assertEqual(cursor.fetchone(), ("warehouse_app",))
            cursor.execute(
                "INSERT INTO catalog_product (name, sku, list_price, is_active, created_at, updated_at) "
                "VALUES ('Towar', 'DB03', 1, true, now(), now()) RETURNING id",
            )
            product_id = cursor.fetchone()[0]
            with runtime.transaction():
                cursor.execute("UPDATE warehouse_productstock SET physical_quantity = 6 WHERE product_id = %s", (product_id,))
                cursor.execute(
                    "INSERT INTO warehouse_stockmovement (product_id, kind, quantity, created_at) "
                    "VALUES (%s, 'POCZATKOWY', 6, now())", (product_id,),
                )
                cursor.execute(
                    "INSERT INTO audit_domainevent (product_id, event_type, occurred_at, previous_status, new_status, context) "
                    "VALUES (%s, 'initial_stock', now(), '', '', '{}')", (product_id,),
                )
            cursor.execute("SELECT physical_quantity FROM warehouse_productstock WHERE product_id = %s", (product_id,))
            self.assertEqual(cursor.fetchone(), (6,))
            cursor.execute("SELECT quantity FROM warehouse_stockmovement WHERE product_id = %s", (product_id,))
            self.assertEqual(cursor.fetchone(), (6,))
            cursor.execute("SELECT event_type FROM audit_domainevent WHERE product_id = %s", (product_id,))
            self.assertEqual(cursor.fetchone(), ("initial_stock",))

            for query in ("CREATE TABLE public.denied (id int)", "CREATE TEMP TABLE denied (id int)"):
                with self.subTest(query=query), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    cursor.execute(query)
            for table, column in (("warehouse_stockmovement", "quantity"), ("audit_domainevent", "event_type")):
                for query in (
                    f"UPDATE {table} SET {column} = {column}", f"DELETE FROM {table}", f"TRUNCATE {table}",
                ):
                    with self.subTest(query=query), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        cursor.execute(query)

    def test_login_logout_and_health(self):
        get_user_model().objects.create_user("tester", password="test-local-password")
        self.assertRedirects(self.client.get(reverse("dashboard")), "/logowanie/?next=/")
        self.assertEqual(self.client.get(reverse("health")).json(), {"status": "ok"})
        self.assertRedirects(
            self.client.post(reverse("login"), {"username": "tester", "password": "test-local-password"}), "/",
        )
        self.assertContains(self.client.get(reverse("dashboard")), "tester")
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
