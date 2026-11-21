from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("warehouse", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            INSERT INTO warehouse_productstock (product_id)
            SELECT id FROM catalog_product
            ON CONFLICT (product_id) DO NOTHING;

            CREATE FUNCTION public.create_product_stock() RETURNS trigger
            LANGUAGE plpgsql SET search_path = pg_catalog AS $$
            BEGIN
                INSERT INTO public.warehouse_productstock (product_id) VALUES (NEW.id);
                RETURN NEW;
            END;
            $$;

            CREATE TRIGGER product_stock_on_insert
            AFTER INSERT ON catalog_product
            FOR EACH ROW EXECUTE FUNCTION public.create_product_stock();
            """,
            """
            DROP TRIGGER product_stock_on_insert ON catalog_product;
            DROP FUNCTION public.create_product_stock();
            """,
        ),
    ]
