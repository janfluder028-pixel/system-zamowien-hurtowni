\set ON_ERROR_STOP on
\getenv migration_password DB_MIGRATION_PASSWORD
\getenv runtime_password DB_RUNTIME_PASSWORD
\getenv environment APP_ENV

SELECT 'CREATE ROLE warehouse_migrator' WHERE NOT EXISTS
    (SELECT FROM pg_roles WHERE rolname = 'warehouse_migrator') \gexec
SELECT 'CREATE ROLE warehouse_app' WHERE NOT EXISTS
    (SELECT FROM pg_roles WHERE rolname = 'warehouse_app') \gexec

SELECT format(
    'ALTER ROLE warehouse_migrator LOGIN NOSUPERUSER NOCREATEROLE NOREPLICATION NOBYPASSRLS %s PASSWORD %L',
    CASE WHEN :'environment' = 'test' THEN 'CREATEDB' ELSE 'NOCREATEDB' END,
    :'migration_password'
) \gexec
ALTER ROLE warehouse_app LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS
    PASSWORD :'runtime_password';

SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()) \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO warehouse_migrator, warehouse_app', current_database()) \gexec
ALTER SCHEMA public OWNER TO warehouse_migrator;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
