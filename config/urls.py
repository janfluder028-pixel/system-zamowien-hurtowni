from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from apps.accounts import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("logowanie/", LoginView.as_view(), name="login"),
    path("wylogowanie/", LogoutView.as_view(), name="logout"),
    path("health/", views.health, name="health"),
]
