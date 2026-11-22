from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.accounts.roles import Role


class AccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_user("administrator")
        cls.admin_group = Group.objects.get_or_create(name=Role.ADMIN)[0]
        cls.admin.groups.add(cls.admin_group)
        cls.seller_group = Group.objects.get_or_create(name=Role.SALES)[0]

    def test_admin_creates_and_deactivates_an_account(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("account-create"), {
            "username": "handlowiec", "is_active": "on", "roles": [self.seller_group.pk],
            "password": "LokalneTest-92-dostawy",
        })
        self.assertRedirects(response, reverse("accounts"))
        user = get_user_model().objects.get(username="handlowiec")
        self.assertTrue(user.check_password("LokalneTest-92-dostawy"))
        self.assertTrue(user.groups.filter(pk=self.seller_group.pk).exists())
        self.assertRedirects(self.client.post(reverse("account-edit", args=[user.pk]), {
            "username": "handlowiec", "roles": [self.seller_group.pk],
        }), reverse("accounts"))
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertTrue(user.check_password("LokalneTest-92-dostawy"))

    def test_role_changes_require_admin_and_cannot_lock_out_self(self):
        seller = get_user_model().objects.create_user("seller")
        seller.groups.add(self.seller_group)
        self.client.force_login(seller)
        for route in ("accounts", "account-create"):
            self.assertEqual(self.client.get(reverse(route)).status_code, 403)
        self.assertEqual(self.client.post(reverse("account-edit", args=[self.admin.pk]), {}).status_code, 403)
        self.client.force_login(self.admin)
        response = self.client.post(reverse("account-edit", args=[self.admin.pk]), {
            "username": self.admin.username, "roles": [self.seller_group.pk],
        })
        self.assertContains(response, "Własne konto musi zachować rolę administratora.")
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertTrue(self.admin.groups.filter(pk=self.admin_group.pk).exists())
