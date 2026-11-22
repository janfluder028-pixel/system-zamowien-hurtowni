from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.accounts.roles import Role
from apps.catalog.models import Customer, Product, Supplier
from apps.purchasing.models import PurchaseOrder
from apps.sales.models import SalesOrder
from apps.sales.services import confirm_order, save_draft
from apps.warehouse.models import GoodsReceipt, ProductStock, StockMovement


class PurchasingHttpTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = Customer.objects.create(name="Klient")
        cls.supplier = Supplier.objects.create(name="Dostawca")
        cls.product = Product.objects.create(name="Towar", sku="TEST-PUR", list_price="9.50")
        ProductStock.objects.filter(product=cls.product).update(physical_quantity=6)
        StockMovement.objects.create(product=cls.product, kind=StockMovement.Kind.INITIAL, quantity=6)
        for username, role in (("buyer", Role.PURCHASING), ("warehouse", Role.WAREHOUSE), ("seller", Role.SALES)):
            account = get_user_model().objects.create_user(username)
            account.groups.add(Group.objects.get_or_create(name=role.value)[0])
            setattr(cls, username, account)
        sale = save_draft(cls.seller, customer_id=cls.customer.pk, quantities={cls.product.pk: 10})
        cls.sale = confirm_order(cls.seller, sale.pk)

    def test_shortage_prefills_purchase_and_replayed_post_returns_same_receipt(self):
        self.client.force_login(self.buyer)
        shortage = self.client.get(reverse("shortages"))
        self.assertEqual(shortage.context["page"][0].suggested, 4)
        url = reverse("purchase-create") + f"?produkt={self.product.pk}"
        draft = self.client.get(url)
        self.assertEqual(draft.context["rows"].initial, [{"product": self.product.pk, "quantity": 4}])
        created = self.client.post(url, {
            "supplier": self.supplier.pk,
            "pozycje-TOTAL_FORMS": 1,
            "pozycje-INITIAL_FORMS": 1,
            "pozycje-0-product": self.product.pk,
            "pozycje-0-quantity": 4,
        })
        order = PurchaseOrder.objects.get()
        detail = reverse("purchase-detail", args=[order.pk])
        receive = reverse("purchase-receive", args=[order.pk])
        self.assertRedirects(created, detail)
        self.assertEqual(self.client.get(receive).status_code, 403)
        self.assertRedirects(self.client.post(reverse("purchase-action", args=[order.pk, "zamow"])), detail)
        self.assertEqual(self.client.get(reverse("shortages")).context["page"][0].in_transit, 4)

        self.client.force_login(self.warehouse)
        page = self.client.get(receive)
        self.assertContains(page, "Przyjęcie dostawy")
        form = page.context["form"]
        key = form["operation_key"].value()
        field = f"ilosc_{order.lines.get().pk}"
        self.assertEqual(form.fields[field].widget.attrs["max"], 4)
        payload = {"operation_key": str(key), field: 4}
        first = self.client.post(receive, payload)
        receipt = GoodsReceipt.objects.get(purchase_order=order)
        target = reverse("receipt-detail", args=[order.pk, receipt.pk])
        self.assertRedirects(first, target)
        self.assertRedirects(self.client.post(receive, payload), target)
        changed = self.client.post(receive, {**payload, field: 3})
        self.assertContains(changed, "Klucz przyjęcia został już użyty z innymi ilościami.")
        invalid = self.client.post(receive, {**payload, "ilosc_99999": 1})
        self.assertContains(invalid, "Wybrane pozycje nie należą do tego zakupu.")
        self.assertEqual(GoodsReceipt.objects.count(), 1)
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.status, SalesOrder.Status.READY)
