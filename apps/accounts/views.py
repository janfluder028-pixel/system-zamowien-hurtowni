from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.forms import AccountForm
from apps.accounts.roles import Role, has_role
from apps.purchasing.queries import OPEN_PURCHASES, shortages
from apps.purchasing.models import PurchaseOrder
from apps.sales.models import SalesOrder

User = get_user_model()


@login_required
@require_safe
def dashboard(request):
    user = request.user
    metrics = []
    if has_role(user, Role.SALES, Role.MANAGER):
        waiting = SalesOrder.objects.filter(status=SalesOrder.Status.WAITING)
        if not has_role(user, Role.MANAGER):
            waiting = waiting.filter(author=user)
        metrics.append(("Sprzedaż oczekująca na towar", waiting.count(), "sales-list"))
    if has_role(user, Role.PURCHASING, Role.MANAGER):
        metrics.append(("Produkty do zamówienia", shortages().filter(is_active=True, suggested__gt=0).count(), "shortages"))
    if has_role(user, Role.WAREHOUSE, Role.MANAGER):
        ready = SalesOrder.objects.filter(status=SalesOrder.Status.READY)
        metrics.append(("Zamówienia gotowe do wydania", ready.count(), "sales-list"))
        incoming = PurchaseOrder.objects.filter(status__in=OPEN_PURCHASES)
        metrics.append(("Otwarte zamówienia u dostawców", incoming.count(), "purchase-list"))
    return render(request, "dashboard.html", {"metrics": metrics})


@login_required
@require_safe
def account_list(request):
    if not has_role(request.user):
        raise PermissionDenied
    accounts = User.objects.prefetch_related("groups").order_by("username", "pk")
    search = request.GET.get("q", "").strip()
    if search:
        accounts = accounts.filter(Q(username__icontains=search) | Q(email__icontains=search))
    return render(request, "accounts/list.html", {
        "page": Paginator(accounts, 25).get_page(request.GET.get("page")), "search": search,
    })


@login_required
@require_http_methods(["GET", "POST"])
def account_edit(request, pk=None):
    if not has_role(request.user):
        raise PermissionDenied
    if request.method == "GET":
        account = get_object_or_404(User, pk=pk, is_superuser=False) if pk is not None else None
        return render(request, "accounts/edit.html", {
            "form": AccountForm(instance=account, actor=request.user), "editing": pk is not None,
        })

    with transaction.atomic():
        ids = {request.user.pk} if pk is None else {request.user.pk, pk}
        locked = {account.pk: account for account in User.objects.select_for_update().filter(pk__in=ids).order_by("pk")}
        actor = locked.get(request.user.pk)
        if actor is None or not actor.is_active or not has_role(actor):
            raise PermissionDenied
        account = locked.get(pk)
        if pk is not None and (account is None or account.is_superuser):
            raise PermissionDenied
        form = AccountForm(request.POST, instance=account, actor=actor)
        if form.is_valid():
            try:
                with transaction.atomic():
                    saved = form.save()
            except IntegrityError as error:
                if getattr(getattr(error.__cause__, "diag", None), "constraint_name", None) != "auth_user_username_key":
                    raise
                form.add_error("username", "Ten login jest już zajęty.")
            else:
                if saved.pk == actor.pk and form.cleaned_data.get("password"):
                    update_session_auth_hash(request, saved)
                messages.success(request, "Zapisano konto.")
                return redirect("accounts")
    return render(request, "accounts/edit.html", {"form": form, "editing": pk is not None})


@require_safe
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
