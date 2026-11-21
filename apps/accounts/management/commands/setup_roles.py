from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand

from apps.accounts.roles import Role


class Command(BaseCommand):
    help = "Create the application groups required for role-based access."

    def handle(self, *args, **options):
        for role in Role:
            Group.objects.get_or_create(name=role.value)
