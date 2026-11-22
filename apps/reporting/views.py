from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, F, Q, Sum
from django.shortcuts import render
from django.views.decorators.http import require_safe

from apps.accounts.roles import Role, has_role
from apps.audit.labels import EVENT_LABELS
from apps.audit.models import DomainEvent
from apps.purchasing.models import PurchaseOrder
from apps.reporting.forms import DateRangeForm, EventFilter, MovementFilter
from apps.sales.models import SalesOrder, SalesOrderLine
from apps.warehouse.models import StockMovement


@login_required
@require_safe
def overview(request):
    if not has_role(request.user, Role.MANAGER):
        raise PermissionDenied
    return render(request, "reporting/overview.html")


@login_required
@require_safe
def sales(request):
    if not has_role(request.user, Role.MANAGER):
        raise PermissionDenied
    orders = SalesOrder.objects.filter(status=SalesOrder.Status.ISSUED)
    form = DateRangeForm(request.GET)
    orders = form.apply(orders, "issued_at") if form.is_valid() else orders.none()
    values = SalesOrderLine.objects.filter(order__in=orders).aggregate(
        documents=Count("order", distinct=True),
        units=Sum("quantity", default=0),
        value=Sum(F("quantity") * F("unit_price"), default=0),
    )
    orders = orders.select_related("customer").annotate(
        total=Sum(F("lines__quantity") * F("lines__unit_price"), default=0),
        quantity=Sum("lines__quantity", default=0),
    ).order_by("-issued_at", "-pk")
    return render(request, "reporting/sales.html", {
        "form": form, "totals": values, "page": Paginator(orders, 25).get_page(request.GET.get("page")),
    })


@login_required
@require_safe
def movements(request):
    if not has_role(request.user, Role.MANAGER, Role.WAREHOUSE):
        raise PermissionDenied
    records = StockMovement.objects.select_related(
        "product", "actor", "receipt_line__receipt__purchase_order", "issue_line__issue__sales_order",
    ).order_by("-created_at", "-pk")
    form = MovementFilter(request.GET)
    if form.is_valid():
        records = form.apply(records, "created_at")
        data = form.cleaned_data
        if value := data["product"]:
            records = records.filter(Q(product__name__icontains=value) | Q(product__sku__icontains=value))
        if value := data["document"]:
            records = records.filter(
                Q(receipt_line__receipt__purchase_order__number__icontains=value)
                | Q(issue_line__issue__sales_order__number__icontains=value),
            )
        if value := data["kind"]:
            records = records.filter(kind=value)
        if value := data["actor"]:
            records = records.filter(actor__username__icontains=value)
    else:
        records = records.none()
    return render(request, "reporting/movements.html", {
        "form": form, "page": Paginator(records, 25).get_page(request.GET.get("page")),
    })


@login_required
@require_safe
def history(request):
    if not has_role(request.user, Role.MANAGER):
        raise PermissionDenied
    records = DomainEvent.objects.select_related("actor", "product", "sales_order", "purchase_order").order_by("-occurred_at", "-pk")
    form = EventFilter(request.GET)
    if form.is_valid():
        records = form.apply(records, "occurred_at")
        if value := form.cleaned_data["document"]:
            records = records.filter(
                Q(sales_order__number__icontains=value) | Q(purchase_order__number__icontains=value) | Q(product__sku__icontains=value),
            )
        if kind := form.cleaned_data["kind"]:
            records = records.filter(event_type=kind)
    else:
        records = records.none()
    page = Paginator(records, 25).get_page(request.GET.get("page"))
    statuses = dict(SalesOrder.Status.choices + PurchaseOrder.Status.choices)
    events = [
        (event, EVENT_LABELS.get(event.event_type, event.event_type),
         statuses.get(event.previous_status, event.previous_status), statuses.get(event.new_status, event.new_status))
        for event in page
    ]
    return render(request, "reporting/history.html", {"form": form, "page": page, "events": events})
