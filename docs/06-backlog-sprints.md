# 6. Backlog priorisé des sprints

Priorités : **P1** indispensable au critère de réussite, **P2** important, **P3** confort.
Chaque sprint se termine par : tests exécutés (résultats réels joints), documentation à jour, commandes de déploiement, vérification de la migration et de la sauvegarde, puis **votre validation**.

## Sprint 0 — Cadrage, socle et infrastructure

| ID | Tâche | P |
|---|---|---|
| S0-1 | Validation de ces documents et réponses aux questions ouvertes | P1 |
| S0-2 | Dépôt Git privé, `.gitignore`, `.env.example`, licence privée, README | P1 |
| S0-3 | Squelette backend FastAPI (endpoint `/api/health`), config par variables d'environnement, logs JSON | P1 |
| S0-4 | Squelette frontend React/TS/Vite (page « Mon Airbnb » + `/api/health`) | P1 |
| S0-5 | `docker-compose.yml` (web, api, db), limites mémoire, aucun port sauf `127.0.0.1:8400` | P1 |
| S0-6 | Alembic initialisé ; migration 0001 : `currency`, `property`, `app_user`, `audit_log` (+ trigger d'ajout seul) | P1 |
| S0-7 | CI GitHub Actions : lint, pytest sur PostgreSQL, vitest, build, gitleaks | P1 |
| S0-8 | Sur le VPS (**après votre accord**) : dossier `/apps/mon-airbnb`, vhost Nginx, certificat, premier déploiement | P1 |
| S0-9 | `backup.sh` et `restore.sh`, cron, sauvegardes sur le VPS (décision D5), commande de rapatriement sur le PC, **restauration testée** | P1 |
| S0-10 | Procédure d'exploitation (`docs/exploitation.md`) : déployer, sauvegarder, restaurer, renouveler le certificat | P1 |
| S0-11 | Tests des règles de calcul §2.5 et §2.6, écrits comme spécification exécutable (fonctions pures) | P2 |

## Sprint 1 — Authentification, référentiels, dépenses, revenus, justificatifs
P1 : connexion, sessions, CSRF, limitation des tentatives, CLI `create-admin` · **saisie d'un compte rendu de conciergerie en un écran** (période, séjours, dépenses, totaux déclarés, recalcul et écarts ; test de non-régression = compte rendu n°1, voir doc 08) · logement · catégories (CRUD + nature) · fournisseurs · dépenses (formulaire complet, statuts, annulation motivée, journal) · justificatifs (dépôt, contrôle, consultation, photo iPhone) · réservations et mouvements via le formulaire « Revenu » · versements manuels.
P2 : TOTP · détection de doublons de facture à la saisie.
**Acceptation (extraits)** : impossible d'accéder à une route ou à un fichier sans session (test automatisé sur chaque route) ; un montant `0.1+0.2` saisi donne exactement `0.30` ; une dépense annulée reste visible, avec son historique avant/après ; 6 échecs de connexion → blocage vérifié.

## Sprint 2 — Tableau de bord et historique mensuel
P1 : widget **« Solde dû par la conciergerie »** (cumul des parts annoncées − reversements reçus, avec ancienneté de la plus vieille somme due) · service de calcul (agrégats §2.2, rattachements §2.3, répartition au plus fort reste) · widgets financiers · filtres · définitions ⓘ · états vides et « données insuffisantes » · drill-down.
P2 : graphiques (revenus/dépenses, résultat, catégories, coûts de gestion) · comparaison N-1.
**Acceptation** : les exemples chiffrés §2.5 sont reproduits **à l'unité près** par les tests ; brut, net et versements ne sont jamais additionnés.

## Sprint 3 — Réservations, calendrier, occupation
P1 : calendrier mensuel et liste · blocages · contrainte de non-chevauchement · indicateurs d'occupation §2.6 · couverture des données.
P2 : import iCal Airbnb (lecture seule) · graphique d'occupation.
**Acceptation** : l'exemple de février §2.6 donne exactement 23 / 9 / 39,1 % ; un séjour à cheval sur deux mois n'est compté qu'une fois sur l'année.

## Sprint 4 — Import CSV Airbnb et rapprochement
P1 : adaptateurs construits sur **vos fichiers réels** (exports Airbnb transmis par la conciergerie **et** relevés ou rapports de la conciergerie) · import du relevé bancaire des reversements (source `vérifié`) · contrôle de recoupement : nuits déclarées / nuits du calendrier co-hôte · prévisualisation · doublons · réservations connues · rejets corrigeables · rapport · historique · annulation d'import · rapprochement versement ↔ mouvements · écarts de versement et de change.
**Acceptation** : réimporter le même fichier crée 0 ligne ; la somme importée égale la somme du fichier (contrôle affiché) ; chaque ligne rejetée indique un motif lisible.

## Sprint 5 — OCR, contrôle de la conciergerie, anomalies, rapport mensuel
P1 : contrat versionné · calcul théorique par séjour · 8 alertes avec calcul détaillé et cycle de traitement · rapport mensuel PDF avec « points à discuter ».
P2 : OCR (PDF texte + Tesseract) avec formulaire de validation · détection « dépense inhabituelle ».
**Acceptation** : l'exemple §2.5 lève exactement 2 alertes (commission +960, ménage +4 000) ; sans contrat, aucune alerte de commission, mais la mention « conditions non renseignées » ; l'OCR ne crée jamais de dépense sans clic sur « Valider ».

## Sprint 6 — Automatisation, exports, durcissement, recette
P1 : exports CSV/XLSX · contrôles nocturnes automatiques · revue de sécurité (en-têtes, dépendances, `pip-audit` / `npm audit`) · tests de bout en bout Playwright sur iPhone (WebKit) · nouveau test de restauration · recette des 11 critères de réussite.
P2 : notification par e-mail des nouvelles anomalies et des échecs de sauvegarde · page Santé.

---

# 7. Critères d'acceptation du Sprint 0

Le Sprint 0 est accepté lorsque **tous** les points suivants sont vérifiés et leurs preuves fournies (sorties de commandes réelles) :

1. **Documents validés** : les documents 00 à 06 sont approuvés par vous ; les questions bloquantes Q1 à Q5 ont une réponse ou une hypothèse écrite et acceptée.
2. **Dépôt** : dépôt Git privé créé ; `git log` ne contient aucun secret (scan gitleaks vert) ; `.env.example` documente chaque variable sans valeur sensible.
3. **Build** : `docker compose build` réussit en CI ; les images sont publiées dans un registre privé.
4. **Tests** : la CI exécute pytest (au moins le test de santé et les tests de règles de calcul S0-11) et vitest, tous verts. Le journal de la CI est fourni.
5. **Base** : `alembic upgrade head` puis `alembic downgrade base` puis `upgrade head` réussissent sur une base vide ; le trigger d'`audit_log` refuse un `UPDATE` (test).
6. **Déploiement** : `https://<domaine>/api/health` répond `200` avec la version et l'état de la base ; `http://` redirige vers `https://` ; certificat valide.
7. **Isolation** : depuis l'extérieur, seuls 80 et 443 répondent ; les ports 8400 et 5432 sont **injoignables** (test `nc` fourni) ; les autres applications du VPS sont toujours en service (`docker ps` avant/après identiques).
8. **Ressources** : la consommation mémoire de la pile au repos (`docker stats`) est mesurée et inférieure à 500 Mo.
9. **Sauvegarde** : une sauvegarde est produite par le cron dans `/apps/mon-airbnb/backups` (D5 : VPS uniquement) ; la commande de rapatriement sur le PC fonctionne ; une restauration complète dans une base temporaire a été **exécutée** et vérifiée (comptage de lignes identique).
10. **Documentation** : `docs/exploitation.md` permet à une personne tierce de déployer, sauvegarder et restaurer sans aide.
11. **Aucune modification** du VPS hors de `/apps/mon-airbnb`, du vhost Nginx dédié, de la crontab (ligne ajoutée) et de ce que vous aurez explicitement validé (swap, par exemple).
