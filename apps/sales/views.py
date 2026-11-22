from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts.roles import Role, has_role
from apps.audit.labels import SALES_EVENTS
from apps.audit.models import DomainEvent
from apps.sales.allocation import OPEN_STATUSES
from apps.order_forms import LineFormSet
from apps.reporting.forms import DateRangeForm
from apps.sales.forms import DraftForm
from apps.sales.models import SalesOrder
from apps.sales.services import cancel_order, confirm_order, issue_order, require_sales_owner, save_draft
from apps.warehouse.models import GoodsIssue, StockReservation

STATUS = SalesOrder.Status
OPERATIONS = {
    "potwierdz": confirm_order,
    "anuluj": cancel_order,
    "wydaj": issue_order,
}


def visible_orders(user):
    base = SalesOrder.objects.select_related("customer", "author")
    if has_role(user, Role.MANAGER):
        return base
    allowed = Q(pk__in=[])
    if has_role(user, Role.WAREHOUSE):
        allowed |= Q(confirmed_at__isnull=False)
    if has_role(user, Role.SALES):
        allowed |= Q(author=user)
    if not has_role(user, Role.SALES, Role.WAREHOUSE):
        raise PermissionDenied
    return base.filter(allowed)


@login_required
@require_safe
def order_list(request):
    orders = visible_orders(request.user).order_by("-created_at", "-pk")
    dates = DateRangeForm(request.GET)
    orders = dates.apply(orders, "created_at") if dates.is_valid() else orders.none()
    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if search:
        orders = orders.filter(Q(number__icontains=search) | Q(customer__name__icontains=search))
    if status in STATUS.values:
        orders = orders.filter(status=status)
    return render(request, "sales/list.html", {
        "page": Paginator(orders, 25).get_page(request.GET.get("page")),
        "search": search, "status": status, "statuses": STATUS.choices, "dates": dates,
        "can_create": has_role(request.user, Role.SALES),
    })


@login_required
@require_safe
def order_detail(request, pk):
    order = get_object_or_404(visible_orders(request.user), pk=pk)
    may_edit = has_role(request.user) or (has_role(request.user, Role.SALES) and order.author_id == request.user.pk)
    lines = []
    for line in order.lines.select_related("product", "reservation").order_by("product__name", "pk"):
        reservation = getattr(line, "reservation", None)
        reserved = reservation.quantity if reservation and reservation.status == StockReservation.Status.ACTIVE else 0
        lines.append({"line": line, "reserved": reserved, "total": line.quantity * line.unit_price})
    events = DomainEvent.objects.filter(sales_order=order).select_related("actor").order_by("occurred_at", "pk")
    return render(request, "sales/detail.html", {
        "order": order, "issue": getattr(order, "issue", None), "lines": lines, "total": sum(item["total"] for item in lines),
        "events": [(event, SALES_EVENTS.get(event.event_type, event.event_type)) for event in events],
        "can_edit": may_edit and order.status == STATUS.DRAFT,
        "can_cancel": may_edit and order.status in (STATUS.DRAFT, *OPEN_STATUSES),
        "can_issue": has_role(request.user, Role.WAREHOUSE) and order.status == STATUS.READY,
    })


@login_required
@require_http_methods(["GET", "POST"])
def draft(request, pk=None):
    if not has_role(request.user, Role.SALES):
        raise PermissionDenied
    order = get_object_or_404(visible_orders(request.user), pk=pk) if pk is not None else None
    if order is not None:
        require_sales_owner(request.user, order)
        if order.status != STATUS.DRAFT:
            raise PermissionDenied
    data = request.POST if request.method == "POST" else None
    form = DraftForm(data, initial={"customer": order.customer_id} if order else None)
    line_data = list(order.lines.order_by("pk").values("product", "quantity")) if order else []
    rows = LineFormSet(data, initial=line_data, prefix="pozycje")
    if request.method == "POST" and form.is_valid() and rows.is_valid():
        try:
            saved = save_draft(
                request.user, order_id=pk, customer_id=form.cleaned_data["customer"].pk,
                quantities=rows.quantities(),
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Zapisano szkic zamówienia.")
            return redirect("sales-detail", pk=saved.pk)
    return render(request, "sales/draft.html", {"form": form, "rows": rows, "order": order})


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
        messages.success(request, "Zapisano zmianę statusu zamówienia.")
    return redirect("sales-detail", pk=pk)


@login_required
@require_safe
def issue_detail(request, pk):
    order = get_object_or_404(visible_orders(request.user), pk=pk)
    issue = get_object_or_404(GoodsIssue.objects.select_related("created_by"), sales_order=order)
    lines = issue.lines.select_related("order_line__product").order_by("order_line__product__name", "pk")
    return render(request, "sales/issue.html", {"order": order, "issue": issue, "lines": lines})
