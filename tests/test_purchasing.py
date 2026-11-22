from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, connections, transaction
from django.test import TransactionTestCase

from apps.accounts.roles import Role
from apps.audit.models import DomainEvent
from apps.catalog.models import Customer, Product, Supplier
from apps.purchasing.models import PurchaseOrder
from apps.purchasing.queries import shortages
from apps.purchasing.services import cancel_purchase, place_purchase, receive_purchase, save_purchase_draft
from apps.sales.models import SalesOrder
from apps.sales.services import confirm_order, issue_order, save_draft
from apps.warehouse.models import GoodsReceipt, ProductStock, ReceiptOperation, StockMovement, StockReservation


class PurchasingTests(TransactionTestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Klient")
        self.supplier = Supplier.objects.create(name="Dostawca")
        with transaction.atomic():
            self.product = Product.objects.create(name="Produkt", sku="PUR-1", list_price="3.50")
            ProductStock.objects.filter(product=self.product).update(physical_quantity=6)
            StockMovement.objects.create(product=self.product, kind=StockMovement.Kind.INITIAL, quantity=6)
        self.buyer = self.user("kupiec", Role.PURCHASING)
        self.warehouse = self.user("magazyn", Role.WAREHOUSE)
        self.seller = self.user("handel", Role.SALES)

    def user(self, name, role):
        user = get_user_model().objects.create_user(name)
        user.groups.add(Group.objects.get_or_create(name=role.value)[0])
        return user

    def sale(self, quantity):
        draft = save_draft(self.seller, customer_id=self.customer.pk, quantities={self.product.pk: quantity})
        return confirm_order(self.seller, draft.pk)

    def purchase(self, quantity):
        order = save_purchase_draft(self.buyer, supplier_id=self.supplier.pk, quantities={self.product.pk: quantity})
        return place_purchase(self.buyer, order.pk)

    def receive(self, purchase, quantity, key=None):
        return receive_purchase(
            self.warehouse, purchase.pk, quantities={purchase.lines.get().pk: quantity},
            operation_key=key or uuid4(),
        )

    def stock(self):
        return ProductStock.objects.get(product=self.product).physical_quantity

    def demand(self):
        return shortages().filter(pk=self.product.pk).values_list("demand", "in_transit", "suggested").first()

    def test_z_01_shortage_accounts_for_outstanding_purchases(self):
        waiting = self.sale(10)
        self.assertEqual(waiting.status, SalesOrder.Status.WAITING)
        self.assertEqual(self.demand(), (4, 0, 4))
        self.purchase(4)
        self.assertEqual(self.demand(), (4, 4, 0))

    def test_z_02_partial_receipts_and_complete_sales_flow(self):
        sale = self.sale(10)
        order = self.purchase(4)
        first = self.receive(order, 2)
        order.refresh_from_db()
        sale.refresh_from_db()
        self.assertEqual(order.status, PurchaseOrder.Status.PARTIAL)
        self.assertEqual(sale.status, SalesOrder.Status.WAITING)
        self.assertEqual(self.stock(), 8)
        self.assertEqual(self.demand(), (2, 2, 0))

        second = self.receive(order, 2)
        self.assertNotEqual(first.pk, second.pk)
        order.refresh_from_db()
        sale.refresh_from_db()
        self.assertEqual(order.status, PurchaseOrder.Status.RECEIVED)
        self.assertIsNotNone(order.received_at)
        self.assertEqual(sale.status, SalesOrder.Status.READY)
        self.assertEqual(sale.lines.get().reservation.quantity, 10)
        self.assertIsNone(self.demand())
        issue_order(self.warehouse, sale.pk)
        self.assertEqual(self.stock(), 0)
        self.assertFalse(StockReservation.objects.filter(status=StockReservation.Status.ACTIVE).exists())
        self.assertEqual(
            list(StockMovement.objects.order_by("pk").values_list("quantity", flat=True)), [6, 2, 2, 10],
        )

    def test_z_03_receipt_idempotency_and_overage(self):
        order = self.purchase(4)
        key = uuid4()
        with self.assertRaisesMessage(ValidationError, "przekracza pozostałość"):
            self.receive(order, 5, key)
        self.assertFalse(GoodsReceipt.objects.exists())
        self.assertFalse(ReceiptOperation.objects.exists())
        first = self.receive(order, 4, key)
        second = self.receive(order, 4, key)
        self.assertEqual(first.pk, second.pk)
        with self.assertRaisesMessage(ValidationError, "już użyty z innymi ilościami"):
            self.receive(order, 3, key)
        self.assertEqual(GoodsReceipt.objects.count(), 1)
        self.assertEqual(ReceiptOperation.objects.count(), 1)
        self.assertEqual(StockMovement.objects.filter(kind=StockMovement.Kind.RECEIPT).count(), 1)
        self.assertEqual(self.stock(), 10)

    def test_z_04_concurrent_receipts_cannot_exceed_remaining_quantity(self):
        order = self.purchase(4)
        line_id = order.lines.get().pk
        barrier = Barrier(2, timeout=8)

        def receive():
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout = '8s'")
                    cursor.execute("SELECT pg_backend_pid()")
                    backend = cursor.fetchone()[0]
                barrier.wait()
                try:
                    receipt = receive_purchase(
                        self.warehouse, order.pk, quantities={line_id: 3}, operation_key=uuid4(),
                    )
                    return backend, receipt.pk, None
                except ValidationError as error:
                    return backend, None, error.messages[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            attempts = [executor.submit(receive) for _ in range(2)]
            outcomes = [attempt.result(timeout=20) for attempt in attempts]
        self.assertEqual(len({backend for backend, _, _ in outcomes}), 2)
        self.assertEqual(sum(pk is not None for _, pk, _ in outcomes), 1)
        self.assertEqual([error for _, _, error in outcomes if error], ["Ilość przyjęcia przekracza pozostałość pozycji."])
        self.assertEqual(GoodsReceipt.objects.count(), 1)
        self.assertEqual(order.lines.get().quantity - order.receipts.get().lines.get().quantity, 1)
        self.assertEqual(self.stock(), 9)

    def test_tx_01_receipt_rolls_back_stock_reservations_and_history(self):
        sale = self.sale(10)
        purchase = self.purchase(4)
        event_ids = list(DomainEvent.objects.order_by("pk").values_list("pk", flat=True))
        with patch("apps.purchasing.services.record_purchase_event", side_effect=RuntimeError("history unavailable")):
            with self.assertRaises(RuntimeError):
                self.receive(purchase, 4)
        sale.refresh_from_db()
        purchase.refresh_from_db()
        self.assertEqual(self.stock(), 6)
        self.assertEqual(sale.lines.get().reservation.quantity, 6)
        self.assertEqual(sale.status, SalesOrder.Status.WAITING)
        self.assertEqual(purchase.status, PurchaseOrder.Status.ORDERED)
        self.assertFalse(ReceiptOperation.objects.exists())
        self.assertFalse(GoodsReceipt.objects.exists())
        self.assertFalse(StockMovement.objects.filter(kind=StockMovement.Kind.RECEIPT).exists())
        self.assertEqual(list(DomainEvent.objects.order_by("pk").values_list("pk", flat=True)), event_ids)

    def test_receipt_allocates_fifo_and_preserves_multiline_waiting_status(self):
        missing = Product.objects.create(name="Drugi", sku="PUR-2", list_price="5.00")
        first = save_draft(
            self.seller, customer_id=self.customer.pk, quantities={self.product.pk: 9, missing.pk: 1},
        )
        confirm_order(self.seller, first.pk)
        second = self.sale(3)
        self.receive(self.purchase(4), 4)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.lines.get(product=self.product).reservation.quantity, 9)
        self.assertEqual(second.lines.get().reservation.quantity, 1)
        self.assertEqual(first.status, SalesOrder.Status.WAITING)
        self.assertEqual(second.status, SalesOrder.Status.WAITING)

    def test_purchase_transitions_and_foreign_receipt_lines(self):
        draft = save_purchase_draft(self.buyer, supplier_id=self.supplier.pk, quantities={})
        with self.assertRaisesMessage(ValidationError, "co najmniej jedną pozycję"):
            place_purchase(self.buyer, draft.pk)
        cancel_purchase(self.buyer, draft.pk)
        with self.assertRaises(ValidationError):
            place_purchase(self.buyer, draft.pk)
        first = self.purchase(4)
        other = self.purchase(3)
        with self.assertRaises(ValidationError):
            cancel_purchase(self.buyer, first.pk)
        with self.assertRaises(PermissionDenied):
            receive_purchase(self.buyer, first.pk, quantities={first.lines.get().pk: 1}, operation_key=uuid4())
        with self.assertRaisesMessage(ValidationError, "nie należą do tego zakupu"):
            receive_purchase(self.warehouse, first.pk, quantities={other.lines.get().pk: 1}, operation_key=uuid4())
        self.assertFalse(GoodsReceipt.objects.exists())
