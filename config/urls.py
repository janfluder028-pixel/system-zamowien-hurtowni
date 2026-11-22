from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from apps.accounts import views
from apps.catalog import views as catalog
from apps.reporting import views as reporting
from apps.sales import views as sales
from apps.purchasing import views as purchasing

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("logowanie/", LoginView.as_view(), name="login"),
    path("wylogowanie/", LogoutView.as_view(), name="logout"),
    path("health/", views.health, name="health"),
    path("konta/", views.account_list, name="accounts"),
    path("konta/nowe/", views.account_edit, name="account-create"),
    path("konta/<int:pk>/edycja/", views.account_edit, name="account-edit"),
    path("raporty/", reporting.overview, name="reports"),
    path("raporty/sprzedaz/", reporting.sales, name="report-sales"),
    path("magazyn/ruchy/", reporting.movements, name="movements"),
    path("raporty/historia/", reporting.history, name="domain-history"),
    path("braki/", purchasing.shortage_list, name="shortages"),
    path("zakupy/", purchasing.order_list, name="purchase-list"),
    path("zakupy/nowe/", purchasing.draft, name="purchase-create"),
    path("zakupy/<int:pk>/", purchasing.order_detail, name="purchase-detail"),
    path("zakupy/<int:pk>/edycja/", purchasing.draft, name="purchase-edit"),
    path("zakupy/<int:pk>/przyjecie/", purchasing.receive, name="purchase-receive"),
    path("zakupy/<int:pk>/przyjecia/<int:receipt_id>/", purchasing.receipt_detail, name="receipt-detail"),
    path("zakupy/<int:pk>/<slug:action>/", purchasing.order_action, name="purchase-action"),
    path("sprzedaz/", sales.order_list, name="sales-list"),
    path("sprzedaz/nowe/", sales.draft, name="sales-create"),
    path("sprzedaz/<int:pk>/", sales.order_detail, name="sales-detail"),
    path("sprzedaz/<int:pk>/edycja/", sales.draft, name="sales-edit"),
    path("sprzedaz/<int:pk>/wydanie/", sales.issue_detail, name="issue-detail"),
    path("sprzedaz/<int:pk>/<slug:action>/", sales.order_action, name="sales-action"),
]

for name in catalog.CATALOGS:
    urlpatterns += [
        path(f"kartoteki/{name}/", catalog.list_entries, {"catalog": name}, name=name),
        path(f"kartoteki/{name}/nowy/", catalog.edit_entry, {"catalog": name}, name=f"{name}-create"),
        path(f"kartoteki/{name}/<int:pk>/", catalog.entry_detail, {"catalog": name}, name=f"{name}-detail"),
        path(f"kartoteki/{name}/<int:pk>/edycja/", catalog.edit_entry, {"catalog": name}, name=f"{name}-edit"),
    ]
