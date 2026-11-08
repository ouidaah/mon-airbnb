# 0. État des lieux technique

> Inspection réalisée le 21/10/2026, **en lecture seule** (aucune modification sur le VPS ni sur le poste).

## 0.1 Poste de développement (Windows 10 Pro)

| Élément | Constat | Conséquence |
|---|---|---|
| Git | 2.52 | OK |
| Node.js | 24.17 | OK pour React/Vite/Vitest |
| Python | 3.13 | OK pour FastAPI/pytest en local |
| Docker | **absent** | Les tests PostgreSQL ne peuvent pas tourner localement en l'état (voir décision D7) |
| SSH | clé ed25519 vers `root@82.165.153.246` | Accès VPS opérationnel |
| Dépôt existant « Mon Airbnb » | **aucun** | Projet à créer |
| Exports Airbnb / rapports de conciergerie | **aucun fichier trouvé** | Bloquant pour le Sprint 4 : il faudra des fichiers exemples réels |
| `Bureau\Dossier Location` | Diagnostics (amiante, DPE, surface), taxe foncière, mandat de gestion 2022, RIB, pièces d'identité | Semble concerner **un autre bien, situé en France**. Non ouvert (données personnelles). À confirmer (question Q2) |

## 0.2 VPS (82.165.153.246)

| Élément | Constat |
|---|---|
| OS | Ubuntu 24.04.3 LTS, noyau 6.8, en service depuis 248 jours |
| Ressources | 4 vCPU, **3,8 Go RAM (2,3 Go disponibles), aucun swap**, 102 Go libres sur 116 Go |
| Docker | 29.8.1, Compose v5.5.1 |
| Reverse proxy | **Nginx de l'hôte** (ports 80/443) + **Certbot** (Let's Encrypt), un vhost par application |
| Domaines | Sous-domaines `*.duckdns.org` (gratuits) + `agridev-solutions.work` |
| Pare-feu | UFW actif : 22, 80, 443 et 3000 (« temporaire ») |
| Base de données | Aucun PostgreSQL en service. Les applications existantes utilisent SQLite |
| Sauvegardes | Cron 03h00 pour les sites `basket` : copies SQLite **dans un dossier du même disque** |

### Applications déjà en service (à ne pas perturber)

| Projet Compose | Emplacement | Port |
|---|---|---|
| basket-u13f / basket-u15f2 | `/apps/basket/...` | 127.0.0.1:8300 / 8301 |
| ferme-bio-amoussou (app + worker) | `/apps/clients/ferme-bio-amoussou` | **0.0.0.0:8100** |
| uvicorn hors Docker | ? | 127.0.0.1:8000, 8001 |
| sqlite_web | ? | 127.0.0.1:8088 |
| node (optimiseur-aliment) | `/apps/optimiseur-aliment` | *:3000 |

### Conventions observées (à reprendre)

- Un dossier par projet sous `/apps/<projet>`, avec `docker-compose.yml`, `.env` en `chmod 600` et `.env.example` versionné.
- Conteneurs publiés **uniquement sur `127.0.0.1:<port>`**. Le Nginx de l'hôte fait le proxy et gère le HTTPS.
- Le vhost Nginx est généré par un script `deploy/setup_vps.sh`, puis Certbot y ajoute le HTTPS. *(Convention des autres projets du VPS ; Mon Airbnb fournit directement `deploy/nginx-vhost.conf`, voir [04-architecture.md](04-architecture.md) §4.8.)*
- Déploiement via GitHub Actions (dépôts dans l'organisation `agridevsolutionsgroup`).
- Commentaires et documentation en français.

## 0.3 Points d'attention relevés sur le VPS

Ils concernent des applications existantes. **Je ne les corrige pas**, je les signale simplement.

1. **Le port 8100 (ferme-bio-amoussou) est exposé sur Internet malgré UFW.** Docker écrit ses propres règles iptables, qui passent avant UFW. Ce service est donc joignable en HTTP direct, sans TLS. Mon Airbnb ne publiera que sur `127.0.0.1`.
2. **Aucun swap avec 3,8 Go de RAM.** Une compilation du frontend (Vite) sur le VPS, ajoutée à PostgreSQL et aux 6 applications, peut déclencher l'OOM-killer, qui tue alors un processus au hasard. Recommandation : construire les images dans GitHub Actions, ou ajouter 2 Go de swap (opération système : validation requise).
3. **Les sauvegardes restent sur le même disque.** Si le VPS est perdu, les données et leurs sauvegardes disparaissent ensemble. Pour Mon Airbnb, il faut une copie **hors du VPS** (décision D5).
4. Connexion SSH en `root` par clé. C'est acceptable, mais `PasswordAuthentication no` reste à vérifier.
5. Le conteneur `ferme-bio-amoussou-worker-1` est *unhealthy*.
6. Le port 3000 est ouvert « temporairement » depuis plusieurs mois.

## 0.4 Ressources disponibles pour Mon Airbnb

| Ressource | Estimation | Statut |
|---|---|---|
| PostgreSQL 16 (1 utilisateur) | 80 à 150 Mo RAM | OK |
| API FastAPI (2 workers) | 150 à 250 Mo | OK |
| Frontend statique (Nginx/Caddy) | environ 20 Mo | OK |
| OCR Tesseract (Sprint 5, ponctuel) | 200 à 400 Mo pendant un traitement | OK si traitement séquentiel |
| Disque (base + justificatifs) | < 5 Go sur plusieurs années | OK |

Port proposé : **127.0.0.1:8400** (libre). Emplacement : **`/apps/mon-airbnb`**.
