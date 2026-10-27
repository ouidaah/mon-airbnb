# Mon Airbnb — application privée de pilotage locatif

Statut : **Sprints 0 à 7 validés** (23/10/2026) ; application en exploitation. Recette : [docs/12-recette.md](docs/12-recette.md).

Sprint 9 — **accès en lecture seule pour un cabinet d'audit ou comptable** : **déployé le 27/10/2026** (migration 0012), à valider par le propriétaire. CI : 195 tests serveur, 25 tests d'écran, 7 parcours iPhone. Gestion dans Plus → Accès du cabinet ; [plan et décisions D29 à D32](docs/06-backlog-sprints.md), [procédure](docs/exploitation.md). Sprint 8 (comptes rendus par e-mail) : en attente de validation de D25 à D28.

À venir : **intégration de la serrure Nuki** — commandée le 24/10/2026, à intégrer après livraison et installation (le moteur de présence accepte déjà une source « nuki ») ; OCR des factures (D19, quand la conciergerie les transmettra).

## Bilan du Sprint 7 — Présence (23/10/2026, validé)

| # | Critère d'acceptation | Résultat |
|---|---|---|
| 1 | Périodes des captures du 23/10 | ✅ 24/09 → 06/10 (13 jours) et 17/10 → 23/10 (7 jours), séjours probables — le 23/10 est rattaché à la seconde période par la règle D21 (22/10 observé sans détection), correction de la rédaction initiale |
| 2 | 2 points « présence sans séjour déclaré » ; disparition si séjour déclaré ou blocage qualifié | ✅ en production (2 points importants, notification envoyée) ; disparition vérifiée par test (blocage « usage propriétaire ») |
| 3 | Jour non couvert ≠ absence ; séjour partiellement couvert non signalé | ✅ tests (septembre 1-23 « non couvert ») |
| 4 | Aucune mention de fraude | ✅ test |
| 5 | Rappels le 1er et le 15, au propriétaire seul | ✅ test ; cron `0 9 1,15 * *` |
| 6 | Seconde source (Nuki) : mêmes périodes | ✅ test avec une source « nuki » simulée |
| 7 | iPhone | ✅ parcours Playwright ajouté (6 au total) ; écran de saisie vérifié avec la vraie capture |

Tests : 183 backend + 21 frontend + 6 de bout en bout.

## Sprint 6 — état au 23/10/2026

| Lot | Résultat |
|---|---|
| 6a — Relevé Isocel (Gmail, lecture seule) | ✅ en production : 13 rechargements relevés (39 messages lus), 135 000 déclarés pour 150 000 rechargés, aucun point ; message non lu resté non lu (lecture seule vérifiée). Cron 6 h 15 |
| 6b — Exports CSV / XLSX | ✅ 6 exports ; totaux égaux au tableau de bord (test) |
| 6c — Journal des tâches, santé, notifications | ✅ page Santé ; échecs, retards et nouveaux points importants notifiés au propriétaire seul ; la sauvegarde se signale (à partir de la nuit du 24/10) |
| 6d — Durcissement | ✅ pip-audit : aucune faille ; npm (livré) : aucune haute (2 modérées React Router, non applicables : pas de lien construit à partir d'une saisie, pas de rendu serveur) ; outils de test : alertes non livrées, suivies. En-têtes de sécurité vérifiés en production. Audit des dépendances en CI |
| 6e — Parcours iPhone (Playwright, WebKit) | ✅ 5 parcours en CI : connexion, tableau, dépense + facture, import Airbnb sans doublon, PDF et Excel, 8 écrans sans débordement |
| 6f — Recette des 11 critères | ✅ [docs/12-recette.md](docs/12-recette.md) : 11 critères prouvés (réserves de données : factures non transmises par la conciergerie ; tarif de ménage absent du contrat). Défaut trouvé et corrigé : journalisation de la synchronisation du calendrier |

**Complément du 23/10/2026 — équivalent en euros** : à côté de chaque montant en FCFA (écrans, rapport PDF, colonne « (€) » des exports), à la parité fixe 1 € = 655,957 FCFA ; affichage seulement, calculs en FCFA ; option « Afficher l'équivalent en euros » dans Plus.

Tests : 170 backend + 19 frontend + 5 de bout en bout. OCR reporté à un sprint ultérieur (D19).

En production : **https://monairbnb-zogbo.duckdns.org** · Exploitation : [docs/exploitation.md](docs/exploitation.md)

## Bilan du Sprint 5 (22/10/2026, validé)

| # | Critère d'acceptation | Résultat |
|---|---|---|
| 1 | Aucune donnée contractuelle dans le code ; un avenant s'applique à partir de sa date | ✅ contrat paramétré (taux, base, investissement, délai, seuil, ménage) ; tests : taux 20 % avant, 15 % après la date d'effet ; délai de relance suivant le contrat ; refus de réécrire le passé |
| 2 | Toutes les anomalies connues détectées | ✅ en production : 23 points (solde 3,2 M, retard du n°11, 4 erreurs de cumul, factures manquantes des n°1 à 10, mise en location, blocage du 10/12 au 10/01, 5 montants inhabituels du n°10). Les points Airbnb (U., 2 séjours de septembre) apparaîtront après l'import du fichier (vérifié en test et en local) |
| 3 | Détection rejouable sans doublon ; réouverture si données modifiées | ✅ tests |
| 4 | Aucune anomalie qualifiée de fraude | ✅ test (titres, messages et brouillon) ; intitulés neutres pour la conciergerie |
| 5 | Rapport PDF conforme au tableau de bord, mention non fiscale | ✅ test (mêmes indicateurs) ; PDF vérifié visuellement |
| 6 | Écrans iPhone | ✅ capture à 390 px |

**Complément du 23/10/2026 — commission et loyer.** Précision du propriétaire : le loyer et les charges locatives sont des charges de l'appartement depuis la signature (article 5), connues de la conciergerie. Déduits du bénéfice de chaque compte rendu : commission **805 287 → 215 337 FCFA**, soit **589 950 FCFA à régulariser** (675 732 avec report des déficits, non retenu) ; 4 périodes sur 10 déficitaires après loyer. **Solde dû après régularisation : 3 811 108 FCFA** (vérifié en production). Import Airbnb réel fait en production (11 rapprochés, 1 dates différentes, 2 nouveaux).

Nouvelles tâches planifiées : détection des anomalies (6 h 30), rapport mensuel au propriétaire (le 15 à 9 h). OCR reporté au Sprint 6 (D14). Tests : 131 backend + 14 frontend.

## Bilan du Sprint 4 (22/10/2026, validé)

| # | Critère d'acceptation | Résultat |
|---|---|---|
| 1 | Fichier réel reconnu, prévisualisé, importé ; réimport sans effet | ✅ fichier réel importé en local : 11 rapprochés, 1 dates différentes, 2 nouveaux ; réimport : 14 « déjà importée ». ⏳ Import en production à faire par le propriétaire (écran Import Airbnb) |
| 2 | Constats du document 10 retrouvés | ✅ écart de change cumulé −4 660 (11 séjours), U. +59 104 en dates différentes, 2 séjours non déclarés ≈ 211 179 |
| 3 | Format inconnu, colonne manquante, date ou montant illisible : refus motivé | ✅ tests de l'adaptateur |
| 4 | Aucun double comptage | ✅ revenu inchangé (4 679 389) ; nuits des séjours non déclarés comptées dans leur mois ; revenu Airbnb signalé à part |
| 5 | Annulation d'un import confirmé | ✅ possible tant qu'aucun compte rendu ne s'y rattache (refus motivé sinon) |
| 6 | Écrans iPhone | ✅ capture à 390 px |

**Incident évité pendant le déploiement** : les scripts du serveur lisaient `.env` comme un script shell ; les valeurs de relance (« Fortuné TOUPE <…> », « Alex Cahon ») le rendaient illisible — la sauvegarde nocturne aurait échoué. Valeurs mises entre guillemets et scripts corrigés pour ne lire que les variables utiles (sauvegarde et restauration revérifiées).

Tests : 125 backend + 13 frontend *(le décompte « 133 » annoncé initialement était erroné)*.

## Bilan du Sprint 3 (22/10/2026, validé)

| # | Critère d'acceptation | Résultat |
|---|---|---|
| 1 | Blocages sans chevauchement ; nuit bloquée et occupée = occupée et signalée | ✅ contrainte en base + tests |
| 2 | Taux d'occupation avec blocages qualifiés (exemple de février : 23 / 9) | ✅ tests du moteur |
| 3 | Synchronisation idempotente, mises à jour, retraits, échec sans perte | ✅ tests sur flux simulé + **vrai lien Airbnb enregistré le 22/10/2026 : 2 synchronisations réussies**. Constat : l'export iCal ne contient que les dates à venir (1 blocage du 10/12/2026 au 10/01/2027) ; le passé se contrôle par l'export CSV |
| 4 | Lien iCal absent des réponses, du journal et de Git | ✅ test (chiffré en base, masqué à l'écran, jamais journalisé) ; seuls les liens https d'Airbnb sont acceptés |
| 5 | Recoupement chiffré et neutre | ✅ 4 types d'écarts testés |
| 6 | Calendrier lisible sur iPhone | ✅ capture à 390 px |

Synchronisation automatique : cron chaque jour à 6 h (ajouté au VPS). Tests : 100 backend + 12 frontend.

## Bilan du Sprint 2 (22/10/2026, validé)

| # | Critère d'acceptation | Résultat |
|---|---|---|
| 1 | Répartition mensuelle sans perte | ✅ somme des 12 mois = totaux d'origine, à l'unité (tests sur l'historique réel) |
| 2 | Totaux oct. 2025 → sept. 2026 | ✅ revenu 4 679 389 · dépenses d'exploitation 623 943 · investissements 29 000 · commission 805 287 · **résultat estimé 3 250 159** · versements reçus 0. *Correction du critère : le résultat n'est pas égal aux parts annoncées (3 221 159), car il exclut les 29 000 FCFA d'équipement (ventilateur, poubelle) que la conciergerie a déduits du bénéfice avant commission — c'est la règle « investissements hors résultat ».* |
| 3 | Brut / net / versements jamais additionnés ; investissements hors résultat | ✅ tests ; revenu brut « non disponible » (aucun export Airbnb) |
| 4 | Mois non couvert = « données insuffisantes » | ✅ sept. et oct. 2026 sans taux d'occupation ; exclus des taux et moyennes (le taux global passe de 51,4 % trompeur à **59,1 %**) ; juil. et août signalés partiels |
| 5 | Définition et fiabilité sur chaque indicateur | ✅ 15 indicateurs |
| 6 | Exemples du document 02 | ✅ janvier : résultat +21 720, trésorerie −239 800 |
| 7 | Lisible sur iPhone, rapide | ✅ rendu vérifié par capture à 390 px ; calcul de tout l'historique en une requête |

Tests : 81 backend + 10 frontend.

**Complément du 22/10/2026 — loyer et mise de départ.** Le propriétaire est locataire (bail Zogbo, bailleur Gérard Z., 320 000 FCFA/mois + 17 500 de charges, payés par trimestre d'avance ; accord de sous-location confirmé). Repris en production avec justificatifs : 4 trimestres de loyer et charges (oct. 2025 → sept. 2026 : 4 050 000) et la mise de départ (10 607 130, conforme à l'article 8 du contrat : équipement 7 865 482, frais de mise en location 2 741 648). Paiement de 2 317 041 à l'agence (28/04/2025) : selon le propriétaire, 6 mois de loyer + frais d'agence + frais de démarcheur, enregistré en « acquisition du bail » (l'hypothèse initiale caution + frais a été annulée avec motif, visible dans l'historique). Point ouvert : la quittance du 22/07/2025 porte la mention « caution » (960 000) — à confirmer auprès du bailleur si une caution est détenue (elle serait récupérable). Effet : **résultat estimé oct. 2025 → sept. 2026 : −799 841** (3 250 159 avant loyer) ; trésorerie −3 997 500 ; mise de départ récupérée : 30,4 % selon les comptes rendus, **0 % réellement**. Régularisation éventuelle de la commission (bénéfice calculé hors loyer) : à traiter plus tard avec la conciergerie (doc 07, point 9). Tests : 83 backend + 11 frontend.

## Bilan du Sprint 1 (22/10/2026, validé)

| # | Critère d'acceptation | Résultat |
|---|---|---|
| 1 | Toutes les routes protégées | ✅ test automatique sur toutes les routes de l'API (401) ; vérifié depuis Internet, justificatifs compris |
| 2 | CSRF | ✅ modification sans jeton → 403 (test + vérification en local) |
| 3 | Blocage après 5 échecs | ✅ applicatif (1, 5 puis 15 min, même avec le bon mot de passe) + Nginx (429 au-delà de 5 tentatives rapprochées, vérifié en production) |
| 4 | Aucun mot de passe en clair | ✅ Argon2id ; saisie masquée en ligne de commande ; absent du journal (test) |
| 5 | Reprise des 10 comptes rendus | ✅ en production : 10 comptes rendus, 23 séjours, 201 nuits, 50 dépenses (652 943), parts annoncées 3 221 158 ; écarts des n°1, 9 et 10 signalés |
| 6 | Solde dû sur l'accueil | ✅ 3 221 158 FCFA annoncés, 0 reçu ; + widget de synthèse des écarts (impact sur les parts : +1,20 FCFA) |
| 7 | Dépenses : annulation, historique, concurrence | ✅ tests |
| 8 | Non-chevauchement des séjours | ✅ contrainte en base + tests |
| 9 | Justificatifs : type réel, dédoublonnage | ✅ tests |
| 10 | Utilisable sur iPhone | ✅ validé par le propriétaire le 22/10/2026 |
| 11 | Montants exacts | ✅ API en chaînes décimales, float refusé ; navigateur en centimes entiers |

Tests : 72 backend + 9 frontend. Reste à confirmer : 1re sauvegarde nocturne (cron 03h30, nuit du 22 au 23/10).

## Bilan du Sprint 0 (22/10/2026)

| # | Critère d'acceptation | Résultat |
|---|---|---|
| 1 | Documents validés, questions bloquantes tranchées | ✅ Décisions D1 à D8 prises. Q3 (exports Airbnb) : indisponibles, remplacés par les comptes rendus de la conciergerie ; Q4 : historique depuis le 06/10/2025 ; Q5 : XOF (contrat) |
| 2 | Dépôt privé sans secret | ✅ github.com/ouidaah/mon-airbnb, scan gitleaks vert |
| 3 | Build en CI, images publiées | ✅ GHCR privé |
| 4 | Tests en CI | ✅ backend 50 (dont 3 sur PostgreSQL), frontend 3 |
| 5 | Migrations montée/descente/montée, journal en ajout seul | ✅ en CI |
| 6 | HTTPS, redirection, certificat | ✅ `/api/health` 200, HTTP → 301, Let's Encrypt jusqu'au 20/01/2027 |
| 7 | Isolation | ✅ vus d'Internet : 80/443 ouverts, 8400/5432/8000 fermés ; les 6 autres conteneurs n'ont pas redémarré |
| 8 | Mémoire au repos < 500 Mo | ✅ ≈ 201 Mo (web 15, api 141, db 45) |
| 9 | Sauvegarde, copie vers le PC, restauration réelle | ✅ restauration vérifiée identique table par table ; copie vers le PC vérifiée. ⏳ 1re exécution nocturne du cron (03h30) à confirmer le 23/10 |
| 10 | Guide d'exploitation | ✅ [docs/exploitation.md](docs/exploitation.md) |
| 11 | Aucune modification hors périmètre | ✅ uniquement : `/apps/mon-airbnb`, vhost Nginx `mon-airbnb.conf` + certificat, 1 ligne cron, connexion GHCR (`/root/.docker/config.json`, passé en chmod 600) |

Limites restantes : déploiement lancé à la main (`deploy/deploy.sh`), le déploiement automatique depuis GitHub pourra être ajouté plus tard ; le compte administrateur et la connexion arrivent au Sprint 1 : **l'application ne contient encore aucune donnée sensible**.

## Documents de cadrage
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

## Questions ouvertes (à trancher avant le développement)

**Bloquantes**
- **Q1.** ✅ *Réponse du 21/10/2026* : l'annonce est gérée par la conciergerie et le propriétaire est **co-hôte**. Le co-hôte **ne voit pas les revenus**. **La conciergerie reçoit les versements Airbnb** puis reverse au propriétaire (scénario 2 de [02-regles-de-calcul.md](docs/02-regles-de-calcul.md)). Reste à préciser : devise, compte, fréquence et document accompagnant les reversements (Q6).
- **Q6.** ⚠️ *Réponse du 21/10/2026* : **aucun reversement reçu à ce jour** depuis le début de la gestion (octobre 2025). Le premier compte rendu annonce pourtant 337 966 FCFA dus au propriétaire. Reste à savoir si un versement a pu être fait à la co-propriétaire, et quel mode de paiement prévoir (article 7). Question initiale : comment la conciergerie vous reverse-t-elle l'argent (virement vers un compte en France ou au Bénin, Mobile Money…), à quelle fréquence, et avec quel document (relevé, tableau Excel, PDF) ?
- **Q2.** ✅ Contrat KEVIN GROUP du 05/09/2025 fourni et analysé : voir [07-analyse-contrat-conciergerie.md](docs/07-analyse-contrat-conciergerie.md). Commission de 20 % des « bénéfices », sans tarif de ménage ni seuil.
- **Q7.** Quelle est la date réelle de mise en publication de l'annonce ? Existe-t-il un état des lieux d'entrée et un exemplaire du contrat signé par KEVIN GROUP ? Les comptes rendus reçus jusqu'ici calculent-ils la commission sur le bénéfice (revenus − charges) ?
- **Q3.** Pouvez-vous fournir des exports Airbnb réels (historique des transactions, versements, réservations), ainsi qu'un ou deux rapports de la conciergerie ? Ils sont indispensables pour construire les adaptateurs du Sprint 4.
- **Q4.** À partir de quelle date faut-il reconstituer l'historique ?
- **Q5.** La devise de référence est-elle bien le XOF ?

**Décisions à valider** (ma recommandation figure en gras)
- **D1.** ✅ *Validé le 21/10/2026* : emplacement `/apps/mon-airbnb`, port `127.0.0.1:8400`.
- **D2.** ✅ *Validé le 22/10/2026* : rattachement mensuel des revenus au prorata des nuits ; date de référence de la commission = date d'arrivée (modifiable dans le contrat).
- **D3.** ✅ *Créé le 22/10/2026* : **`monairbnb-zogbo.duckdns.org`** → 82.165.153.246 (résolution DNS vérifiée).
- **D4.** ✅ *Validé le 21/10/2026* : dépôt GitHub **privé sur le compte personnel** du propriétaire (identifiant à communiquer). Déploiement par GitHub Actions.
- **D5.** ✅ *Décidé le 22/10/2026* : **sauvegardes sur le VPS uniquement** (`/apps/mon-airbnb/backups`). Risque accepté : la perte du VPS entraîne celle des sauvegardes (voir risque T2). Atténuation : une commande documentée permet de rapatrier une copie sur le PC quand le propriétaire le souhaite.
- **D6.** ❌ *Refusé le 21/10/2026* : pas de swap. Conséquence : les images sont **toujours construites sur GitHub** (jamais sur le VPS) et chaque conteneur a une limite de mémoire stricte.
- **D7.** ✅ *Validé le 22/10/2026* : tests exécutés dans la CI GitHub (rien à installer sur le PC).
- **D8.** ❌ *Refusé le 21/10/2026* : pas de double authentification. Compensations : mot de passe d'au moins 12 caractères, blocage progressif après 5 échecs, limitation au niveau de Nginx, journal des connexions.
