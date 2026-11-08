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

### Plan détaillé du Sprint 1 (validé le 22/10/2026)

| Lot | Contenu |
|---|---|
| 1a — Sécurité | Tables `user_session`, `login_attempt` ; Argon2id ; cookie de session HttpOnly/Secure/SameSite=Strict ; jeton CSRF sur toute requête modifiante ; blocage progressif (5 échecs) ; commande `create-admin` (saisie masquée) ; changement de mot de passe ; toutes les routes protégées par défaut |
| 1b — Référentiels | Logement ; 14 catégories initiales avec leur nature (exploitation / investissement) ; fournisseurs (KEVIN GROUP) |
| 1c — Comptes rendus | Saisie d'un compte rendu en un écran (séjours + charges + totaux déclarés) → crée réservations, mouvements et dépenses ; recalcul et écarts ; **reprise des 10 comptes rendus** ; **solde dû par la conciergerie** ; versements reçus |
| 1d — Dépenses et justificatifs | Formulaire complet, statuts, annulation motivée, historique avant/après, contrôle de version ; dépôt PDF/JPG/PNG (signature binaire, 15 Mo, SHA-256), consultation authentifiée, photo depuis l'iPhone |
| 1e — Réservations | Liste et formulaire « Revenu » (réservation + mouvements) ; non-chevauchement garanti par la base |
| 1f — Interface | Connexion ; navigation adaptée à l'iPhone ; écrans des lots 1b à 1e |

**Critères d'acceptation du Sprint 1**
1. Sans session, **toutes** les routes de l'API (sauf `/api/health` et la connexion) répondent 401 ; un justificatif n'est jamais téléchargeable sans session (test automatique sur la liste complète des routes).
2. Une requête modifiante sans jeton CSRF valide est refusée (403).
3. Après 5 échecs de connexion, le compte est bloqué temporairement, même avec le bon mot de passe ; chaque tentative est journalisée.
4. Aucun mot de passe en clair, ni dans le code, ni dans la base (hash Argon2id), ni dans l'historique du shell.
5. Les 10 comptes rendus repris restituent exactement les totaux de l'audit : CA 4 679 389, charges 652 943, parts déclarées 3 221 158 ; les écarts du n°10 sont signalés à l'écran.
6. Le solde dû par la conciergerie est affiché sur l'accueil et égal à Σ parts − Σ versements reçus.
7. Une dépense annulée reste visible avec son motif ; toute modification est tracée avant/après dans le journal ; deux modifications concurrentes ne s'écrasent pas (409).
8. Deux séjours actifs ne peuvent pas se chevaucher (refus explicite) ; un séjour annulé libère ses dates.
9. Un fichier dont le contenu ne correspond pas à son extension est refusé ; un fichier identique déposé deux fois n'est stocké qu'une fois.
10. Écrans utilisables sur un iPhone (375 px) : connexion, accueil, comptes rendus, dépenses, réservations.
11. Montants exacts : aucune valeur `float` côté API, montants transmis en chaînes décimales.

## Sprint 2 — Tableau de bord et historique mensuel
P1 : widget **« Solde dû par la conciergerie »** (cumul des parts annoncées − reversements reçus, avec ancienneté de la plus vieille somme due) · service de calcul (agrégats §2.2, rattachements §2.3, répartition au plus fort reste) · widgets financiers · filtres · définitions ⓘ · états vides et « données insuffisantes » · drill-down.
P2 : graphiques (revenus/dépenses, résultat, catégories, coûts de gestion) · comparaison N-1.
**Acceptation** : les exemples chiffrés §2.5 sont reproduits **à l'unité près** par les tests ; brut, net et versements ne sont jamais additionnés.

### Plan détaillé du Sprint 2 (proposé le 22/10/2026)

**Adaptation à la situation réelle** : les revenus connus sont les montants **déclarés** par la conciergerie (aucun export Airbnb). Le tableau de bord présente donc des indicateurs **déclarés**, étiquetés comme tels, et met en avant ce qui est vérifiable : versements reçus, solde dû, justificatifs.

| Lot | Contenu |
|---|---|
| 2a — Moteur de calcul mensuel | Pour chaque mois civil : revenu (prorata des nuits, D2), charges d'exploitation (période couverte au prorata des jours), commission, investissements, résultat estimé, encaissements/décaissements du propriétaire. Répartition au plus fort reste (somme exacte). Couverture des données : mois **complet / partiel / non couvert** selon les périodes des comptes rendus |
| 2b — Commission de la conciergerie | Rattachée comme charge à chaque compte rendu, répartie sur sa période (décision D9) |
| 2c — API tableau de bord | Indicateurs d'une période (mois, année, période libre), série mensuelle, répartition par catégorie, définitions de chaque indicateur |
| 2d — Interface | Filtres de période ; widgets (revenu déclaré, versements reçus, dépenses, commission, résultat estimé, trésorerie, occupation, prix moyen par nuit, coût ménage par séjour, dépenses sans justificatif, à vérifier) ; ⓘ définition sur chaque indicateur ; graphiques : revenus / dépenses / résultat par mois, répartition par catégorie, coûts de gestion en % du revenu ; état « données insuffisantes » |
| 2e — Historique mensuel | Tableau mois par mois exportable plus tard (Sprint 6) |

**Décisions à valider**
- **D9 — Commission comme charge** : générée à partir de la commission **annoncée** dans chaque compte rendu, répartie sur les jours de sa période comme les autres dépenses du compte rendu. *Recommandé.* (Alternative : répartie au prorata des nuits des séjours, plus précise par séjour mais plus difficile à relire face aux comptes rendus.)
- **D10 — Nature des montants déclarés** : traités comme **revenu net** (après frais Airbnb pour les séjours Airbnb ; montant encaissé pour les séjours Agence), avec l'étiquette « déclaré ». Le revenu brut Airbnb reste « non disponible » tant qu'aucun export Airbnb n'est fourni. *Recommandé.*

**Critères d'acceptation du Sprint 2**
1. Pour chaque mois, la somme des montants répartis est exactement égale aux montants d'origine (aucun franc perdu ni créé), vérifié sur les 10 comptes rendus.
2. Sur la période oct. 2025 → sept. 2026 : revenu déclaré 4 679 389, dépenses 652 943 (dont 29 000 d'investissements), commission annoncée 805 287, résultat estimé 3 250 159 (investissements exclus), versements reçus 0.
3. Brut, net et versements ne sont jamais additionnés ; les investissements n'entrent pas dans le résultat.
4. Un mois non couvert par un compte rendu affiche « données insuffisantes », jamais 0 ; un mois partiellement couvert est signalé.
5. Chaque indicateur affiche sa définition et sa fiabilité (déclaré / vérifié / estimé).
6. Les exemples chiffrés du document 02 (résultat de janvier +21 720, trésorerie −239 800) sont reproduits par le moteur mensuel.
7. Le tableau de bord est lisible sur iPhone et s'affiche en moins d'une seconde.

## Sprint 3 — Réservations, calendrier, occupation
P1 : calendrier mensuel et liste · blocages · contrainte de non-chevauchement · indicateurs d'occupation §2.6 · couverture des données.
P2 : import iCal Airbnb (lecture seule) · graphique d'occupation.
**Acceptation** : l'exemple de février §2.6 donne exactement 23 / 9 / 39,1 % ; un séjour à cheval sur deux mois n'est compté qu'une fois sur l'année.

### Plan détaillé du Sprint 3 (proposé le 22/10/2026)

**Adaptation à la situation réelle** : sans accès aux revenus Airbnb, le **calendrier Airbnb** est la seule source indépendante de la conciergerie. Son export iCal (fonction officielle d'Airbnb, accessible au co-hôte ayant accès au calendrier) donne, sans montants, les nuits **réservées** et **bloquées**. La conciergerie bloquant normalement sur Airbnb les dates des séjours « Agence » pour éviter les doubles réservations, le recoupement calendrier ↔ comptes rendus devient le **premier contrôle indépendant** de l'activité déclarée.

| Lot | Contenu |
|---|---|
| 3a — Blocages | Table `calendar_block` (non-chevauchement en base) : usage propriétaire, travaux, non commercialisé (saisis par vous) ; « bloqué sur Airbnb » (importé, motif inconnu). Seuls les blocages que vous qualifiez réduisent les nuits réservables |
| 3b — Synchronisation iCal Airbnb | Lien d'export conservé côté serveur comme un secret (jamais affiché en entier) ; lecture quotidienne + bouton « Synchroniser » ; aucun scraping, aucune connexion au compte Airbnb ; historique des synchronisations |
| 3c — Recoupement | Pour chaque nuit : déclarée par la conciergerie ? réservée ou bloquée sur Airbnb ? → écarts neutres : « nuits réservées sur Airbnb sans séjour déclaré », « séjour déclaré sans trace dans le calendrier », « nuits bloquées sur Airbnb sans séjour Agence déclaré » |
| 3d — Calendrier | Vue mensuelle (iPhone) : séjours par canal, blocages, nuits Airbnb, écarts ; vue liste ; saisie de blocage |
| 3e — Occupation | Taux d'occupation tenant compte des blocages qualifiés ; durée moyenne des séjours ; délai entre séjours |

**Décisions à valider**
- **D11 — Lien iCal** : vous le récupérez dans Airbnb (Calendrier → Disponibilités → Synchroniser les calendriers → **Exporter le calendrier**) et vous le saisissez vous-même dans l'application (écran Paramètres) ; il n'est jamais transmis dans la conversation.
- **D12 — Fréquence** : synchronisation automatique chaque jour à 6h + bouton manuel. *Recommandé.*
- **D13 — Nuits bloquées sur Airbnb** : non comptées comme occupées ni comme indisponibles tant que vous ne les avez pas qualifiées ; signalées « à vérifier » quand aucun séjour Agence ne les explique. *Recommandé.*

**Critères d'acceptation du Sprint 3**
1. Un blocage ne peut pas chevaucher un autre blocage ; une nuit à la fois bloquée et occupée compte comme occupée et est signalée.
2. Le taux d'occupation exclut les seules nuits bloquées qualifiées (usage propriétaire, travaux, non commercialisé) ; l'exemple de février du document 02 donne 23 / 9 / 39,1 %.
3. La synchronisation iCal est idempotente (relancée, elle ne duplique rien) et met à jour les dates modifiées ou supprimées sur Airbnb ; un lien invalide ou injoignable produit un message clair, sans effacer les données précédentes.
4. Le lien iCal n'apparaît ni dans les journaux, ni dans les réponses de l'API, ni dans Git.
5. Le recoupement est testé sur des cas chiffrés (séjour non déclaré, séjour déclaré absent, blocage Agence) et formulé en termes neutres.
6. Calendrier mensuel lisible sur iPhone (vérifié par capture à 390 px).

### Plan détaillé du Sprint 4 (lancé le 22/10/2026)

**Fichier de référence** : export « Réservations » d'Airbnb accessible au co-hôte (colonnes en français, montant « Revenus » en euros = montant revenant à l'hôte). Voir docs/10.

| Lot | Contenu |
|---|---|
| 4a — Adaptateur | Détection du format par les en-têtes (aucun format supposé), lecture tolérante (BOM, `;` ou `,`, montants `329,22 €`), adaptateur versionné et documenté (docs/adaptateurs-import.md) ; minimisation : prénom + initiale du nom, téléphone jamais lu |
| 4b — Import en deux temps | Dépôt → **prévisualisation** (nouvelle, rapprochée, dates différentes, déjà importée, ignorée, rejetée + motif) → totaux → **confirmation** → rapport ; fichier original conservé ; historique ; annulation d'un import confirmé tant que rien n'en dépend ; réimport sans doublon |
| 4c — Rapprochement | Séjour par séjour : dates Airbnb / déclarées, revenu Airbnb (€ et équivalent FCFA à la parité 655,957), montant déclaré, écart, taux implicite ; statuts : concordant, écart de change, écart de montant, dates différentes, non déclaré, déclaré absent d'Airbnb |
| 4d — Cohérence avec le tableau de bord | Les montants Airbnb (en €) ne s'ajoutent jamais aux montants déclarés : un séjour Airbnb pas encore déclaré est compté en nuits, et son revenu signalé « en attente de compte rendu » ; un compte rendu saisi ensuite se rattache au séjour importé |

**Critères d'acceptation du Sprint 4**
1. Le fichier réel `reservations.csv` est reconnu, prévisualisé et importé ; réimporté, il ne crée rien.
2. Le rapprochement retrouve exactement les constats du document 10 : 12 séjours concordants dont 11 aux mêmes dates (écart de change cumulé ≈ −4 660), le séjour d'U. en dates différentes (+59 104), 2 séjours de septembre non déclarés (≈ 211 179).
3. Un format inconnu, une colonne manquante, une date ou un montant illisible produisent un refus ou un rejet de ligne motivé, jamais une supposition.
4. Aucun double comptage : le revenu du tableau de bord est inchangé par l'import (4 679 389 sur oct. 2025 → sept. 2026) ; les nuits des séjours non déclarés sont comptées dans leur mois (taux non calculé tant que le mois n'est couvert par aucun compte rendu) et leur revenu signalé à part.
5. Un import confirmé peut être annulé tant qu'aucun compte rendu ne s'y est rattaché.
6. Écrans utilisables sur iPhone (capture à 390 px).

## Sprint 4 — Import CSV Airbnb et rapprochement
P1 : adaptateurs construits sur **vos fichiers réels** (exports Airbnb transmis par la conciergerie **et** relevés ou rapports de la conciergerie) · import du relevé bancaire des reversements (source `vérifié`) · contrôle de recoupement : nuits déclarées / nuits du calendrier co-hôte · prévisualisation · doublons · réservations connues · rejets corrigeables · rapport · historique · annulation d'import · rapprochement versement ↔ mouvements · écarts de versement et de change.
**Acceptation** : réimporter le même fichier crée 0 ligne ; la somme importée égale la somme du fichier (contrôle affiché) ; chaque ligne rejetée indique un motif lisible.

### Plan détaillé du Sprint 5 (proposé le 22/10/2026)

**Adaptation** : les contrôles existent déjà, mais dispersés (écarts des comptes rendus, rapprochement Airbnb, calendrier, justificatifs) et certains paramètres du contrat sont écrits dans le code (20 %, 10 607 130, 45 jours). Le Sprint 5 les **réunit dans un registre unique d'anomalies que vous pouvez traiter**, paramètre le contrat, et produit le **rapport mensuel**. La conciergerie ne fournissant aucune facture, l'OCR est reporté (D14).

| Lot | Contenu |
|---|---|
| 5a — Contrat paramétré | Conditions versionnées avec date d'effet : taux et base de commission, valeur d'investissement, délai du compte rendu, seuil d'accord préalable (vide tant que non convenu), tarifs convenus ; historique ; plus aucune valeur contractuelle dans le code |
| 5b — Registre des anomalies | Détection centralisée et rejouable sans doublon : écarts des comptes rendus, rapprochement Airbnb, écarts du calendrier, dépenses sans justificatif, doublons probables, dépense inhabituelle (médiane + 3 écarts absolus médians sur 12 mois, au moins 6 points), compte rendu en retard, solde non versé ; pour chacune : calcul détaillé, pièces liées, gravité ; **cycle de traitement** : ouverte → en discussion → justifiée / confirmée → close, avec votre commentaire |
| 5c — Rapport mensuel | Page et **PDF** : revenus, versements reçus, dépenses par catégorie, résultat estimé (mention « non fiscal »), occupation, coûts de conciergerie et de ménage, écarts, justificatifs manquants, dépenses à vérifier, solde dû ; fiabilité de chaque chiffre (vérifié / déclaré / estimé / manquant) |
| 5d — Points à discuter | Liste générée à partir des anomalies ouvertes, en termes neutres, copiable ; envoi à la conciergerie **seulement si vous le décidez** (brouillon relu, puis envoi depuis votre adresse) |

**Décisions à valider**
- **D14 — OCR reporté au Sprint 6** (ou abandonné) tant que la conciergerie ne transmet pas de factures. *Recommandé.*
- **D15 — Rapport mensuel** : page + PDF téléchargeable ; envoi automatique à vous seul le 15 de chaque mois. *Recommandé.*
- **D16 — Points à discuter** : brouillon d'e-mail à relire et envoyer vous-même depuis l'application ; jamais d'envoi automatique de ces points. *Recommandé.*

**Critères d'acceptation du Sprint 5**
1. Plus aucune donnée contractuelle dans le code : modifier une condition (avec date d'effet) change les calculs à partir de cette date seulement.
2. Les anomalies déjà connues apparaissent toutes dans le registre : écarts des n°1, 9 et 10 ; U. (dates) ; 2 séjours non déclarés (si l'import est fait) ; blocage du 10/12 au 10/01 non expliqué ; justificatifs manquants ; solde non versé ; compte rendu n°11 en retard.
3. Relancer la détection ne crée aucun doublon ; une anomalie justifiée ou close ne réapparaît pas tant que ses données ne changent pas.
4. Aucune anomalie n'est qualifiée de fraude ; chacune affiche son calcul et ses sources.
5. Le rapport PDF d'octobre 2025 reproduit les chiffres du tableau de bord à l'unité près, avec la mention « résultat d'exploitation estimé, non fiscal ».
6. Écrans lisibles sur iPhone (capture à 390 px).

## Sprint 5 — OCR, contrôle de la conciergerie, anomalies, rapport mensuel
P1 : contrat versionné · calcul théorique par séjour · 8 alertes avec calcul détaillé et cycle de traitement · rapport mensuel PDF avec « points à discuter ».
P2 : OCR (PDF texte + Tesseract) avec formulaire de validation · détection « dépense inhabituelle ».
**Acceptation** : l'exemple §2.5 lève exactement 2 alertes (commission +960, ménage +4 000) ; sans contrat, aucune alerte de commission, mais la mention « conditions non renseignées » ; l'OCR ne crée jamais de dépense sans clic sur « Valider ».

## Sprint 6 — Automatisation, exports, durcissement, recette
P1 : exports CSV/XLSX · contrôles nocturnes automatiques · revue de sécurité (en-têtes, dépendances, `pip-audit` / `npm audit`) · tests de bout en bout Playwright sur iPhone (WebKit) · nouveau test de restauration · recette des 11 critères de réussite.
P2 : notification par e-mail des nouvelles anomalies et des échecs de sauvegarde · page Santé.

### Plan détaillé du Sprint 6 (proposé le 23/10/2026)

| Lot | Contenu |
|---|---|
| 6a — Relevé Isocel dans Gmail | Lecture quotidienne (6 h 15) de la messagerie du propriétaire par IMAP, **en lecture seule** (dossier ouvert sans droit d'écriture), limitée aux expéditeurs `sys-ara@isoceltelecom.net` et `no-reply@fedapay.com`. Seuls la date, le montant, le compte et la date d'expiration sont conservés (pas le message). Reprise de l'historique au premier passage (13 rechargements attendus). Écran « Internet » : rechargements, coupures, rapprochement avec les lignes « Isocèl » des comptes rendus. Point à vérifier si le cumul déclaré dépasse le cumul des rechargements constatés |
| 6b — Exports | CSV (séparateur `;`, virgule décimale, UTF-8 avec BOM : s'ouvre directement dans Excel en français) et XLSX : dépenses, séjours, comptes rendus, historique mensuel, points à vérifier, rechargements internet |
| 6c — Notifications | E-mail au propriétaire seul : nouveau point « important », échec de sauvegarde, échec d'une tâche planifiée. Page Santé : dernière exécution de chaque tâche, dernière sauvegarde, espace disque |
| 6d — Durcissement | En-têtes de sécurité (CSP, HSTS, etc.) vérifiés ; `pip-audit` et `npm audit` dans la CI ; revue des droits et des journaux ; nouvelle restauration complète testée |
| 6e — Tests de bout en bout | Playwright en CI, moteur WebKit au format iPhone : connexion, saisie d'une dépense avec justificatif, import Airbnb, tableau de bord, rapport |
| 6f — Recette | Vérification des 11 critères de réussite du cahier des charges, preuve à l'appui pour chacun |

**Décisions à valider**
- **D17 — Accès Gmail** : réutilisation du mot de passe d'application Gmail déjà configuré pour les relances (choix du propriétaire, 23/10/2026) ; lecture seule, deux expéditeurs seulement ; aucune suppression, aucun marquage « lu ».
- **D18 — Règle de rapprochement internet** : comparaison **cumulée** (déclaré ≤ rechargé), pas mois par mois, car un rechargement fait en fin de période est souvent déclaré dans le compte rendu suivant (cas des n°9 et 10). *Recommandé.*
- **D19 — OCR reporté après le Sprint 6** (décision du propriétaire, 23/10/2026) : conservé, pas abandonné ; il sera traité dans un sprint ultérieur, quand la conciergerie transmettra des factures. Principe retenu : aide à la saisie, l'OCR propose et le propriétaire valide ; rien n'est enregistré sans « Valider ».
- **D20 — Notifications** au propriétaire seul, jamais à la conciergerie. *Recommandé.*

**Critères d'acceptation du Sprint 6**
1. Le premier relevé Gmail retrouve les 13 rechargements du document 11 ; relancé, il ne crée aucun doublon ; un mot de passe invalide ou une messagerie injoignable produit un message clair, sans effacer les données.
2. Le relevé n'ouvre la messagerie qu'en lecture seule (test) et ne lit que les deux expéditeurs autorisés.
3. Le rapprochement internet reproduit le document 11 : 135 000 déclarés pour 150 000 rechargés sur les n°1 à 10, aucun point à vérifier.
4. Chaque export s'ouvre dans Excel en français avec les montants exacts (somme identique au tableau de bord, au franc près).
5. Un échec de sauvegarde simulé déclenche un e-mail au propriétaire.
6. `pip-audit` et `npm audit` sans vulnérabilité haute ; en-têtes de sécurité présents (vérifiés sur la production).
7. Les tests Playwright WebKit iPhone passent en CI.
8. Restauration complète réussie sur une base temporaire, comptages identiques.
9. Les 11 critères de réussite sont vérifiés un à un, avec preuve.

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

## Sprint 7 — Présence (proposé le 23/10/2026, après la recette du Sprint 6)
Contrôle indépendant de l'occupation réelle : captures du calendrier de la caméra Tapo (palier de l'appartement ; points bleus = jours avec détection, environ 30 jours de recul), puis historique de la serrure Nuki quand elle sera posée.
- Solution **temporaire** en attendant la serrure Nuki (précision du propriétaire, 23/10/2026) : investissement minimal côté caméra. Captures le 1er (mois écoulé) et le 15 (mois en cours), rappel par e-mail ; jours cochés à la main sur un calendrier à côté de la capture (pas de lecture automatique de l'image) ; capture conservée comme justificatif.
- Le moteur (périodes, rapprochement, points à vérifier) est indépendant de la source : la Nuki l'alimentera ensuite sans rien refaire ; la saisie caméra pourra alors être abandonnée.
- Règle : jours avec détection regroupés en périodes (un jour vide toléré au milieu) ; 1 jour = passage, 2 jours = séjour possible, 3 jours et plus = séjour probable.
- Rapprochement avec les séjours déclarés, les réservations Airbnb, les blocages et les ménages ; points neutres « présence sans séjour déclaré » (important si ≥ 3 jours) et « séjour déclaré sans détection » (à vérifier).
- Précision du propriétaire (23/10/2026) : les séjours en famille seront **bloqués sur Airbnb** ; une période bloquée sur Airbnb explique donc une présence.
- Déjà relevé sur les captures du 23/10 : présences du 24/09 au 06/10 et du 17 au 21/10, sans réservation Airbnb connue ; à confronter au compte rendu n°11 (attendu).

### Plan détaillé du Sprint 7 (proposé le 23/10/2026)

| Lot | Contenu |
|---|---|
| 7a — Jours de présence | Table des jours observés par source (caméra aujourd'hui, Nuki demain) : présence détectée oui/non, capture justificative ; un jour sans capture est « non couvert », jamais « absent » |
| 7b — Saisie caméra | Plus → Présence : choix du mois, dépôt de la capture Tapo depuis l'iPhone, jours cochés à la main sur un calendrier à côté de l'image, validation ; reprise des captures du 23/10 (septembre et octobre) |
| 7c — Périodes et rapprochement | Regroupement des jours en périodes ; comparaison avec les séjours déclarés (comptes rendus), les réservations Airbnb et les blocages qualifiés ; superposition dans le calendrier de l'écran Séjours |
| 7d — Points à vérifier | « Présence sans séjour déclaré » et « séjour déclaré sans détection », formulations neutres, inclus dans le brouillon de points à discuter |
| 7e — Rappels | E-mail au propriétaire le 1er (capture du mois écoulé) et le 15 (mois en cours) |

**Décisions à valider**
- **D21 — Règle des périodes** : un jour vide toléré au milieu d'une période ; 1 jour = passage (ménage, visite : rien n'est signalé) ; 2 jours = séjour possible ; 3 jours et plus = séjour probable. *Recommandé.*
- **D22 — Ce qui explique une présence** : un séjour déclaré, ou un blocage que vous avez qualifié dans l'application (usage propriétaire, travaux). Un blocage Airbnb seul ne suffit pas, car son motif est inconnu (D13) : vous le qualifiez d'un geste quand il s'agit d'un séjour en famille. *Recommandé.*
- **D23 — Séjour déclaré sans détection** : signalé seulement si tous ses jours sont couverts par une capture, avec la gravité « à vérifier » (caméra éteinte ou carte pleine possibles). *Recommandé.*
- **D24 — Rappels** : le 1er et le 15 à 9 h, au propriétaire seul. *Recommandé.*

**Critères d'acceptation du Sprint 7**
1. Les captures du 23/10 donnent : 24/09 → 06/10 (13 jours, séjour probable) et 17/10 → 23/10 (7 jours, séjour probable). *Correction du 23/10 : la règle D21 validée (un jour vide toléré) rattache le 23/10 à la période du 17 au 21/10, le 22/10 étant observé sans détection ; la première rédaction le présentait à part.*
2. Avec les données actuelles, 2 points « présence sans séjour déclaré » (important) ; ils disparaissent si le compte rendu n°11 déclare des séjours sur ces dates ou si un blocage est qualifié « usage propriétaire ».
3. Un jour sans capture n'est jamais compté comme absence ; un séjour partiellement couvert n'est pas signalé.
4. Aucune formulation ne qualifie un écart de fraude (test).
5. Rappels envoyés le 1er et le 15 au seul propriétaire (test).
6. Le moteur accepte une seconde source : un test avec une source « nuki » simulée donne les mêmes périodes.
7. Écrans lisibles sur iPhone (parcours Playwright ajouté).


## Sprint 8 — Réception des comptes rendus par e-mail (proposé le 24/10/2026)

Constat (messagerie du propriétaire, lecture seule) : les comptes rendus arrivent de l'adresse de la conciergerie avec des objets « Point N », « Point 1 Zogbo », « Point Zogbo », pièce jointe PDF ou zip ; dernier reçu le 03/10/2026 (comptes rendus jusqu'au n°10) ; aucun envoi depuis.

| Lot | Contenu |
|---|---|
| 8a — Relevé | Chaque matin, avec le relevé Isocel (même accès IMAP en lecture seule) : messages de l'adresse de la conciergerie, authentifiés par Gmail ; rien n'est modifié ni marqué « lu » |
| 8b — Courrier de la conciergerie | Écran listant les messages reçus (date, objet, pièces jointes) ; pièces jointes conservées comme justificatifs « rapport de la conciergerie » (zip décompressé de façon sûre : PDF, Word, Excel, images seulement, tailles limitées) ; reprise des messages déjà reçus (Points 1 à 6, Point 1 Zogbo, Point Zogbo) |
| 8c — Notification et relance | E-mail au propriétaire : « compte rendu reçu le …, à saisir » ; la relance automatique s'arrête dès réception |
| 8d — Rattachement | Lors de la saisie d'un compte rendu, choix du message d'origine : ses pièces jointes deviennent les justificatifs du compte rendu |

**Décisions à valider**
- **D25 — Expéditeur surveillé** : l'adresse de la conciergerie déjà configurée pour les relances ; messages authentifiés uniquement.
- **D26 — Compte rendu reçu** : message de la conciergerie avec pièce jointe (PDF, Word, Excel, image ou zip). Sans pièce jointe : « message de la conciergerie », notifié, sans arrêter la relance. *Recommandé.*
- **D27 — Relance** : suspendue dès qu'un compte rendu est reçu après la fin de la dernière période, même avant sa saisie ; une nouvelle échéance repart de la période suivante. *Recommandé.*
- **D28 — Contenu** : les montants ne sont pas lus automatiquement (OCR reporté, D19) ; la saisie reste faite par le propriétaire (ou avec l'aide de Claude), le document d'origine restant joint. *Recommandé.*

**Critères d'acceptation**
1. La reprise retrouve les 8 messages déjà reçus (Points 1 à 6, Point 1 Zogbo, Point Zogbo) et leurs pièces jointes ; rejouée, sans doublon.
2. Un nouveau message de la conciergerie avec pièce jointe déclenche la notification et suspend la relance (test) ; un faux expéditeur ou un message non authentifié est ignoré (test).
3. Lecture seule de la messagerie vérifiée (test, et message non lu resté non lu en production).
4. Un zip contenant un fichier non autorisé ou trop volumineux est refusé sans rien enregistrer d'autre que le signalement (test).
5. Écran lisible sur iPhone (parcours Playwright).

## Sprint 9 — Accès en lecture seule pour un cabinet d'audit ou comptable (lancé le 27/10/2026)

Besoin : donner à un cabinet un accès en consultation, sans aucune possibilité de modification ni d'administration. Lancé avant le Sprint 8, qui attend toujours la validation de D25 à D28.

| Lot | Contenu |
|---|---|
| 9a — Rôle | Rôle `lecteur` à côté du `proprietaire` (migration 0012). Contrôle central côté serveur (`api/deps.py`) : toute requête de modification d'un lecteur est refusée (403) et journalisée (`lecteur_refus`), sauf déconnexion et changement de son propre mot de passe. *Depuis le 08/11/2026 : lectures en **liste blanche*** (`LECTURES_PERMISES_LECTEUR`) : une route ajoutée plus tard reste fermée au cabinet tant qu'elle n'y est pas inscrite (test qui parcourt toutes les routes) |
| 9b — Données privées (D29) | Masquées au lecteur : présence (écrans, captures, points du calendrier), relevé internet (écran, export), santé, réglage du calendrier Airbnb ; les anomalies « présence » et « internet » sont retirées de la liste, de l'export et du rapport mensuel |
| 9c — Comptes | **Écran « Plus → Accès du cabinet »** (demandé le 27/10/2026) : créer, prolonger, révoquer, réactiver (accès révoqué ou expiré, même identifiant) et nouveau mot de passe — *ajoutés le 27/10/2026*. Créer, prolonger ou réactiver redemande le mot de passe du propriétaire ; mot de passe du cabinet généré, affiché une seule fois ; e-mail au propriétaire à chaque création ; révocation immédiate (sessions fermées). Expiration obligatoire, un an au plus. Mêmes opérations en ligne de commande (`creer-lecteur`, `prolonger-lecteur`, `revoquer-lecteur`, `lister-comptes`) |
| 9d — Double authentification | ~~Code TOTP à 6 chiffres exigé à chaque connexion d'un lecteur~~ : **retirée le 27/10/2026** à la demande du propriétaire (migration 0013 : clé et colonnes supprimées). Le cabinet se connecte avec son identifiant et son mot de passe (généré, ≈ 115 bits) |
| 9e — Écran | Bandeau « Accès en lecture seule — cabinet, jusqu'au … » ; boutons de saisie, d'import, d'annulation, de blocage et de message masqués ; pages privées renvoyées vers l'accueil |

**Décisions (validées le 27/10/2026)**
- **D29 — Périmètre** : le cabinet voit comptes rendus, séjours, dépenses et justificatifs, loyer, contrat, régularisation, points à vérifier, tableau de bord, rapport mensuel et exports ; la présence et le relevé internet restent privés.
- **D30 — Exports** : autorisés (CSV, Excel, PDF), chaque téléchargement est journalisé avec le compte du cabinet.
- **D31 — Double authentification** : ~~obligatoire pour les lecteurs~~ **retirée le 27/10/2026** (décision du propriétaire). Risque accepté : le mot de passe seul suffit à consulter les données ; s'il fuit, l'accès est ouvert jusqu'à sa révocation. Compensations : mot de passe généré et long, blocage après 5 échecs, expiration, journal des accès, révocation immédiate, e-mail à chaque création.
- **D32 — Durée** : accès limité à la mission (date d'expiration obligatoire, un an au plus), prolongeable.

**Critères d'acceptation**
1. Chaque route de modification refuse un lecteur (test qui parcourt toutes les routes), sans rien écrire d'autre que le refus au journal.
2. Un compte expiré ou révoqué ne peut plus se connecter, et sa session en cours est coupée (test).
3. Le journal montre les connexions, consultations de justificatifs, exports et refus du cabinet.
4. Présence et internet invisibles pour le lecteur, y compris dans les anomalies, le calendrier et les exports (test).
5. Écran en lecture seule lisible sur iPhone (parcours Playwright « cabinet »).
