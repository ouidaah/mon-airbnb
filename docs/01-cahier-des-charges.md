# 1. Cahier des charges fonctionnel

## 1.1 Périmètre et acteurs

- **Utilisateur unique** : le propriétaire. Il n'y a ni inscription, ni rôles multiples, ni accès conciergerie dans la v1. *Complément du 27/10/2026 (Sprint 9) : comptes en lecture seule pour un cabinet d'audit ou comptable, créés depuis l'écran « Accès du cabinet » (ou en ligne de commande), avec expiration, sans double authentification ; toujours aucun accès pour la conciergerie.*
- **Un logement** au Bénin. Le modèle accepte plusieurs logements (`property_id` partout) sans que l'interface en dépende : extension gratuite si un second bien arrive.
- **Devise de référence** : XOF (franc CFA BCEAO, 0 décimale). Les autres devises (EUR notamment) sont stockées telles quelles et ne sont jamais converties implicitement.
- **Hors périmètre v1** : comptabilité ou fiscalité certifiée, déclarations fiscales (Bénin ou France), scraping Airbnb, accès de la conciergerie, application mobile native (une PWA responsive suffit sur iPhone).

## 1.2 Principes transverses (non négociables)

1. **Rien n'est inventé.** Une donnée absente s'affiche « non renseigné » ou « données insuffisantes », jamais 0 et jamais une estimation silencieuse.
2. **Quatre niveaux de fiabilité** sont étiquetés partout : `vérifié` (relevé bancaire du propriétaire, export Airbnb brut ou justificatif original), `déclaré` (chiffre fourni par la conciergerie, non recoupé), `estimé` (calcul ou prorata), `manquant`. Le propriétaire est co-hôte **sans accès aux revenus** et la conciergerie encaisse les versements Airbnb : les revenus sont donc `déclaré` tant qu'ils ne sont pas recoupés.
3. **Aucune suppression silencieuse.** Annulation avec motif, journal avant/après et version.
4. **Aucun automatisme définitif.** L'OCR et les imports passent toujours par une prévisualisation, puis une validation explicite.
5. **Ton neutre dans les contrôles.** Une anomalie est un « écart à vérifier », jamais une « fraude ».
6. **Chaque indicateur a une définition** consultable (icône ⓘ), avec sa formule et ses sources.

## 1.3 Modules et exigences

### M1. Authentification et sécurité (Sprint 1, durcissement au Sprint 6)
- Connexion par identifiant et mot de passe (Argon2id). Pas de page d'inscription.
- Compte administrateur créé **en ligne de commande sur le serveur**, mot de passe saisi de façon masquée (voir architecture §4.5).
- Session côté serveur, cookie `HttpOnly`, `Secure`, `SameSite=Strict`, expiration après 30 minutes d'inactivité et 7 jours au maximum (paramétrable).
- Limitation des tentatives : 5 échecs, puis blocage progressif. S'y ajoute `limit_req` côté Nginx.
- Changement de mot de passe et déconnexion de toutes les sessions.
- *Option recommandée* : double authentification TOTP (application Authenticator sur iPhone, gratuite). Voir décision D8.
- Journal des actions sensibles : connexions réussies ou échouées, création, modification ou annulation de données financières, imports, changements de contrat, exports, téléchargements de justificatifs.

### M2. Référentiels (Sprint 1)
- **Logement** : nom, adresse, fuseau `Africa/Porto-Novo`, **charges à la charge du voyageur** (ex. électricité par compteur prépayé SBEE : aucune alerte « charge manquante » pour ces postes), devise par défaut, date de début de commercialisation, identifiant d'annonce Airbnb.
- **Catégories de dépenses** : les 14 catégories initiales, modifiables, avec sous-catégories possibles. Chaque catégorie a une **nature** : `exploitation` (entre dans le résultat), `investissement` (hors résultat, dans la trésorerie) ou `hors résultat` (ex. remboursement d'un dépôt). Une catégorie déjà utilisée ne peut pas être supprimée, seulement désactivée.
- **Fournisseurs et bénéficiaires** : nom, type (conciergerie, artisan, fournisseur, administration, autre), contact, détection de doublons par nom normalisé.

### M3. Dépenses (Sprint 1)
Champs : ceux de l'énoncé §6, plus quatre ajouts justifiés :
- **Période couverte** (début et fin, facultative) : une facture d'électricité payée en mars couvre peut-être janvier et février. Sans ce champ, le résultat mensuel est faussé.
- **N° de facture** : indispensable pour la détection de doublons.
- **Moyen de paiement** : espèces, virement, Mobile Money (MTN MoMo, Moov), carte, chèque, **retenu sur reversement** (la conciergerie se paie sur l'argent qu'elle vous reverse), autre.
- **Avoir** : case à cocher pour un remboursement fournisseur (montant porté en négatif dans les calculs).

Règles :
- Statuts : `à payer` → `payé` (date de paiement obligatoire), `à vérifier`, `annulé` (motif obligatoire, ligne conservée et exclue des calculs).
- HT + taxes = TTC lorsque les deux sont saisis. Sinon, seul le TTC fait foi.
- La catégorie « Frais Airbnb » déclenche un avertissement si la réservation liée contient déjà des frais importés (risque de double comptage).
- Modification : contrôle de version (pas d'écrasement concurrent) et différences enregistrées dans le journal.
- Liste filtrable (période, catégorie, fournisseur, statut, « sans justificatif », « à vérifier ») avec totaux.

### M4. Justificatifs (Sprint 1, OCR au Sprint 5)
- Dépôt de PDF, JPG, PNG et HEIC (photos iPhone, converties en JPG à l'import). Taille maximale de 15 Mo. Type vérifié par la signature binaire du fichier, pas seulement par l'extension.
- Stockage hors de la racine web, sous un nom aléatoire. L'empreinte SHA-256 permet de détecter un même fichier déposé deux fois.
- Consultation uniquement via l'API authentifiée. Un justificatif peut être lié à plusieurs dépenses (facture groupée) et une dépense peut avoir plusieurs justificatifs.
- Prise de photo directe depuis l'iPhone (`<input capture>`).

### M5. Réservations et revenus (Sprint 1 pour la saisie, Sprint 3 pour le calendrier)
Trois objets distincts, conformément à l'énoncé :
- **Réservation** : le séjour (dates, nuits, statut, code de confirmation Airbnb).
- **Mouvements financiers** : les lignes d'argent rattachées à une réservation (hébergement, ménage facturé au voyageur, frais de service hôte, taxes retenues, ajustement, remboursement, indemnité d'annulation…), chacune avec un signe, une date et une source.
- **Versement** : l'argent effectivement versé par Airbnb, la conciergerie ou un voyageur direct, éventuellement reçu en banque à une autre date, pour un autre montant ou dans une autre devise.

Le **formulaire « Revenu »** de l'énoncé §7 est une vue de saisie qui crée la réservation, ses mouvements et, si renseigné, son rattachement à un versement. Le montant net attendu est **calculé** et non saisi, ce qui évite les incohérences. Le « montant réellement reçu » provient du versement rattaché.

Statuts de revenu affichés : `prévisionnel` (séjour futur), `à recevoir`, `partiellement reçu`, `reçu`, `annulé`, `remboursé`. Ils sont **déduits** des données (dates, versements, remboursements). L'utilisateur ne les saisit pas, sauf en cas de forçage motivé.

### M6. Calendrier et occupation (Sprint 3)
- Vue mensuelle utilisable sur iPhone, et vue liste. Les séjours, blocages et annulations ont chacun leur couleur.
- **Blocages** : usage propriétaire, travaux, non commercialisé, autre. Saisie manuelle ou import iCal.
- Indicateurs mensuels de l'énoncé §8, calculés selon les règles §2.6. Un mois sans données couvertes affiche « données insuffisantes ».
- Contrainte : deux séjours non annulés ne peuvent pas se chevaucher. Un import qui le tenterait est rejeté et expliqué.

### M7. Tableau de bord (Sprint 2, enrichi au Sprint 3)
- Filtres : mois, année, période libre. Comparaison avec la période précédente et avec N-1.
- Les 15 widgets de l'énoncé §9. Chacun indique sa définition, sa fiabilité (certain, estimé ou partiel) et un lien vers les lignes qui le composent (*drill-down*).
- Graphiques : revenus et dépenses par mois, résultat, occupation, répartition par catégorie, coûts de gestion (conciergerie + ménage) en % du revenu net.
- État vide explicite : « Aucune donnée pour cette période. Commencez par importer votre historique Airbnb ou saisir une réservation. »
- **Aucune donnée fictive.** Un éventuel jeu de démonstration n'existe que dans une base séparée, avec un bandeau « DÉMONSTRATION » permanent.

### M8. Import Airbnb (Sprint 4)
Parcours : dépôt → détection de l'adaptateur → validation des colonnes → prévisualisation (lignes nouvelles, doublons, réservations déjà connues et mises à jour, lignes rejetées avec motif) → totaux qui seront importés → confirmation → rapport.
- **Adaptateurs documentés**, construits à partir de **vos vrais fichiers**. Je ne suppose aucun format. Variantes attendues : langue FR/EN des en-têtes, séparateur `,` ou `;`, décimales `.` ou `,`, formats de date, colonnes présentes ou absentes.
- Fichier original conservé. Clé d'unicité par ligne pour empêcher un double import, même si le fichier est réimporté.
- Correction d'une ligne rejetée dans l'interface, puis nouvelle validation.
- Historique des imports, avec annulation d'un import entier (retour en arrière transactionnel) tant qu'aucune donnée n'en dépend.
- **Sans scraping, sans API non officielle.** L'API Airbnb est réservée aux partenaires logiciels agréés : un particulier n'y a pas accès.

### M9. Rapprochement (Sprint 4)
- Versement ↔ mouvements : un versement regroupe *n* réservations, et une réservation peut avoir *n* mouvements répartis sur plusieurs versements.
- Rapprochement automatique proposé (code de référence, puis montant et date), toujours **validé** par l'utilisateur.
- Écarts : attendu par rapport au versé (côté Airbnb), versé par rapport au reçu en banque (change, frais bancaires).

### M10. Contrôle de la conciergerie (Sprint 5)
- Contrat versionné : conditions avec date d'effet, jamais modifiées rétroactivement (toute modification crée une nouvelle version). Le PDF du contrat est joint.
- Pour chaque réservation : commission théorique selon la version de conditions applicable, comparée à la commission facturée ou retenue. Même principe pour le ménage.
- Les 8 alertes de l'énoncé §10. Chacune affiche le **calcul détaillé**, les pièces liées et un statut de traitement (ouverte → en discussion → justifiée ou confirmée → close, avec commentaire).
- Tolérance d'arrondi paramétrable, pour éviter les fausses alertes.

### M11. OCR (Sprint 5)
- Moteur gratuit et local : extraction du texte natif des PDF numériques (pdfplumber), sinon Tesseract en français.
- Champs extraits **pré-remplis** dans le formulaire de dépense, avec un niveau de confiance. Rien n'est enregistré sans clic sur « Valider ».
- Interface `OcrEngine` permettant de brancher plus tard un moteur payant (voir risques).

### M12. Rapports et exports (Sprint 5 pour le rapport, Sprint 6 pour les exports)
- Rapport mensuel PDF reprenant les 10 rubriques de l'énoncé §13, avec mention « Résultat d'exploitation estimé, non certifié, sans valeur fiscale ».
- **Points à discuter avec la conciergerie** : liste générée à partir des anomalies ouvertes et des justificatifs manquants, rédigée en termes neutres, que l'on peut copier et envoyer.
- Exports CSV (UTF-8 avec BOM, séparateur `;` pour Excel FR) et XLSX de toutes les tables.

### M13. Exploitation (Sprints 0 et 6)
- Sauvegarde quotidienne de la base et des justificatifs, chiffrée et copiée hors du VPS. Restauration documentée **et testée**.
- Page « Santé » : date de la dernière sauvegarde, espace disque, version, migrations appliquées.

## 1.4 Exigences non fonctionnelles

| Exigence | Cible |
|---|---|
| Responsive | Utilisable sur un iPhone de 375 px de large ; installable sur l'écran d'accueil (PWA) |
| Performance | Tableau de bord sur 5 ans d'historique en moins de 1 s |
| Exactitude | Montants en `NUMERIC` et `Decimal`, aucun `float`. Tests chiffrés sur chaque formule |
| Langue | Interface en français, formats `1 234 567 FCFA` et `21/10/2026` |
| Données personnelles | Minimisation : prénom ou initiale du voyageur seulement, pas de téléphone ni d'adresse |
| Disponibilité | Usage personnel : une interruption de quelques minutes lors des déploiements est acceptable |
