REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO warehouse_app;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM warehouse_app;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM warehouse_app;

GRANT SELECT ON auth_group, auth_permission, auth_group_permissions, auth_user_user_permissions, django_content_type TO warehouse_app;
GRANT SELECT, INSERT, UPDATE ON auth_user TO warehouse_app;
GRANT SELECT, INSERT, DELETE ON auth_user_groups TO warehouse_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON django_session TO warehouse_app;

GRANT SELECT, INSERT, UPDATE ON catalog_customer, catalog_supplier, catalog_product,
    sales_salesorder, purchasing_purchaseorder, warehouse_productstock, warehouse_stockreservation
TO warehouse_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON sales_salesorderline, purchasing_purchaseorderline TO warehouse_app;
GRANT SELECT, INSERT ON warehouse_goodsreceipt, warehouse_goodsreceiptline, warehouse_goodsissue,
    warehouse_goodsissueline, warehouse_receiptoperation, audit_domainevent, warehouse_stockmovement
TO warehouse_app;

GRANT USAGE ON SEQUENCE auth_user_id_seq, auth_user_groups_id_seq, catalog_customer_id_seq,
    catalog_supplier_id_seq, catalog_product_id_seq, sales_salesorder_id_seq, sales_number_seq,
    sales_salesorderline_id_seq, purchasing_purchaseorder_id_seq, purchase_number_seq,
    purchasing_purchaseorderline_id_seq, warehouse_productstock_id_seq, warehouse_stockreservation_id_seq,
    warehouse_goodsreceipt_id_seq, warehouse_goodsreceiptline_id_seq, warehouse_goodsissue_id_seq,
    warehouse_goodsissueline_id_seq, warehouse_receiptoperation_id_seq, audit_domainevent_id_seq,
    warehouse_stockmovement_id_seq
TO warehouse_app;
