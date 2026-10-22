#!/usr/bin/env bash
# Restauration de Mon Airbnb.
#
#   sudo bash deploy/restore.sh verifier <horodatage>   restaure dans une base TEMPORAIRE et compare
#                                                        le nombre de lignes avec la base en service
#   sudo bash deploy/restore.sh appliquer <horodatage>  remplace la base et les justificatifs en service
#                                                        (une sauvegarde de l'état actuel est faite avant)
#
# <horodatage> : partie commune des fichiers, ex. 2026-10-22_031500-quotidienne
set -euo pipefail

APP_DIR=/apps/mon-airbnb
MODE="${1:?mode : verifier ou appliquer}"
TS="${2:?horodatage de la sauvegarde (voir ls $APP_DIR/backups)}"
DUMP="$APP_DIR/backups/db-$TS.dump"
DOCS="$APP_DIR/backups/documents-$TS.tar.gz"

cd "$APP_DIR"
# Lecture ciblée du .env (jamais « source » : une valeur avec espaces ou chevrons ne doit pas casser le script)
lire_env() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"; }
POSTGRES_USER="$(lire_env POSTGRES_USER)"
POSTGRES_DB="$(lire_env POSTGRES_DB)"
(cd backups && sha256sum --check --quiet "SHA256SUMS-$TS") || { echo "Empreintes invalides : sauvegarde corrompue" >&2; exit 1; }

psql_db() { docker compose exec -T db psql -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 -At "$@"; }
comptes() {
    psql_db -d "$1" -c "SELECT string_agg(format('%s=%s', table_name,
        (xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I', table_name), false, true, '')))[1]::text),
        ' ' ORDER BY table_name) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
}

case "$MODE" in
  verifier)
    psql_db -d postgres -c "DROP DATABASE IF EXISTS restauration_test" -c "CREATE DATABASE restauration_test"
    docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d restauration_test --no-owner --exit-on-error < "$DUMP"
    restauree="$(comptes restauration_test)"; en_service="$(comptes "$POSTGRES_DB")"
    psql_db -d postgres -c "DROP DATABASE restauration_test"
    tar -tzf "$DOCS" > /dev/null
    echo "Restaurée  : $restauree"
    echo "En service : $en_service"
    [ "$restauree" = "$en_service" ] && echo "RESTAURATION VÉRIFIÉE : contenu identique" \
        || echo "Différences constatées (normal si des données ont été saisies depuis la sauvegarde)"
    ;;
  appliquer)
    bash deploy/backup.sh avant-restauration
    docker compose stop api
    psql_db -d postgres -c "DROP DATABASE \"$POSTGRES_DB\" WITH (FORCE)" -c "CREATE DATABASE \"$POSTGRES_DB\""
    docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error < "$DUMP"
    mv data/documents "data/documents.avant-restauration-$(date +%F_%H%M%S)"
    tar -C data -xzf "$DOCS" && chown -R 1000:1000 data/documents
    docker compose up -d --no-build api
    echo "Restauration appliquée depuis $TS"
    ;;
  *) echo "Mode inconnu : $MODE" >&2; exit 1 ;;
esac
