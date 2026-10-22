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
set -a; . ./.env; set +a
umask 077
mkdir -p "$DEST"

docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$DEST/db-$TS-$ETIQUETTE.dump"
tar -C "$APP_DIR/data" -czf "$DEST/documents-$TS-$ETIQUETTE.tar.gz" documents
(cd "$DEST" && sha256sum "db-$TS-$ETIQUETTE.dump" "documents-$TS-$ETIQUETTE.tar.gz" > "SHA256SUMS-$TS-$ETIQUETTE")

# Contrôle immédiat : la sauvegarde doit être lisible par pg_restore
docker compose exec -T db pg_restore --list < "$DEST/db-$TS-$ETIQUETTE.dump" > /dev/null

# Rétention
find "$DEST" -maxdepth 1 -type f -mtime +14 ! -name '*-01_*' -delete
find "$DEST" -maxdepth 1 -type f -mtime +366 -delete

echo "$(date -Is) sauvegarde OK : $TS-$ETIQUETTE ($(du -sh "$DEST/db-$TS-$ETIQUETTE.dump" | cut -f1) base)"
