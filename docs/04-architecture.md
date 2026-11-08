# 4. Architecture

> Mise à jour le 08/11/2026 pour décrire l'application **en service**. La proposition initiale (22/10/2026) prévoyait
> plusieurs outils qui n'ont finalement pas été retenus : voir §4.8.

## 4.1 Schéma

```
iPhone / PC ──HTTPS──▶ Nginx de l'hôte (existant, Certbot)
                         │  vhost mon-airbnb : limit_req sur /api/auth/login (5/min), proxy_read_timeout 120 s
                         ▼ 127.0.0.1:8400
              ┌──────────── docker compose « mon-airbnb » ─────────────┐
              │  web : Caddy → fichiers React compilés + /api → api    │
              │        (en-têtes de sécurité, CSP stricte)             │
              │  api : FastAPI, uvicorn 2 workers ── réseau interne ──▶ db │
              │        migrations Alembic au démarrage, puis serveur   │
              │  db  : PostgreSQL 16 (aucun port publié)               │
              └────────────────────────────────────────────────────────┘
   Volumes : /apps/mon-airbnb/data/pg         (base)
             /apps/mon-airbnb/data/documents  (justificatifs, jamais servis directement)
             /apps/mon-airbnb/backups         (sauvegardes, sur le VPS uniquement : D5)
   Journaux : docker compose logs api (JSON, 5 × 10 Mo par service)
```

Trois conteneurs, limites mémoire strictes (256 / 384 / 64 Mo), pas de swap (D6). Pas de file de tâches : les
tâches planifiées sont des commandes `python -m app.cli …` lancées par le cron de l'hôte ; chaque exécution est
inscrite dans la table `task_run` (page Santé) et un échec est notifié au propriétaire par e-mail.

## 4.2 Choix techniques en service

| Sujet | Choix | Pourquoi |
|---|---|---|
| Reverse proxy | Nginx existant + Certbot | Convention du VPS |
| Front dans Docker | Caddy | Image légère ; sert l'application et relaie `/api` |
| API | FastAPI, Pydantic v2 (`Decimal` strict, aucun `float`) | Validation à l'entrée, montants exacts |
| ORM, migrations | SQLAlchemy 2 + Alembic (13 migrations), psycopg 3 | Requêtes paramétrées ; `NUMERIC` → `Decimal` natif |
| Frontend | React 18 + TypeScript + Vite + React Router | Aucune autre dépendance d'exécution |
| Données côté écran | Hook maison `useApi` (`src/lib/useApi.ts`) | Suffisant pour un utilisateur ; pas de bibliothèque de cache |
| Mise en page | CSS maison (`src/styles.css`, variables de couleur, thème clair et sombre) | Léger, sans framework |
| Graphiques | Composants SVG maison (`src/components/Graphiques.tsx`) | Aucune dépendance |
| Montants côté navigateur | Chaînes décimales venant de l'API ; l'équivalent en euros est seulement affiché | Évite les erreurs de flottants |
| PDF | ReportLab (rapport mensuel) | Pas de dépendance système |
| Excel, CSV | openpyxl ; CSV point-virgule, virgule décimale | Ouverture directe dans Excel en français |
| OCR | **Aucun** (reporté, D19) : la saisie reste manuelle | Factures non transmises par la conciergerie |
| Messagerie | IMAP en lecture seule (relevé Isocel), SMTP (relance, notifications au propriétaire) | Même compte Gmail, mot de passe d'application |
| Appels sortants | Synchronisation Airbnb lancée depuis l'écran exécutée après la réponse (tâche de fond FastAPI), téléchargement hors de toute transaction | L'écran n'attend jamais Airbnb (jusqu'à 20 s) |
| Journaux | JSON une ligne par événement, référence `X-Request-ID` par requête (`app/core/journaux.py`) | Une erreur signalée par l'utilisateur se retrouve par sa référence |
| Tests | pytest sur un vrai PostgreSQL (CI), Vitest + Testing Library, Playwright (WebKit, format iPhone) | Voir §4.7 |

## 4.3 Arborescence du dépôt

```
mon-airbnb/
├── backend/
│   ├── app/api/        routes (une par domaine : depenses, comptes_rendus, controle, comptes…) et deps.py (accès)
│   ├── app/core/       configuration, base, sécurité (Argon2id, jetons), journaux
│   ├── app/domain/     calculs purs, sans base : commission, tableau, calendrier, présence, adaptateurs d'import
│   ├── app/models/     tables SQLAlchemy
│   ├── app/services/   logique avec base : imports, anomalies, rapports, exports, relances, comptes lecteurs…
│   ├── app/cli.py      commandes d'administration et tâches planifiées
│   ├── alembic/        migrations 0001 à 0013
│   └── tests/          pytest (dont preparer_e2e.py pour la base des parcours Playwright)
├── frontend/
│   ├── src/pages/      un écran par fichier ; src/components/ ; src/lib/ (api, session, formats, montants)
│   ├── e2e/            parcours Playwright
│   └── Caddyfile
├── deploy/             deploy.sh, backup.sh, restore.sh, configurer_mail.sh, nginx-vhost.conf
├── docs/               ces documents
├── docker-compose.yml  .env.example
└── .github/workflows/ci.yml
```

## 4.4 Sécurité

| Menace | Mesure |
|---|---|
| Vol de mot de passe, force brute | Argon2id ; 5 échecs → blocage progressif (1, 5 puis 15 min) par compte et par IP ; `limit_req` Nginx. **Pas de double authentification** : refusée pour le propriétaire (D8), retirée pour les comptes lecteurs le 27/10/2026 (D31 révisée) |
| Création de compte frauduleuse | Comptes lecteurs créés seulement par le propriétaire, **mot de passe du propriétaire redemandé**, e-mail de notification à chaque création ou réactivation ; compte propriétaire créé uniquement en ligne de commande sur le serveur |
| Vol de session | Jeton aléatoire de 256 bits, seule son empreinte est stockée ; cookie `__Host-monairbnb` HttpOnly, Secure, SameSite=Strict ; expiration après 30 min d'inactivité et 7 jours au plus |
| CSRF | SameSite=Strict **et** jeton CSRF en en-tête `X-CSRF-Token` sur toute requête modifiante |
| Accès d'un cabinet (lecteur) | Contrôle central dans `api/deps.py` : écritures refusées, lectures en **liste blanche** (`LECTURES_PERMISES_LECTEUR`), présence et internet masqués (D29) ; refus journalisés ; expiration obligatoire (D32) |
| XSS | React échappe le contenu ; CSP stricte et `frame-ancestors 'none'` (Caddy), `X-Content-Type-Options` |
| Fichier malveillant | Liste blanche par signature binaire, 15 Mo maximum, nom de stockage aléatoire, affichage sous CSP `sandbox` ; fichier supprimé si l'enregistrement en base est annulé ; `verifier-justificatifs` signale orphelins et manquants |
| Injection SQL | ORM et requêtes paramétrées exclusivement |
| Accès direct aux fichiers | Aucun montage public : tout passe par l'API authentifiée |
| Fuite de secrets | `.env` en `chmod 600`, absent de Git ; secrets chiffrés en base (lien iCal) ; `gitleaks` sur tout l'historique en CI |
| Base exposée | Aucun port publié pour `db` |
| Traçabilité | Journal des actions en ajout seul (trigger PostgreSQL refusant UPDATE, DELETE, TRUNCATE) |

## 4.5 Comptes

- **Propriétaire** : créé en ligne de commande (`create-admin`, mot de passe saisi masqué, jamais en argument).
  Aucun mot de passe par défaut dans le code ni dans les images.
- **Lecteurs (cabinet)** : créés, prolongés, réactivés et révoqués depuis Plus → Accès du cabinet (ou en ligne de
  commande). Procédure : [exploitation.md](exploitation.md).

## 4.6 Sauvegardes et restauration

- **Chaque nuit à 03h30** (cron de l'hôte) et **avant chaque déploiement** : `pg_dump -Fc` + archive des
  justificatifs + fichier d'empreintes SHA-256. Écriture dans des fichiers `.tmp`, contrôle (`pg_restore --list`,
  `tar -t`), puis renommage : un échec ne laisse aucune sauvegarde partielle. Le déploiement est annulé si la
  sauvegarde échoue.
- **Sur le VPS uniquement** (D5, risque accepté) ; copie vers le PC documentée dans [exploitation.md](exploitation.md).
  Pas de chiffrement des sauvegardes.
- Rétention : 14 jours ; celles du 1er du mois, 12 mois.
- `deploy/restore.sh verifier` restaure dans une base temporaire et compare le nombre de lignes de chaque table ;
  `appliquer` sauvegarde l'état courant puis remplace la base et les justificatifs.
- Migrations : chaque migration se descend et se remonte (testé en CI, y compris 0012 et 0013 avec un compte lecteur : la base reste modifiable et un ancien lecteur ne redevient jamais propriétaire). Une descente coupe les accès du cabinet ; en production, on restaure une sauvegarde plutôt que de descendre ([exploitation.md §3 bis](exploitation.md)).

## 4.7 Intégration continue et déploiement

- **CI GitHub Actions** (`ci.yml`, à chaque envoi) : `ruff check` (pas de `ruff format` : style compact assumé),
  pytest sur PostgreSQL 16 (dont la concordance modèles ↔ migrations, équivalent d'`alembic check` ; limite : les index et contraintes d'unicité créés par migration sans être déclarés dans les modèles ne sont pas comparés, donc leur disparition ne serait pas détectée), Vitest et
  compilation, parcours Playwright sur iPhone (WebKit) contre la vraie API, `pip-audit` et `npm audit`, `gitleaks`.
- Sur `main`, si tout est vert : construction des images et publication dans le registre privé GHCR.
- **Déploiement** : `bash deploy/deploy.sh` sur le VPS (sauvegarde, téléchargement des images, redémarrage, contrôle
  de santé). Le VPS ne compile jamais rien (D6). Il n'y a pas de déploiement automatique.

## 4.8 Écarts avec la proposition initiale (22/10/2026)

| Prévu | Retenu | Raison |
|---|---|---|
| TanStack Query | Hook `useApi` maison | Un seul utilisateur, peu d'écrans : un cache de requêtes n'apportait rien |
| Tailwind CSS | CSS maison | Moins de dépendances, thème sombre simple à gérer |
| Recharts | Graphiques SVG maison | Quelques graphiques simples |
| WeasyPrint | ReportLab | Pas de dépendances système dans l'image |
| pdfplumber + Tesseract (OCR) | Pas d'OCR | Reporté (D19) |
| Chiffrement `age` et copie hors VPS des sauvegardes | Sauvegardes sur le VPS, non chiffrées | Décision D5 |
| Déploiement par GitHub Actions (`deploy.yml`) | Script `deploy/deploy.sh` lancé sur le VPS | Images construites par la CI, mise en production déclenchée à la main |
| `setup_vps.sh`, `docker-compose.dev.yml`, `nginx-vhost.conf.template` | Non créés | Installation documentée pas à pas dans exploitation.md ; vhost fourni tel quel (`nginx-vhost.conf`) |
| `app/{importers,ocr,reports}` | `domain/adaptateurs.py`, `services/rapports.py` | Organisation domaine / services |
| TOTP en option | Aucune double authentification | D8, puis D31 révisée |
| PWA (manifest, icône) | Non faite | Pas demandé depuis |
| Date du dernier test de restauration sur la page Santé | Non affichée | Test de restauration manuel (`restore.sh verifier`) |
