#!/usr/bin/env bash
# Sauvegarde de Mon Airbnb : base PostgreSQL (pg_dump) + justificatifs, dans /apps/mon-airbnb/backups.
# Lancé chaque nuit par cron et avant chaque déploiement (deploy.sh).
#
#   sudo bash deploy/backup.sh [etiquette]
#
# Rétention : 14 jours ; les sauvegardes du 1er du mois sont gardées 12 mois.
# Décision D5 : sauvegardes sur le VPS uniquement. Copie sur le PC : voir docs/exploitation.md.
set -euo pipefail

APP_DIR=/apps/mon-airbnb
DEST="$APP_DIR/backups"
ETIQUETTE="${1:-quotidienne}"
TS="$(date +%F_%H%M%S)"

cd "$APP_DIR"
# Lecture ciblée du .env (jamais « source » : une valeur avec espaces ou chevrons ne doit pas casser le script)
lire_env() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"; }
POSTGRES_USER="$(lire_env POSTGRES_USER)"
POSTGRES_DB="$(lire_env POSTGRES_DB)"
umask 077
mkdir -p "$DEST"

# Résultat inscrit au journal des tâches de l'application (page Santé) ; un échec est notifié au propriétaire.
# Le signalement ne doit jamais faire échouer la sauvegarde elle-même.
signaler() { docker compose exec -T api python -m app.cli signaler-tache sauvegarde "$1" "$2" > /dev/null 2>&1 || true; }
DUMP="db-$TS-$ETIQUETTE.dump"
DOCS="documents-$TS-$ETIQUETTE.tar.gz"
# Écriture dans des fichiers .tmp, renommés seulement une fois contrôlés : un échec ne laisse aucune sauvegarde
# partielle qui ressemblerait à une vraie
nettoyer() { rm -f "$DEST/$DUMP.tmp" "$DEST/$DOCS.tmp"; }
trap 'nettoyer; signaler erreur "échec à la ligne $LINENO (étiquette $ETIQUETTE)"; echo "Sauvegarde échouée (ligne $LINENO)" >&2' ERR

docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$DEST/$DUMP.tmp"
tar -C "$APP_DIR/data" -czf "$DEST/$DOCS.tmp" documents

# Contrôle immédiat : la sauvegarde doit être lisible par pg_restore, l'archive par tar
docker compose exec -T db pg_restore --list < "$DEST/$DUMP.tmp" > /dev/null
tar -tzf "$DEST/$DOCS.tmp" > /dev/null

mv "$DEST/$DUMP.tmp" "$DEST/$DUMP"
mv "$DEST/$DOCS.tmp" "$DEST/$DOCS"
(cd "$DEST" && sha256sum "$DUMP" "$DOCS" > "SHA256SUMS-$TS-$ETIQUETTE")

# Rétention
find "$DEST" -maxdepth 1 -type f -mtime +14 ! -name '*-01_*' -delete
find "$DEST" -maxdepth 1 -type f -mtime +366 -delete

RESUME="$TS-$ETIQUETTE ($(du -sh "$DEST/$DUMP" | cut -f1) base)"
signaler ok "$RESUME"
echo "$(date -Is) sauvegarde OK : $RESUME"
