#!/usr/bin/env bash
# Enregistre le mot de passe d'application Gmail dans /apps/mon-airbnb/.env (saisie masquée, jamais affiché),
# puis redémarre l'API pour qu'elle le prenne en compte.
#
#   ssh -t root@82.165.153.246 "bash /apps/mon-airbnb/deploy/configurer_mail.sh"
set -euo pipefail
cd /apps/mon-airbnb

read -r -s -p "Mot de passe d'application Gmail (16 lettres, espaces acceptés) : " MOT
echo
MOT="${MOT// /}"
if [ "${#MOT}" -ne 16 ]; then
    echo "Le mot de passe d'application Gmail compte 16 lettres : rien n'a été modifié." >&2
    exit 1
fi
umask 077
grep -v '^SMTP_PASSWORD=' .env > .env.nouveau
echo "SMTP_PASSWORD=$MOT" >> .env.nouveau
mv .env.nouveau .env
chmod 600 .env
docker compose up -d --no-build api > /dev/null 2>&1
echo "Mot de passe enregistré (non affiché). API redémarrée."
