#!/bin/sh
set -eu

mode=${1:?missing environment}
action=${2:?missing action}
project=test-warehouse-$$
settings=".env.warehouse-$mode-$$"
if [ "$mode" = demo ]; then
    project=${WAREHOUSE_DEMO_PROJECT:-system-zamowien-hurtowni}
    settings=${WAREHOUSE_DEMO_ENV:-.env.warehouse-demo}
fi

compose() {
    case "$mode" in
        e2e) set -- -f compose.yaml -f compose.e2e.yaml "$@" ;;
        test) set -- -f compose.yaml "$@" ;;
    esac
    docker compose --project-name "$project" --env-file "$settings" "$@"
}

create_settings() {
    if [ -f "$settings" ]; then
        return
    fi

    temporary=$(mktemp "${settings}.XXXXXX")
    if ! docker run --rm python:3.13.9-slim-bookworm python -c '
from secrets import token_hex

for name in (
    "POSTGRES_PASSWORD", "DB_MIGRATION_PASSWORD", "DB_RUNTIME_PASSWORD",
    "DJANGO_SECRET_KEY", "DEMO_PASSWORD_ADMIN", "DEMO_PASSWORD_SALES",
    "DEMO_PASSWORD_WAREHOUSE", "DEMO_PASSWORD_PURCHASING", "DEMO_PASSWORD_MANAGER",
):
    print(f"{name}={token_hex(32)}")
' > "$temporary"; then
        rm -f "$temporary"
        return 1
    fi
    if ! ln "$temporary" "$settings" && [ ! -f "$settings" ]; then
        rm -f "$temporary"
        return 1
    fi
    rm -f "$temporary"
}

bootstrap() {
    compose up -d --wait db
    compose exec -T db psql -X -U postgres -d warehouse -f /bootstrap/roles.sql
    compose run --rm --no-deps migrate
    compose run --rm --no-deps migrate python manage.py setup_roles
    compose exec -T db sh -ec '
        PGPASSWORD="$DB_MIGRATION_PASSWORD" psql -X -h 127.0.0.1 -U warehouse_migrator \
            -d warehouse --set ON_ERROR_STOP=on --single-transaction -f /bootstrap/grants.sql
    '
}

trap_cleanup() {
    trap 'cleanup' EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
}

cleanup() {
    status=$?
    trap - EXIT
    if [ -f "$settings" ]; then
        compose down --volumes --remove-orphans || status=1
        unlink "$settings"
    fi
    exit "$status"
}

export APP_ENV="$mode"
case "$action" in
    start)
        create_settings
        compose build app migrate seed
        bootstrap
        compose run --rm --no-deps seed
        compose up -d --wait app
        bindings=$(compose ps --format '{{.Ports}}' app)
        printf '\nPorty HTTP: %s\n' "$bindings"
        printf 'Loginy: demo-admin, demo-handel, demo-magazyn, demo-zakupy, demo-kierownik\n'
        printf 'Hasła zapisano w lokalnym pliku %s (zmienne DEMO_PASSWORD_*).\n' "$settings"
        ;;
    stop)
        if [ -f "$settings" ]; then
            compose down
        fi
        ;;
    test)
        trap_cleanup
        create_settings
        compose build migrate
        bootstrap
        compose run --rm --no-deps migrate python manage.py makemigrations --check --dry-run
        compose run --rm --no-deps migrate python manage.py test --noinput
        ;;
    e2e)
        export APP_ENV=test E2E_UID="$(id -u)" E2E_GID="$(id -g)"
        trap_cleanup
        mkdir -p artifacts/e2e
        create_settings
        compose build app migrate seed browser
        bootstrap
        compose run --rm --no-deps seed
        compose up -d --wait app
        compose run --rm --no-deps browser
        ;;
    *)
        printf 'Nieznana operacja: %s\n' "$action" >&2
        exit 2
        ;;
esac
