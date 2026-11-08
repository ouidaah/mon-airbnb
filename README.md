# Mon Airbnb — application privée de pilotage locatif

Suivi de l'appartement de Zogbo (Cotonou) confié à une conciergerie : comptes rendus recalculés, dépenses et
justificatifs, séjours et calendrier Airbnb, contrôles (commission, loyer, internet, présence), rapport mensuel,
exports, accès en lecture seule pour un cabinet.

- **En production** : https://monairbnb-zogbo.duckdns.org — exploitation : [docs/exploitation.md](docs/exploitation.md)
- **Architecture** : [docs/04-architecture.md](docs/04-architecture.md) (FastAPI, PostgreSQL 16, React, Docker
  Compose sur le VPS, images construites par la CI)
- **État** : Sprints 0 à 7 validés ; Sprint 9 (accès du cabinet) déployé, à valider ; Sprint 8 (comptes rendus par
  e-mail) en attente de validation de D25 à D28. Historique : [docs/13-historique.md](docs/13-historique.md)
- **À venir** : intégration de la serrure Nuki (commandée le 24/10/2026, le moteur de présence accepte déjà une
  source « nuki ») ; OCR des factures (D19, quand la conciergerie les transmettra).

## Développer

```bash
cd backend && python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m ruff check . && .venv/Scripts/python -m pytest   # tests sur base : TEST_DATABASE_URL (CI)
cd ../frontend && npm ci && npm test && npm run build
```

Les tests sur PostgreSQL et les parcours Playwright s'exécutent dans la CI GitHub (D7). Mise en production :
[exploitation.md §2](docs/exploitation.md#2-mettre-à-jour-lapplication).

## Documents
| # | Document |
|---|---|
| 0 | [État des lieux technique](docs/00-etat-des-lieux.md) |
| 1 | [Cahier des charges fonctionnel](docs/01-cahier-des-charges.md) |
| 2 | [Règles de calcul financier](docs/02-regles-de-calcul.md) |
| 3 | [Modèle de données](docs/03-modele-de-donnees.md) |
| 4 | [Architecture](docs/04-architecture.md) |
| 5 | [Risques et dépendances](docs/05-risques.md) |
| 6-7 | [Backlog des sprints et critères d'acceptation du Sprint 0](docs/06-backlog-sprints.md) |
| — | [Analyse du contrat de conciergerie](docs/07-analyse-contrat-conciergerie.md) |
| — | [Analyse du 1er compte rendu (oct.–nov. 2025)](docs/08-analyse-compte-rendu-1.md) |
| — | [**Audit des comptes rendus 1 à 10**](docs/09-audit-comptes-rendus-1-a-10.md) |
| — | [Rapprochement export Airbnb ↔ comptes rendus](docs/10-rapprochement-export-airbnb.md) |
| — | [Contrôle des dépenses internet (Isocel)](docs/11-controle-internet-isocel.md) |
| 12 | [Recette](docs/12-recette.md) |
| 13 | [Historique : bilans des sprints, questions de cadrage](docs/13-historique.md) |
| — | [**Exploitation** : déploiement, sauvegardes, restauration, comptes](docs/exploitation.md) |

## Décisions de cadrage

Décisions des sprints : D9 et suivantes dans [06-backlog-sprints.md](docs/06-backlog-sprints.md).

- **D1.** ✅ *Validé le 21/10/2026* : emplacement `/apps/mon-airbnb`, port `127.0.0.1:8400`.
- **D2.** ✅ *Validé le 22/10/2026* : rattachement mensuel des revenus au prorata des nuits ; date de référence de la commission = date d'arrivée (modifiable dans le contrat).
- **D3.** ✅ *Créé le 22/10/2026* : **`monairbnb-zogbo.duckdns.org`** → 82.165.153.246 (résolution DNS vérifiée).
- **D4.** ✅ *Validé le 21/10/2026* : dépôt GitHub **privé sur le compte personnel** du propriétaire (identifiant à communiquer). Images construites par GitHub Actions ; mise en production par `deploy/deploy.sh` sur le VPS.
- **D5.** ✅ *Décidé le 22/10/2026* : **sauvegardes sur le VPS uniquement** (`/apps/mon-airbnb/backups`). Risque accepté : la perte du VPS entraîne celle des sauvegardes (voir risque T2). Atténuation : une commande documentée permet de rapatrier une copie sur le PC quand le propriétaire le souhaite.
- **D6.** ❌ *Refusé le 21/10/2026* : pas de swap. Conséquence : les images sont **toujours construites sur GitHub** (jamais sur le VPS) et chaque conteneur a une limite de mémoire stricte.
- **D7.** ✅ *Validé le 22/10/2026* : tests exécutés dans la CI GitHub (rien à installer sur le PC).
- **D8.** ❌ *Refusé le 21/10/2026* : pas de double authentification. Compensations : mot de passe d'au moins 12 caractères, blocage progressif après 5 échecs, limitation au niveau de Nginx, journal des connexions. *Depuis le 27/10/2026, aucun compte n'a de double authentification (D31 révisée pour les comptes lecteurs) : la création d'un accès est protégée par le mot de passe du propriétaire, redemandé, et notifiée par e-mail.*
