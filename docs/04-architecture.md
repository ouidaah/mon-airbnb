# 4. Architecture proposée

## 4.1 Schéma

```
iPhone / PC ──HTTPS──▶ Nginx de l'hôte (existant, Certbot)
                         │  vhost mon-airbnb, limit_req sur /api/auth/login
                         ▼ 127.0.0.1:8400
              ┌──────────── docker compose « mon-airbnb » ─────────────┐
              │  web  : Caddy → fichiers React compilés + /api → api   │
              │  api  : FastAPI (uvicorn) ── réseau interne ──▶ db     │
              │  db   : PostgreSQL 16 (aucun port publié)              │
              └────────────────────────────────────────────────────────┘
   Volumes : /apps/mon-airbnb/data/pg  (base)
             /apps/mon-airbnb/data/documents  (justificatifs, hors web)
             /apps/mon-airbnb/backups  → copie chiffrée hors du VPS
```

Trois conteneurs : c'est le minimum utile. Pas de Redis ni de Celery : les tâches longues (OCR, contrôles) passent par une table de tâches dans PostgreSQL, traitée par l'API, ce qui suffit pour un seul utilisateur.

## 4.2 Choix structurants

| Sujet | Choix | Pourquoi | Alternative écartée |
|---|---|---|---|
| Reverse proxy | **Nginx existant + Certbot** | Convention du VPS, déjà en production | Traefik/Caddy en frontal : remplacerait l'existant |
| Front dans Docker | Caddy (comme `basket`) | Convention existante, image légère | — |
| ORM | SQLAlchemy 2 + Alembic | Standard, requêtes paramétrées (pas d'injection SQL) | SQL brut |
| Validation | Pydantic v2, `Decimal` strict | Refuse les `float` à l'entrée de l'API | — |
| Pilote PostgreSQL | psycopg 3 | Maintenu, `NUMERIC` → `Decimal` natif | asyncpg (gain inutile ici) |
| Frontend | React 18 + TypeScript + Vite, React Router, TanStack Query | Demandé, typé, cache de requêtes simple | — |
| UI | Tailwind CSS + composants maison | Léger et responsive, sans dépendance lourde | MUI (lourd) |
| Graphiques | Recharts | Simple, adapté à React | Chart.js |
| Montants côté navigateur | Chaînes décimales venant de l'API, aucun calcul en JS | Évite les erreurs de flottants | — |
| PDF | WeasyPrint (HTML → PDF) | Gabarit HTML partagé avec l'écran, bon rendu du français | ReportLab |
| Excel | openpyxl | Standard | — |
| OCR | pdfplumber + Tesseract (fra) | Gratuit, local, aucune donnée envoyée à un tiers | API payante (option ultérieure) |
| Tests | pytest (+ base PostgreSQL de test), Vitest + Testing Library, Playwright (parcours clés au Sprint 6) | Demandé | — |
| PWA | manifest + icône (pas de mode hors ligne) | « Ajouter à l'écran d'accueil » sur iPhone | App native |

## 4.3 Arborescence du dépôt

```
mon-airbnb/
├── backend/   app/{api,core,models,schemas,services,importers,ocr,reports,cli}  tests/  alembic/
├── frontend/  src/{pages,components,api,lib}  tests/
├── deploy/    nginx-vhost.conf.template  setup_vps.sh  backup.sh  restore.sh  Caddyfile
├── docs/      (ces documents + ADR + procédures)
├── docker-compose.yml   docker-compose.dev.yml   .env.example
└── .github/workflows/   ci.yml  deploy.yml
```

## 4.4 Sécurité

| Menace | Mesure |
|---|---|
| Vol de mot de passe ou force brute | Argon2id ; 5 échecs → blocage progressif (1, 5 puis 15 min) par compte et par IP ; `limit_req` Nginx ; TOTP en option |
| Vol de session | Jeton aléatoire de 256 bits, seule son empreinte est stockée ; cookie `__Host-session` HttpOnly, Secure, SameSite=Strict ; rotation à la connexion ; expiration par inactivité |
| CSRF | SameSite=Strict **et** jeton CSRF en en-tête `X-CSRF-Token` sur toute requête modifiante (double protection) |
| XSS | React échappe le contenu ; en-têtes CSP stricts, `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors 'none'` |
| Fichier malveillant | Liste blanche par signature binaire, 15 Mo maximum, nom de stockage aléatoire, téléchargement en `attachment` ou affichage sous CSP `sandbox` |
| Injection SQL | ORM et requêtes paramétrées exclusivement |
| Accès direct aux fichiers | Aucun montage public : tout passe par l'API authentifiée |
| Fuite de secrets | `.env` en `chmod 600`, absent de Git ; `.env.example` sans valeur ; `gitleaks` dans la CI |
| Base exposée | Aucun port publié pour `db` ; utilisateur applicatif sans droits de super-utilisateur |
| Perte de données | Voir §4.6 |

## 4.5 Création du compte administrateur (procédure sûre)

```bash
cd /apps/mon-airbnb
docker compose exec api python -m app.cli create-admin --username proprietaire
# → mot de passe demandé deux fois, saisie masquée (getpass) :
#   jamais en argument, donc jamais dans l'historique du shell ni dans `ps`
# → refusé si un administrateur existe déjà (sauf --reset-password, journalisé)
# → politique : 12 caractères minimum, refusé s'il figure dans une liste de mots de passe courants
```
Aucun mot de passe par défaut n'existe dans le code ni dans les images.

## 4.6 Sauvegardes et restauration

- **Chaque nuit** (cron hôte, 03h30, décalé de la sauvegarde `basket`) : `pg_dump -Fc` + archive des justificatifs → chiffrement `age` (clé publique sur le VPS, **clé privée conservée par vous hors du VPS**) → copie hors du VPS (destination à choisir, D5).
- Rétention : 14 sauvegardes quotidiennes, 12 mensuelles.
- Sauvegarde automatique **avant chaque migration**.
- `deploy/restore.sh` : restauration dans une base **temporaire**, contrôles (nombre de lignes, sommes de contrôle des montants), puis bascule seulement sur confirmation.
- Test de restauration réel au Sprint 0, puis trimestriel. La date du dernier test est affichée sur la page Santé.

## 4.7 Environnements et déploiement

- **Développement** : poste Windows (Python, Node) + PostgreSQL de test (voir D7).
- **CI GitHub Actions** : lint, tests backend sur un PostgreSQL de service, tests frontend, construction des images.
- **Production** : `/apps/mon-airbnb`, déploiement par GitHub Actions comme `basket`, mais en tirant des **images déjà construites** (GHCR privé) plutôt qu'en compilant sur le VPS, qui n'a ni swap ni RAM en réserve.
