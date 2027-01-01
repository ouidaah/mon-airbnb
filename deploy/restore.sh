#!/usr/bin/env bash
# Restauration de Mon Airbnb.
#
#   sudo bash deploy/restore.sh verifier <horodatage> [--tolerer]
#                                                        restaure dans une base TEMPORAIRE et compare, table par table,
#                                                        le nombre de lignes ET le contenu avec la base en service.
#                                                        Un écart = échec (code 1). --tolerer : pour une sauvegarde plus
#                                                        ancienne, accepte seulement les tables qui ont gagné des lignes
#                                                        depuis (saisies postérieures) ; tout le reste échoue.
#   sudo bash deploy/restore.sh appliquer <horodatage>  remplace la base et les justificatifs en service
#                                                        (une sauvegarde de l'état actuel est faite avant)
#
# <horodatage> : partie commune des fichiers, ex. 2026-10-22_031500-quotidienne
set -euo pipefail

APP_DIR=/apps/mon-airbnb
MODE="${1:?mode : verifier ou appliquer}"
TS="${2:?horodatage de la sauvegarde (voir ls $APP_DIR/backups)}"
TOLERER=0; [ "${3:-}" = "--tolerer" ] && TOLERER=1
DUMP="$APP_DIR/backups/db-$TS.dump"
DOCS="$APP_DIR/backups/documents-$TS.tar.gz"

cd "$APP_DIR"
# Lecture ciblée du .env (jamais « source » : une valeur avec espaces ou chevrons ne doit pas casser le script)
lire_env() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"; }
POSTGRES_USER="$(lire_env POSTGRES_USER)"
POSTGRES_DB="$(lire_env POSTGRES_DB)"
(cd backups && sha256sum --check --quiet "SHA256SUMS-$TS") || { echo "Empreintes invalides : sauvegarde corrompue" >&2; exit 1; }

psql_db() { docker compose exec -T db psql -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 -At "$@"; }
# « table nombre_de_lignes empreinte_du_contenu », une ligne par table : le contenu compte, pas seulement le nombre de lignes
empreintes() {
    psql_db -d "$1" <<'SQL'
SELECT table_name || ' ' || (xpath('/row/c/text()', x))[1]::text || ' ' || (xpath('/row/h/text()', x))[1]::text
FROM (SELECT table_name,
             query_to_xml(format('SELECT count(*) AS c, md5(coalesce(string_agg(t::text, ''|'' ORDER BY t::text), '''')) AS h FROM %I t',
                                 table_name), false, true, '') AS x
      FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE') q
ORDER BY table_name;
SQL
}

# Compare la sauvegarde restaurée ($1) à la base en service ($2). Résultat : ECART=1 au moindre écart ; GRAVE=1 si l'écart
# n'est pas explicable par des saisies postérieures (table manquante, ou sauvegarde contenant PLUS de lignes).
comparer() {
    local t c h
    declare -A RC RH LC LH
    while read -r t c h; do [ -n "$t" ] && { RC[$t]=$c; RH[$t]=$h; }; done <<< "$1"
    while read -r t c h; do [ -n "$t" ] && { LC[$t]=$c; LH[$t]=$h; }; done <<< "$2"
    ECART=0; GRAVE=0
    while read -r t; do
        if [ -z "${RC[$t]+x}" ] || [ -z "${LC[$t]+x}" ]; then
            echo "  $t : table absente d'un côté"; ECART=1; GRAVE=1; continue
        fi
        if [ "${RC[$t]}" != "${LC[$t]}" ] || [ "${RH[$t]}" != "${LH[$t]}" ]; then
            ECART=1
            echo "  $t : sauvegarde ${RC[$t]} lignes, base en service ${LC[$t]} lignes"
            [ "${RC[$t]}" -le "${LC[$t]}" ] || GRAVE=1
        fi
    done < <(printf '%s\n' "${!RC[@]}" "${!LC[@]}" | sort -u)
    NB_TABLES="${#LC[@]}"
}

case "$MODE" in
  verifier)
    trap 'psql_db -d postgres -c "DROP DATABASE IF EXISTS restauration_test" > /dev/null 2>&1 || true' EXIT
    psql_db -d postgres -c "DROP DATABASE IF EXISTS restauration_test" -c "CREATE DATABASE restauration_test"
    docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d restauration_test --no-owner --exit-on-error < "$DUMP"
    tar -tzf "$DOCS" > /dev/null
    restauree="$(empreintes restauration_test)"; en_service="$(empreintes "$POSTGRES_DB")"
    [ -n "$restauree" ] && [ -n "$en_service" ] || { echo "ÉCHEC : comparaison impossible (aucune table lue)" >&2; exit 1; }
    comparer "$restauree" "$en_service"
    if [ "$ECART" = 0 ]; then
        echo "SAUVEGARDE VÉRIFIÉE : $NB_TABLES tables, nombre de lignes et contenu identiques à la base en service"
    elif [ "$TOLERER" = 1 ] && [ "$GRAVE" = 0 ]; then
        echo "SAUVEGARDE VÉRIFIÉE (avec --tolerer) : seules des données saisies après la sauvegarde diffèrent"
    else
        echo "ÉCHEC DE LA VÉRIFICATION : la sauvegarde ne correspond pas à la base en service (tables ci-dessus)." >&2
        [ "$TOLERER" = 1 ] || echo "Si des données ont été saisies depuis la sauvegarde, relancer avec --tolerer." >&2
        exit 1
    fi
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
