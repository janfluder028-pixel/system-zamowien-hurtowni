from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_safe

from apps.accounts.roles import Role, has_role


@login_required
@require_safe
def dashboard(request):
    user = request.user
    return render(request, "dashboard.html", {
        "purchases": has_role(user, Role.PURCHASING, Role.WAREHOUSE, Role.MANAGER),
        "shortages": has_role(user, Role.PURCHASING, Role.MANAGER),
        "sales": has_role(user, Role.SALES, Role.WAREHOUSE, Role.MANAGER),
        "customers": has_role(user, Role.SALES, Role.MANAGER),
        "suppliers": has_role(user, Role.PURCHASING, Role.MANAGER),
        "products": has_role(user, Role.SALES, Role.WAREHOUSE, Role.PURCHASING, Role.MANAGER),
    })


@require_safe
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
