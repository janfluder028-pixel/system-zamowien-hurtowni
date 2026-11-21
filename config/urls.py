from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from apps.accounts import views
from apps.catalog import views as catalog
from apps.sales import views as sales

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("logowanie/", LoginView.as_view(), name="login"),
    path("wylogowanie/", LogoutView.as_view(), name="logout"),
    path("health/", views.health, name="health"),
    path("sprzedaz/", sales.order_list, name="sales-list"),
    path("sprzedaz/nowe/", sales.draft, name="sales-create"),
    path("sprzedaz/<int:pk>/", sales.order_detail, name="sales-detail"),
    path("sprzedaz/<int:pk>/edycja/", sales.draft, name="sales-edit"),
    path("sprzedaz/<int:pk>/<slug:action>/", sales.order_action, name="sales-action"),
]

for name in catalog.CATALOGS:
    urlpatterns += [
        path(f"kartoteki/{name}/", catalog.list_entries, {"catalog": name}, name=name),
        path(f"kartoteki/{name}/nowy/", catalog.edit_entry, {"catalog": name}, name=f"{name}-create"),
        path(f"kartoteki/{name}/<int:pk>/edycja/", catalog.edit_entry, {"catalog": name}, name=f"{name}-edit"),
    ]
