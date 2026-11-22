from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts.roles import Role, has_role
from apps.audit.labels import PURCHASE_EVENTS
from apps.audit.models import DomainEvent
from apps.order_forms import LineFormSet
from apps.reporting.forms import DateRangeForm
from apps.order_lines import MAX_QUANTITY
from apps.purchasing.forms import PurchaseDraftForm, ReceiptForm
from apps.purchasing.models import PurchaseOrder
from apps.purchasing.queries import OPEN_PURCHASES, shortages, with_received_quantity
from apps.purchasing.services import cancel_purchase, place_purchase, receive_purchase, save_purchase_draft
from apps.warehouse.models import GoodsReceipt

STATUS = PurchaseOrder.Status
OPERATIONS = {"zamow": place_purchase, "anuluj": cancel_purchase}


def visible_orders(user):
    orders = PurchaseOrder.objects.select_related("supplier", "author")
    if has_role(user, Role.PURCHASING, Role.MANAGER):
        return orders
    if has_role(user, Role.WAREHOUSE):
        return orders.filter(ordered_at__isnull=False)
    raise PermissionDenied


@login_required
@require_safe
def shortage_list(request):
    if not has_role(request.user, Role.PURCHASING, Role.MANAGER):
        raise PermissionDenied
    search = request.GET.get("q", "").strip()
    products = shortages().order_by("name", "pk")
    if search:
        products = products.filter(Q(sku__icontains=search) | Q(name__icontains=search))
    return render(request, "purchasing/shortages.html", {
        "page": Paginator(products, 25).get_page(request.GET.get("page")),
        "search": search, "can_create": has_role(request.user, Role.PURCHASING),
    })


@login_required
@require_safe
def order_list(request):
    orders = visible_orders(request.user).order_by("-created_at", "-pk")
    dates = DateRangeForm(request.GET)
    orders = dates.apply(orders, "created_at") if dates.is_valid() else orders.none()
    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if search:
        orders = orders.filter(Q(number__icontains=search) | Q(supplier__name__icontains=search))
    if status in STATUS.values:
        orders = orders.filter(status=status)
    return render(request, "purchasing/list.html", {
        "page": Paginator(orders, 25).get_page(request.GET.get("page")),
        "search": search, "status": status, "statuses": STATUS.choices, "dates": dates,
        "can_create": has_role(request.user, Role.PURCHASING),
    })


@login_required
@require_safe
def order_detail(request, pk):
    order = get_object_or_404(visible_orders(request.user), pk=pk)
    lines = with_received_quantity(order.lines.select_related("product")).order_by("product__name", "pk")
    events = DomainEvent.objects.filter(purchase_order=order).select_related("actor").order_by("occurred_at", "pk")
    return render(request, "purchasing/detail.html", {
        "order": order,
        "lines": [(line, line.quantity - line.received_quantity, line.quantity * line.unit_price) for line in lines],
        "total": sum(line.quantity * line.unit_price for line in lines),
        "events": [(event, PURCHASE_EVENTS.get(event.event_type, event.event_type)) for event in events],
        "receipts": order.receipts.select_related("created_by").order_by("created_at", "pk"),
        "can_edit": has_role(request.user, Role.PURCHASING) and order.status == STATUS.DRAFT,
        "can_receive": has_role(request.user, Role.WAREHOUSE) and order.status in OPEN_PURCHASES,
    })


def initial_lines(request, order):
    if order is not None:
        return list(order.lines.order_by("pk").values("product", "quantity"))
    selected = [
        int(value) for value in request.GET.getlist("produkt")
        if value.isascii() and value.isdecimal() and len(value) <= 18
    ][:25]
    return [
        {"product": product.pk, "quantity": min(product.suggested, MAX_QUANTITY)}
        for product in shortages().filter(pk__in=selected, is_active=True, suggested__gt=0).order_by("name", "pk")
    ]


@login_required
@require_http_methods(["GET", "POST"])
def draft(request, pk=None):
    if not has_role(request.user, Role.PURCHASING):
        raise PermissionDenied
    order = get_object_or_404(visible_orders(request.user), pk=pk) if pk is not None else None
    if order is not None and order.status != STATUS.DRAFT:
        raise PermissionDenied
    data = request.POST if request.method == "POST" else None
    form = PurchaseDraftForm(data, initial={"supplier": order.supplier_id} if order else None)
    rows = LineFormSet(data, initial=initial_lines(request, order), prefix="pozycje")
    if request.method == "POST" and form.is_valid() and rows.is_valid():
        try:
            saved = save_purchase_draft(
                request.user, order_id=pk, supplier_id=form.cleaned_data["supplier"].pk,
                quantities=rows.quantities(),
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Zapisano szkic zakupu.")
            return redirect("purchase-detail", pk=saved.pk)
    return render(request, "purchasing/draft.html", {"form": form, "rows": rows, "order": order})


@login_required
@require_POST
def order_action(request, pk, action):
    if action not in OPERATIONS:
        raise Http404
    get_object_or_404(visible_orders(request.user), pk=pk)
    try:
        OPERATIONS[action](request.user, pk)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(request, "Zapisano zmianę statusu zakupu.")
    return redirect("purchase-detail", pk=pk)


@login_required
@require_http_methods(["GET", "POST"])
def receive(request, pk):
    if not has_role(request.user, Role.WAREHOUSE):
        raise PermissionDenied
    order = get_object_or_404(visible_orders(request.user), pk=pk)
    if request.method == "GET" and order.status not in OPEN_PURCHASES:
        raise Http404
    lines = list(with_received_quantity(order.lines.select_related("product")).order_by("product__name", "pk"))
    data = request.POST if request.method == "POST" else None
    form = ReceiptForm(lines, data)
    if request.method == "POST" and form.is_valid():
        try:
            receipt = receive_purchase(
                request.user, pk, quantities=form.quantities(), operation_key=form.cleaned_data["operation_key"],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Przyjęcie zapisane.")
            return redirect("receipt-detail", pk=pk, receipt_id=receipt.pk)
    return render(request, "purchasing/receive.html", {"order": order, "form": form})


@login_required
@require_safe
def receipt_detail(request, pk, receipt_id):
    order = get_object_or_404(visible_orders(request.user), pk=pk)
    receipt = get_object_or_404(GoodsReceipt.objects.select_related("created_by"), pk=receipt_id, purchase_order=order)
    lines = receipt.lines.select_related("order_line__product").order_by("order_line__product__name", "pk")
    return render(request, "purchasing/receipt.html", {"order": order, "receipt": receipt, "lines": lines})
