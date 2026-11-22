from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.roles import Role
from apps.catalog.models import Customer, Product
from apps.sales.models import SalesOrder
from apps.warehouse.models import ProductStock, StockMovement


class SalesHttpTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = Customer.objects.create(name="Klient hurtowni")
        with transaction.atomic():
            cls.product = Product.objects.create(name="Pojemnik", sku="TEST-01", list_price="16")
            ProductStock.objects.filter(product=cls.product).update(physical_quantity=6)
            StockMovement.objects.create(product=cls.product, kind=StockMovement.Kind.INITIAL, quantity=6)
        accounts = get_user_model()
        for username, role in (
            ("seller", Role.SALES), ("outsider", Role.SALES), ("warehouse", Role.WAREHOUSE),
            ("manager", Role.MANAGER), ("admin", Role.ADMIN),
        ):
            member = accounts.objects.create_user(username)
            member.groups.add(Group.objects.get_or_create(name=role.value)[0])
            setattr(cls, username, member)

    def draft_data(self, quantity=6):
        return {
            "customer": self.customer.pk,
            "pozycje-TOTAL_FORMS": "1",
            "pozycje-INITIAL_FORMS": "0",
            "pozycje-0-product": self.product.pk,
            "pozycje-0-quantity": str(quantity),
        }

    def test_sale_is_available_through_role_specific_views(self):
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("sales-create")), "Dodaj wiersz")
        created = self.client.post(reverse("sales-create"), self.draft_data())
        order = SalesOrder.objects.get(author=self.seller)
        detail = reverse("sales-detail", args=[order.pk])
        self.assertRedirects(created, detail)
        self.assertContains(self.client.get(detail), "Pojemnik")
        self.assertContains(self.client.get(reverse("sales-list"), {"q": order.number}), order.number)

        self.assertRedirects(self.client.post(reverse("sales-action", args=[order.pk, "potwierdz"])), detail)
        self.assertContains(self.client.get(detail), "Gotowe do wydania")
        self.assertEqual(self.client.get(reverse("sales-edit", args=[order.pk])).status_code, 403)

        self.client.force_login(self.warehouse)
        self.assertContains(self.client.get(detail), "Wydaj zamówienie")
        self.assertContains(self.client.get(reverse("produkty")), "<td>0</td>", html=True, count=1)
        issued = self.client.post(reverse("sales-action", args=[order.pk, "wydaj"]), follow=True)
        self.assertContains(issued, "Wydane")
        self.assertFalse(issued.context["can_issue"])

    def test_auth_01_access_checks(self):
        self.client.force_login(self.seller)
        self.client.post(reverse("sales-create"), self.draft_data())
        order = SalesOrder.objects.get(author=self.seller)
        confirm = reverse("sales-action", args=[order.pk, "potwierdz"])
        issue = reverse("sales-action", args=[order.pk, "wydaj"])

        guest = Client()
        self.assertEqual(guest.post(confirm).status_code, 302)
        self.assertTrue(guest.post(confirm)["Location"].startswith(reverse("login")))
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(confirm).status_code, 404)
        self.assertEqual(self.client.post(reverse("sales-edit", args=[order.pk]), self.draft_data()).status_code, 404)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(confirm).status_code, 403)
        self.assertEqual(self.client.post(issue).status_code, 403)

        order.refresh_from_db()
        self.assertEqual(order.status, SalesOrder.Status.DRAFT)

    def test_auth_02_csrf_and_http_method(self):
        self.client.force_login(self.seller)
        self.client.post(reverse("sales-create"), self.draft_data())
        order = SalesOrder.objects.get(author=self.seller)
        confirm = reverse("sales-action", args=[order.pk, "potwierdz"])
        guarded = Client(enforce_csrf_checks=True)
        guarded.force_login(self.seller)
        self.assertEqual(guarded.post(confirm).status_code, 403)
        self.assertEqual(guarded.get(confirm).status_code, 405)
        order.refresh_from_db()
        self.assertEqual(order.status, SalesOrder.Status.DRAFT)

    def test_catalog_management_and_draft_form_validation(self):
        self.client.force_login(self.admin)
        new = reverse("produkty-create")
        self.assertContains(self.client.get(new), "Cena w PLN")
        created = self.client.post(new, {
            "sku": "TEST-02", "name": "Drugi produkt", "list_price": "7.50", "is_active": "on",
        })
        self.assertRedirects(created, reverse("produkty"))
        product = Product.objects.get(sku="TEST-02")
        self.assertEqual(product.stock.physical_quantity, 0)
        self.client.post(reverse("produkty-edit", args=[product.pk]), {
            "sku": product.sku, "name": product.name, "list_price": "7.50",
        })
        product.refresh_from_db()
        self.assertFalse(product.is_active)

        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(new).status_code, 403)
        response = self.client.post(reverse("sales-create"), {
            **self.draft_data(), "pozycje-0-product": product.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SalesOrder.objects.exists())
        response = self.client.post(reverse("sales-create"), {
            **self.draft_data(), "pozycje-TOTAL_FORMS": "2",
            "pozycje-1-product": self.product.pk, "pozycje-1-quantity": "2",
        })
        self.assertContains(response, "Produkt może występować w zamówieniu tylko raz.")
        self.assertFalse(SalesOrder.objects.exists())
