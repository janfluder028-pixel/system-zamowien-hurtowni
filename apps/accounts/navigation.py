from django.urls import reverse

from apps.accounts.roles import Role

MENU = (
    ("Pulpit", "dashboard", ()),
    ("Sprzedaż", "sales-list", (Role.SALES, Role.WAREHOUSE, Role.MANAGER)),
    ("Zakupy", "purchase-list", (Role.PURCHASING, Role.WAREHOUSE, Role.MANAGER)),
    ("Braki i towar w drodze", "shortages", (Role.PURCHASING, Role.MANAGER)),
    ("Klienci", "klienci", (Role.SALES, Role.MANAGER)),
    ("Dostawcy", "dostawcy", (Role.PURCHASING, Role.MANAGER)),
    ("Produkty", "produkty", (Role.SALES, Role.WAREHOUSE, Role.PURCHASING, Role.MANAGER)),
    ("Ruchy magazynowe", "movements", (Role.WAREHOUSE, Role.MANAGER)),
    ("Raporty", "reports", (Role.MANAGER,)),
    ("Konta i role", "accounts", (Role.ADMIN,)),
)


def navigation(request):
    if not request.user.is_authenticated:
        return {}
    roles = set(request.user.groups.values_list("name", flat=True))
    admin = request.user.is_superuser or Role.ADMIN in roles
    links = []
    for label, route, permissions in MENU:
        if admin or not permissions or roles.intersection(permissions):
            href = reverse(route)
            current = request.path == href if href == "/" else request.path.startswith(href)
            links.append((label, href, current))
    return {"menu_links": links, "role_labels": sorted(roles.intersection(Role.values))}
