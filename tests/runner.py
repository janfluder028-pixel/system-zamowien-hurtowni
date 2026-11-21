from pathlib import Path

from django.db import connection
from psycopg import sql
from django.test.runner import DiscoverRunner


class WarehouseTestRunner(DiscoverRunner):
    def setup_databases(self, **kwargs):
        databases = super().setup_databases(**kwargs)
        try:
            grants = Path(__file__).resolve().parents[1] / "scripts" / "grants.sql"
            with connection.cursor() as cursor:
                database = sql.Identifier(connection.settings_dict["NAME"])
                cursor.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(database))
                cursor.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO warehouse_app").format(database))
                cursor.execute(grants.read_text())
        except Exception:
            self.teardown_databases(databases)
            raise
        return databases
