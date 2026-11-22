from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.roles import Role
from apps.catalog.models import Customer, Product, Supplier
from apps.purchasing.services import place_purchase, receive_purchase, save_purchase_draft
from apps.sales.models import SalesOrder
from apps.sales.services import confirm_order, issue_order, save_draft
from apps.warehouse.models import ProductStock, StockMovement


class ReportingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = Customer.objects.create(name="Klient")
        cls.supplier = Supplier.objects.create(name="Dostawca")
        cls.product = Product.objects.create(name="Pojemnik", sku="REP-1", list_price="35.00")
        ProductStock.objects.filter(product=cls.product).update(physical_quantity=6)
        StockMovement.objects.create(product=cls.product, kind=StockMovement.Kind.INITIAL, quantity=6)
        for name, role in (
            ("seller", Role.SALES), ("buyer", Role.PURCHASING),
            ("warehouse", Role.WAREHOUSE), ("manager", Role.MANAGER),
        ):
            user = get_user_model().objects.create_user(name)
            user.groups.add(Group.objects.get_or_create(name=role.value)[0])
            setattr(cls, name, user)

    def test_rep_01_reports_reconcile_with_inventory_and_orders(self):
        draft = save_draft(self.seller, customer_id=self.customer.pk, quantities={self.product.pk: 10})
        order = confirm_order(self.seller, draft.pk)
        purchase = save_purchase_draft(self.buyer, supplier_id=self.supplier.pk, quantities={self.product.pk: 5})
        place_purchase(self.buyer, purchase.pk)
        line = purchase.lines.get()
        receive_purchase(self.warehouse, purchase.pk, quantities={line.pk: 2}, operation_key=uuid4())

        self.client.force_login(self.manager)
        availability = self.client.get(reverse("produkty")).context["page"][0]
        self.assertEqual((availability.stock.physical_quantity, availability.reserved, availability.available), (8, 8, 0))
        shortage = self.client.get(reverse("shortages")).context["page"][0]
        self.assertEqual((shortage.demand, shortage.in_transit, shortage.suggested), (2, 3, 0))

        Product.objects.filter(pk=self.product.pk).update(list_price=111)
        receive_purchase(self.warehouse, purchase.pk, quantities={line.pk: 2}, operation_key=uuid4())
        issue_order(self.warehouse, order.pk)
        receive_purchase(self.warehouse, purchase.pk, quantities={line.pk: 1}, operation_key=uuid4())
        save_draft(self.seller, customer_id=self.customer.pk, quantities={self.product.pk: 1})

        order.refresh_from_db()
        today = timezone.localdate(order.issued_at)
        SalesOrder.objects.filter(pk=order.pk).update(created_at=order.created_at.replace(year=order.created_at.year - 1))
        issued = self.client.get(reverse("report-sales"), {"since": today, "until": today})
        self.assertEqual(issued.context["totals"], {"documents": 1, "units": 10, "value": Decimal("350.00")})
        self.assertContains(issued, order.number)
        self.assertEqual(self.client.get(reverse("report-sales"), {"until": "2000-01-01"}).context["totals"]["documents"], 0)

        movements = self.client.get(reverse("movements"), {"product": "rep-1", "actor": "warehouse", "kind": "WYDANIE", "document": order.number})
        self.assertEqual([row.quantity for row in movements.context["page"]], [10])
        self.assertContains(movements, reverse("issue-detail", args=[order.pk]))
        all_movements = self.client.get(reverse("movements")).context["page"]
        signed_sum = sum(-row.quantity if row.kind == StockMovement.Kind.ISSUE else row.quantity for row in all_movements)
        availability = self.client.get(reverse("produkty")).context["page"][0]
        self.assertEqual((signed_sum, availability.stock.physical_quantity, availability.reserved, availability.available), (1, 1, 0, 1))

        history = self.client.get(reverse("domain-history"), {"document": order.number})
        self.assertIn("sales_issued", [event.event_type for event, *_ in history.context["events"]])
        self.assertEqual(self.client.get(reverse("issue-detail", args=[order.pk])).status_code, 200)

    def test_report_access_and_invalid_ranges(self):
        self.client.force_login(self.seller)
        for name in ("reports", "report-sales", "movements", "domain-history"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.client.force_login(self.warehouse)
        self.assertEqual(self.client.get(reverse("movements")).status_code, 200)
        self.assertEqual(self.client.get(reverse("report-sales")).status_code, 403)
        self.client.force_login(self.manager)
        response = self.client.get(reverse("report-sales"), {"since": "2026-04-05", "until": "2026-04-01"})
        self.assertContains(response, "Data końcowa musi przypadać")
        self.assertEqual(response.context["totals"]["documents"], 0)
