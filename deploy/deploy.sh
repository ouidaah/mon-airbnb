#!/usr/bin/env bash
# Mise à jour de Mon Airbnb sur le VPS : sauvegarde, téléchargement des images construites par la CI,
# redémarrage (les migrations s'appliquent au démarrage de l'API), contrôle de santé.
#
#   sudo bash deploy/deploy.sh
#
# Jamais de compilation sur le VPS (décision D6) : --no-build.
set -euo pipefail

APP_DIR=/apps/mon-airbnb
cd "$APP_DIR"
set -a; . ./.env; set +a

if [ -n "$(docker compose ps -q db 2>/dev/null)" ]; then
    bash deploy/backup.sh avant-deploiement
fi

docker compose pull api web
docker compose up -d --no-build --remove-orphans

for _ in $(seq 1 30); do
    if curl -fsS "http://127.0.0.1:${PORT:-8400}/api/health" > /dev/null 2>&1; then
        curl -fsS "http://127.0.0.1:${PORT:-8400}/api/health"; echo
        echo "Déploiement OK"
        exit 0
    fi
    sleep 2
done
echo "L'application ne répond pas après 60 s : docker compose logs api" >&2
exit 1
