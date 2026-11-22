from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import F, Q, Sum
from django.forms import modelform_factory
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.roles import Role, has_role
from apps.catalog.models import Customer, Product, Supplier
from apps.warehouse.models import StockReservation

CATALOGS = {
    "klienci": (Customer, "Klienci", (Role.SALES, Role.MANAGER)),
    "dostawcy": (Supplier, "Dostawcy", (Role.PURCHASING, Role.MANAGER)),
    "produkty": (Product, "Produkty", (Role.SALES, Role.WAREHOUSE, Role.PURCHASING, Role.MANAGER)),
}


@login_required
@require_safe
def list_entries(request, catalog):
    model, title, roles = CATALOGS[catalog]
    if not has_role(request.user, *roles):
        raise PermissionDenied
    can_edit = has_role(request.user)
    entries = visible_entries(request.user, model).order_by("name", "pk")
    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if status in {"active", "inactive"}:
        entries = entries.filter(is_active=status == "active")
    match = Q(name__icontains=search)
    if model is Product:
        match |= Q(sku__icontains=search)
    if search:
        entries = entries.filter(match)
    page = Paginator(entries, 25).get_page(request.GET.get("page"))
    return render(request, "catalog/list.html", {
        "page": page, "title": title, "search": search, "can_edit": can_edit, "status": status,
        "products": model is Product,
        "create_url": reverse(f"{catalog}-create"),
        "edit_name": f"{catalog}-edit", "detail_name": f"{catalog}-detail",
    })


def visible_entries(user, model):
    entries = model.objects.all()
    roles_with_history = (Role.MANAGER, Role.WAREHOUSE) if model is Product else (Role.MANAGER,)
    if not has_role(user, *roles_with_history):
        entries = entries.filter(is_active=True)
    if model is Product:
        entries = entries.select_related("stock").annotate(
            reserved=Sum(
                "salesorderline__reservation__quantity",
                filter=Q(salesorderline__reservation__status=StockReservation.Status.ACTIVE),
                default=0,
            ),
        ).annotate(available=F("stock__physical_quantity") - F("reserved"))
    return entries


@login_required
@require_safe
def entry_detail(request, catalog, pk):
    model, title, roles = CATALOGS[catalog]
    if not has_role(request.user, *roles):
        raise PermissionDenied
    entry = get_object_or_404(visible_entries(request.user, model), pk=pk)
    return render(request, "catalog/detail.html", {
        "entry": entry, "title": title, "list_url": reverse(catalog),
        "product": model is Product,
        "edit_url": reverse(f"{catalog}-edit", args=[pk]) if has_role(request.user) else "",
    })


@login_required
@require_http_methods(["GET", "POST"])
def edit_entry(request, catalog, pk=None):
    if not has_role(request.user):
        raise PermissionDenied
    model, title, _ = CATALOGS[catalog]
    instance = get_object_or_404(model, pk=pk) if pk is not None else None
    fields = ["sku", "name", "list_price"] if model is Product else ["name", "email", "phone"]
    form_type = modelform_factory(
        model, fields=[*fields, "is_active"],
        labels={"name": "Nazwa", "sku": "SKU", "list_price": "Cena w PLN", "email": "E-mail",
                "phone": "Telefon", "is_active": "Aktywny"},
    )
    form = form_type(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect(catalog)
    return render(request, "catalog/edit.html", {
        "title": title, "form": form, "instance": instance, "list_url": reverse(catalog),
    })
