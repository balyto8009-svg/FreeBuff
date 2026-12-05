#!/usr/bin/env bash
# ============================================================
# Migración de la base de datos: PostgreSQL local -> Supabase
#
# Uso:
#   ./scripts/migrar_a_supabase.sh dump
#       Crea backups/local_<fecha>.sql (esquema + datos + secuencias).
#
#   SUPABASE_DB_URL="postgresql://postgres.<ref>:<clave>@aws-0-<region>.pooler.supabase.com:5432/postgres" \
#       ./scripts/migrar_a_supabase.sh restore backups/local_<fecha>.sql
#       Restaura el volcado en el proyecto de Supabase.
#
# Se restaura el volcado COMPLETO (no solo datos) porque combos_combo y
# combos_ordencombo tienen claves foráneas circulares: en un volcado
# completo pg_dump crea las restricciones DESPUÉS de los datos y el orden
# deja de importar.
#
# Antes de restaurar, el esquema `public` de Supabase debe estar vacío
# (un proyecto recién creado lo está). Ver DESPLIEGUE_SUPABASE.md §4.
#
# Requisitos: pg_dump/psql en el PATH y el .env con las credenciales locales.
# ============================================================
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUPS="$RAIZ/backups"

# Lee una clave del .env SIN ejecutarlo: el archivo tiene valores con
# espacios y acentos (p. ej. el nombre de la empresa) que romperían un
# `source`.
leer_env() {
    [ -f "$RAIZ/.env" ] || return 0
    sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$RAIZ/.env" \
        | tail -1 \
        | sed -e 's/\r$//' -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//"
}

# Credenciales del Postgres LOCAL: primero el entorno, luego el .env
DB_NAME="${DB_NAME:-$(leer_env DB_NAME)}"
DB_USER="${DB_USER:-$(leer_env DB_USER)}"
DB_HOST="${DB_HOST:-$(leer_env DB_HOST)}"
DB_PORT="${DB_PORT:-$(leer_env DB_PORT)}"
export PGPASSWORD="${DB_PASSWORD:-$(leer_env DB_PASSWORD)}"

DB_NAME="${DB_NAME:-envios_cuba}"
DB_USER="${DB_USER:-envios_user}"
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"

# PostgreSQL 18 añade "\restrict"/"\unrestrict" al volcado; el psql de
# Supabase (15/17) no los entiende. Se eliminan antes de enviarlo.
limpiar_dump() {
    grep -v -E '^\\(un)?restrict' "$1" || true
}

comando_dump() {
    mkdir -p "$BACKUPS"
    local fecha archivo
    fecha="$(date +%Y%m%d_%H%M)"
    archivo="$BACKUPS/local_$fecha.sql"

    echo "=> Volcando $DB_NAME ($DB_HOST:$DB_PORT) -> $archivo"
    pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
        --no-owner --no-privileges > "$archivo"

    echo
    echo "Listo ($(wc -l < "$archivo") líneas). Restaura con:"
    echo "  SUPABASE_DB_URL='postgresql://postgres.<ref>:<clave>@aws-0-<region>.pooler.supabase.com:5432/postgres' \\"
    echo "    ./scripts/migrar_a_supabase.sh restore $archivo"
}

comando_restore() {
    local archivo="${1:-}"
    if [ -z "$archivo" ] || [ ! -f "$archivo" ]; then
        echo "ERROR: indica el archivo del volcado (ver 'dump')." >&2
        exit 1
    fi
    if [ -z "${SUPABASE_DB_URL:-}" ]; then
        echo "ERROR: exporta SUPABASE_DB_URL con la cadena del POOLER de Supabase." >&2
        exit 1
    fi
    if ! grep -q '^CREATE TABLE public\.' "$archivo"; then
        echo "ERROR: $archivo no parece un volcado completo (sin esquema)." >&2
        echo "       Genera uno con: $0 dump" >&2
        exit 1
    fi

    echo "=> Restaurando $archivo en Supabase"
    echo "   (el esquema public de destino debe estar vacío)"
    limpiar_dump "$archivo" | psql "$SUPABASE_DB_URL" \
        --set ON_ERROR_STOP=1 --single-transaction -q

    echo
    echo "Restauración terminada. Comprueba desde el proyecto:"
    echo "  python manage.py showmigrations --settings=config.settings.production"
    echo "  python manage.py migrate --settings=config.settings.production"
    echo "  (y verifica los conteos de paquetes/clientes, ver DESPLIEGUE_SUPABASE.md §4)"
}

case "${1:-}" in
    dump) comando_dump ;;
    restore) shift; comando_restore "${1:-}" ;;
    *)
        echo "Uso: $0 {dump|restore <volcado.sql>}" >&2
        exit 2
        ;;
esac
