from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import close_old_connections, connection, connections, transaction
from django.test import TransactionTestCase

from apps.accounts.roles import Role
from apps.audit.models import DomainEvent
from apps.catalog.models import Customer, Product
from apps.sales.models import SalesOrder
from apps.sales.services import cancel_order, confirm_order, issue_order, save_draft
from apps.warehouse.models import GoodsIssue, ProductStock, StockMovement, StockReservation


class SalesTests(TransactionTestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Klient")
        self.seller = self.user("handlowiec", Role.SALES)
        self.warehouse = self.user("magazynier", Role.WAREHOUSE)
        self.product = self.stocked_product("SKU-1", 6)

    def user(self, name, role):
        user = get_user_model().objects.create_user(name)
        user.groups.add(Group.objects.get_or_create(name=role.value)[0])
        return user

    def stocked_product(self, sku, quantity):
        with transaction.atomic():
            product = Product.objects.create(name=sku, sku=sku, list_price=Decimal("4.20"))
            if quantity:
                ProductStock.objects.filter(product=product).update(physical_quantity=quantity)
                StockMovement.objects.create(product=product, kind=StockMovement.Kind.INITIAL, quantity=quantity)
            return product

    def draft(self, quantity=None, *, products=None):
        return save_draft(
            self.seller, customer_id=self.customer.pk,
            quantities=products if products is not None else ({self.product.pk: quantity} if quantity else {}),
        )

    def reserved(self, order):
        return list(
            StockReservation.objects.filter(order_line__order=order, status=StockReservation.Status.ACTIVE)
            .order_by("order_line__product_id").values_list("quantity", flat=True)
        )

    def concurrent(self, operation, actor, orders, *, rejected=False):
        barrier = Barrier(len(orders), timeout=8)

        def run(order_id):
            close_old_connections()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout = '8s'")
                    cursor.execute("SELECT pg_backend_pid()")
                    backend = cursor.fetchone()[0]
                barrier.wait()
                try:
                    return backend, operation(actor, order_id).pk
                except ValidationError:
                    if not rejected:
                        raise
                    return backend, None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(orders)) as executor:
            futures = [executor.submit(run, order.pk) for order in orders]
            outcomes = [future.result(timeout=20) for future in futures]
        self.assertEqual(len({backend for backend, _ in outcomes}), len(orders))
        return [result for _, result in outcomes]

    def test_s_01_empty_and_partial_confirmation(self):
        empty = self.draft()
        with self.assertRaisesMessage(ValidationError, "Dodaj co najmniej jedną pozycję."):
            confirm_order(self.seller, empty.pk)
        empty.refresh_from_db()
        self.assertEqual(empty.status, SalesOrder.Status.DRAFT)
        partial = confirm_order(self.seller, self.draft(10).pk)
        self.assertEqual(partial.status, SalesOrder.Status.WAITING)
        self.assertEqual(self.reserved(partial), [6])
        self.assertEqual(partial.lines.get().quantity - sum(self.reserved(partial)), 4)
        with self.assertRaises(ValidationError):
            confirm_order(self.seller, partial.pk)

    def test_s_02_concurrent_confirmation(self):
        product = self.stocked_product("SKU-10", 10)
        orders = [self.draft(products={product.pk: 6}) for _ in range(2)]
        self.concurrent(confirm_order, self.seller, orders)
        self.assertEqual(sorted(sum(self.reserved(order)) for order in orders), [4, 6])
        earlier = SalesOrder.objects.filter(pk__in=[order.pk for order in orders]).order_by("confirmed_at", "pk").first()
        self.assertEqual(self.reserved(earlier), [6])

    def test_s_03_cancellation_reallocates_fifo_and_updates_history(self):
        occupied = confirm_order(self.seller, self.draft(6).pk)
        first = confirm_order(self.seller, self.draft(4).pk)
        second = confirm_order(self.seller, self.draft(4).pk)
        self.assertEqual(self.reserved(first), [])
        self.assertEqual(self.reserved(second), [])
        cancel_order(self.seller, occupied.pk)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(self.reserved(first), [4])
        self.assertEqual(self.reserved(second), [2])
        self.assertEqual(first.status, SalesOrder.Status.READY)
        self.assertEqual(second.status, SalesOrder.Status.WAITING)
        self.assertTrue(DomainEvent.objects.filter(sales_order=first, event_type="sales_ready").exists())
        self.assertTrue(DomainEvent.objects.filter(sales_order=occupied, new_status=SalesOrder.Status.CANCELLED).exists())
        with self.assertRaises(ValidationError):
            cancel_order(self.seller, occupied.pk)

    def test_s_04_issue_once_even_with_two_requests(self):
        partial = confirm_order(self.seller, self.draft(10).pk)
        with self.assertRaises(ValidationError):
            issue_order(self.warehouse, partial.pk)
        cancel_order(self.seller, partial.pk)
        ready = confirm_order(self.seller, self.draft(6).pk)
        results = self.concurrent(issue_order, self.warehouse, [ready, ready], rejected=True)
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(GoodsIssue.objects.filter(sales_order=ready).count(), 1)
        self.assertEqual(StockMovement.objects.get(kind=StockMovement.Kind.ISSUE).quantity, 6)
        self.assertEqual(ProductStock.objects.get(product=self.product).physical_quantity, 0)
        self.assertEqual(self.reserved(ready), [])
        ready.refresh_from_db()
        self.assertEqual(ready.status, SalesOrder.Status.ISSUED)

    def test_s_05_prices_are_snapshotted_and_confirmed_order_is_immutable(self):
        order = self.draft(1)
        Product.objects.filter(pk=self.product.pk).update(list_price="99.00")
        save_draft(self.seller, order_id=order.pk, customer_id=self.customer.pk, quantities={self.product.pk: 2})
        self.assertEqual(order.lines.get().unit_price, Decimal("4.20"))
        confirm_order(self.seller, order.pk)
        with self.assertRaises(ValidationError):
            save_draft(self.seller, order_id=order.pk, customer_id=self.customer.pk, quantities={})

    def test_s_06_reverse_line_order_cannot_overreserve(self):
        second = self.stocked_product("SKU-2", 3)
        orders = [
            self.draft(products={self.product.pk: 4, second.pk: 2}),
            self.draft(products={second.pk: 2, self.product.pk: 4}),
        ]
        self.concurrent(confirm_order, self.seller, orders)
        for product, expected in ((self.product, 6), (second, 3)):
            quantities = StockReservation.objects.filter(
                order_line__product=product, status=StockReservation.Status.ACTIVE,
            ).values_list("quantity", flat=True)
            self.assertEqual(sum(quantities), expected)

    def test_issue_rolls_back_at_every_layer_on_event_error(self):
        ready = confirm_order(self.seller, self.draft(6).pk)
        with patch("apps.sales.services.record_status", side_effect=RuntimeError("audit failure")):
            with self.assertRaises(RuntimeError):
                issue_order(self.warehouse, ready.pk)
        ready.refresh_from_db()
        self.assertEqual(ready.status, SalesOrder.Status.READY)
        self.assertEqual(self.reserved(ready), [6])
        self.assertEqual(ProductStock.objects.get(product=self.product).physical_quantity, 6)
        self.assertFalse(GoodsIssue.objects.exists())
        self.assertFalse(StockMovement.objects.filter(kind=StockMovement.Kind.ISSUE).exists())
        self.assertFalse(DomainEvent.objects.filter(event_type="sales_issued").exists())

    def test_ownership_roles_and_active_catalog(self):
        outsider = self.user("inny-handlowiec", Role.SALES)
        order = self.draft(1)
        with self.assertRaises(PermissionDenied):
            cancel_order(outsider, order.pk)
        with self.assertRaises(PermissionDenied):
            issue_order(self.seller, order.pk)
        Product.objects.filter(pk=self.product.pk).update(is_active=False)
        with self.assertRaises(ValidationError):
            self.draft(1)
