from django.db import models


class Role(models.TextChoices):
    ADMIN = "Administrator", "Administrator"
    SALES = "Handlowiec", "Handlowiec"
    WAREHOUSE = "Magazynier", "Magazynier"
    PURCHASING = "Zakupy", "Zakupy"
    MANAGER = "Kierownik", "Kierownik"


DEMO_ACCOUNTS = {
    Role.ADMIN: ("demo-admin", "DEMO_PASSWORD_ADMIN"),
    Role.SALES: ("demo-handel", "DEMO_PASSWORD_SALES"),
    Role.WAREHOUSE: ("demo-magazyn", "DEMO_PASSWORD_WAREHOUSE"),
    Role.PURCHASING: ("demo-zakupy", "DEMO_PASSWORD_PURCHASING"),
    Role.MANAGER: ("demo-kierownik", "DEMO_PASSWORD_MANAGER"),
}
