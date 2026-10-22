# 2. Règles de calcul financier

> Ces règles sont la référence du code. Chaque exemple chiffré ci-dessous deviendra un test automatisé (`backend/tests/test_regles_calcul.py`).
> Les chiffres sont **des exemples pédagogiques**, pas vos données. Les vrais taux de frais Airbnb seront lus dans vos exports.

## 2.1 Les quatre dates (ne jamais les confondre)

| Date | Exemple | Sert à |
|---|---|---|
| Date de réservation | Le voyageur réserve le 02/01 | Délai de réservation (statistique) |
| Dates de séjour (nuits) | Du 29/01 au 03/02 | Revenus, résultat, occupation |
| Date de facture ou de dépense | Facture ménage du 03/02 | Rattachement par défaut d'une charge |
| Date de paiement ou de versement | Virement reçu le 31/01 | Trésorerie uniquement |

**Convention de nuit** : la nuit du jour J est la nuit de J à J+1. Un séjour du 29/01 au 03/02 compte 5 nuits : 29, 30 et 31 janvier, 1er et 2 février. Le jour de départ n'est jamais une nuit.

## 2.2 Définitions des 8 agrégats

| # | Agrégat | Définition | Source | Rattachement mensuel |
|---|---|---|---|---|
| 1 | **Revenu brut de réservation** | Nuitées + frais de ménage payés par le voyageur, **hors** frais de service voyageur et **hors** taxes de séjour collectées pour l'État | Mouvements `hebergement` et `menage_voyageur` | Prorata des nuits |
| 2 | **Revenu net Airbnb** | Revenu brut − frais de service hôte − taxes retenues ± ajustements − remboursements | Somme de tous les mouvements sauf `taxe_sejour_collectee` | Prorata des nuits |
| 3 | **Versements Airbnb** | Montants effectivement versés par Airbnb | Table `payout` (payeur = airbnb) | Date du versement |
| 4 | **Coûts de conciergerie** | Commission + frais fixes + prestations facturées par la conciergerie, **hors ménage** (suivi à part) | Dépenses du fournisseur « conciergerie » | Voir §2.3 |
| 5 | **Charges d'exploitation** | Dépenses non annulées de nature `exploitation`, avoirs déduits | Table `expense` | Voir §2.3 |
| 6 | **Résultat d'exploitation estimé** | (2) − (5) | Calcul | Mois |
| 7 | **Investissements et travaux** | Dépenses de nature `investissement` (mobilier, climatiseur, rénovation…) | Table `expense` | Date de la dépense. **Hors résultat** |
| 8 | **Trésorerie de l'activité** | Encaissements reçus − décaissements payés (y compris investissements) | Dates de paiement et de réception | Date de paiement |

**Règle anti double comptage n°1.** Le revenu net Airbnb (2) contient déjà les frais Airbnb. Une dépense de catégorie « Frais Airbnb » est donc réservée aux frais **absents** des relevés (cas rare). Si elle est liée à une réservation dont les frais sont déjà importés, l'application bloque l'enregistrement avec un message explicatif.

**Règle anti double comptage n°2.** Le brut (1), le net (2) et les versements (3) sont **trois mesures du même argent**. Ils ne s'additionnent jamais. Le tableau de bord les présente côte à côte, jamais en somme.

**Règle n°3 (taxes de séjour).** Les taxes collectées par Airbnb pour le compte de l'État sont un flux de passage. Elles sont affichées pour information mais n'entrent ni dans le revenu ni dans le résultat.

## 2.3 Rattachement des charges à un mois (ordre de priorité)

1. **Période couverte renseignée** (ex. électricité du 01/01 au 28/02) : répartition au prorata des jours.
2. **Liée à une réservation** (commission, ménage, consommables d'un séjour) : même prorata que les nuits du séjour, pour que la marge de chaque séjour reste cohérente.
3. **Sinon** : date de la dépense.

## 2.4 Arrondis et devises

- XOF : 0 décimale. EUR : 2 décimales (table `currency.minor_units`).
- Calculs en `Decimal` exact. Les arrondis n'interviennent qu'à la répartition et à l'affichage (arrondi au plus proche, demi vers le haut).
- **Répartition sans perte (méthode du plus fort reste)** : 100 000 XOF répartis sur 3 nuits donnent 33 334 + 33 333 + 33 333. La somme est toujours exacte.
- Aucune conversion implicite. Un total qui mélange plusieurs devises est affiché **par devise**. Une conversion n'est faite qu'avec un taux enregistré et documenté (`exchange_rate`, source et date).
- Information utile : la parité EUR/XOF est **fixe** (1 EUR = 655,957 XOF, garantie par le Trésor français). Le taux appliqué par Airbnb ou par la banque peut néanmoins s'en écarter. L'écart est alors présenté comme un **écart de change** et n'est jamais imputé à la conciergerie.

## 2.5 Exemple chiffré complet

### Données

**Séjour A**, du 29/01/2026 au 03/02/2026 : 5 nuits (3 en janvier, 2 en février).

| Mouvement | Montant |
|---|---:|
| Hébergement 5 × 30 000 | 150 000 |
| Ménage payé par le voyageur | 10 000 |
| **(1) Revenu brut** | **160 000** |
| Frais de service hôte (exemple 3 %) | −4 800 |
| **(2) Revenu net Airbnb** | **155 200** |

Conditions de conciergerie **(exemple, à remplacer par votre contrat)** : commission de 20 % du revenu net Airbnb, ménage à 8 000 par séjour, tolérance de 100 XOF.

Autres dépenses : électricité 25 000 (période 01/01 → 31/01, payée le 20/01), internet 20 000 (janvier, payé le 05/01), climatiseur 350 000 (investissement, payé le 15/01).

### Répartition du séjour A (prorata 3/5 et 2/5)

| | Total | Janvier | Février |
|---|---:|---:|---:|
| Hébergement | 150 000 | 90 000 | 60 000 |
| Ménage voyageur | 10 000 | 6 000 | 4 000 |
| Frais hôte | −4 800 | −2 880 | −1 920 |
| **Net Airbnb** | **155 200** | **93 120** | **62 080** |
| Commission facturée | 32 000 | 19 200 | 12 800 |
| Ménage facturé | 12 000 | 7 200 | 4 800 |

### Contrôles conciergerie (séjour A)

| Contrôle | Théorique | Facturé | Écart | Alerte |
|---|---:|---:|---:|---|
| Commission 20 % × 155 200 | 31 040 | 32 000 | **+960** | Oui (> tolérance de 100) |
| Ménage | 8 000 | 12 000 | **+4 000** | Oui |

L'alerte affiche le calcul, la version du contrat appliquée et les pièces jointes. Formulation : « Commission facturée supérieure de 960 FCFA au montant calculé selon les conditions en vigueur au 29/01/2026. »

### Résultat d'exploitation estimé — janvier 2026

| Ligne | Montant |
|---|---:|
| Revenu net Airbnb (séjour A, 3/5) | 93 120 |
| Commission (3/5) | −19 200 |
| Ménage (3/5) | −7 200 |
| Électricité | −25 000 |
| Internet | −20 000 |
| **Résultat d'exploitation estimé** | **21 720** |
| *Climatiseur (investissement, hors résultat)* | *350 000* |

### Trésorerie — janvier 2026, scénario 1 : Airbnb vous paie directement

Airbnb verse environ 24 h après l'arrivée. Le versement de 155 200 est reçu le 31/01. Commission et ménage sont payés à la conciergerie en février.

| | Montant |
|---|---:|
| Encaissement : versement Airbnb | +155 200 |
| Électricité, internet | −45 000 |
| Climatiseur | −350 000 |
| **Trésorerie de janvier** | **−239 800** |

Le résultat est positif (+21 720) et la trésorerie négative (−239 800) : ce n'est pas une erreur. C'est précisément la distinction demandée.

### Scénario 2 : la conciergerie encaisse puis vous reverse

Airbnb verse 155 200 à la conciergerie. Celle-ci retient 32 000 + 12 000 et vous reverse **111 200** le 10/02.
- Résultat : **identique** au scénario 1 (les charges sont les mêmes).
- Trésorerie : encaissement de 111 200 en février. Commission et ménage ont pour moyen de paiement « retenu sur reversement » : ils **ne sont pas** comptés une seconde fois en décaissement.
- Contrôle : reversement attendu = 155 200 − 32 000 − 12 000 = 111 200. Si 105 000 seulement est reçu, une alerte signale un **écart de −6 200**.

### Variante en devises

Si Airbnb verse en EUR sur un compte français : 155 200 XOF ÷ 655,957 = **236,60 EUR** à parité. Un versement réel de 235,80 EUR produit un écart de change de −0,80 EUR (environ −525 XOF), classé « change » et non « conciergerie ».

## 2.6 Occupation — règles et exemple (février 2026)

| Indicateur | Règle |
|---|---|
| Nuits calendaires | Nombre de jours du mois |
| Nuits bloquées | Nuits couvertes par un blocage (usage propriétaire, travaux, non commercialisé) **et non occupées** |
| Nuits hors commercialisation | Avant la date de mise en location ou après son arrêt |
| Nuits réservables | Calendaires − bloquées − hors commercialisation |
| Nuits occupées | Nuits des séjours **non annulés**, découpées aux bornes du mois (pas de double comptage) |
| Taux d'occupation | Occupées ÷ réservables × 100. Si réservables = 0 : « non calculable » |
| Nombre de séjours | Séjours dont **l'arrivée** tombe dans la période (chaque séjour compté une seule fois) |
| Durée moyenne | Nuits totales de ces séjours ÷ leur nombre |
| Prix moyen par nuit occupée (ADR) | Revenu d'hébergement rattaché (hors ménage) ÷ nuits occupées |
| Revenu net par nuit occupée | Revenu net Airbnb rattaché ÷ nuits occupées |
| Revenu par nuit disponible (RevPAR) | Revenu d'hébergement rattaché ÷ nuits réservables |

**Cas particuliers**
- Une nuit à la fois bloquée et occupée est comptée **occupée** et lève une alerte « incohérence calendrier ».
- Un séjour annulé ne consomme aucune nuit. Ses nuits restent réservables. Une indemnité d'annulation éventuelle est rattachée à la date d'annulation.
- **Couverture des données** : un mois est « couvert » si un import Airbnb couvre la période, ou si vous l'avez déclaré complet. Sinon, tous ses indicateurs affichent « données insuffisantes », jamais 0 %.

**Exemple** : février 2026, 28 nuits. Blocage travaux du 20/02 au 25/02 (5 nuits). Séjour A (nuits des 1er et 2 février). Séjour C du 10/02 au 17/02 (7 nuits, 32 000 par nuit). Séjour D du 25/02 au 27/02 **annulé**.

| Indicateur | Valeur |
|---|---|
| Réservables | 28 − 5 = **23** |
| Occupées | 2 + 7 = **9** (D exclu) |
| Taux | 9 ÷ 23 = **39,1 %** (et non 9 ÷ 28 = 32,1 %) |
| Séjours (arrivées en février) | **1** (C). A est compté en janvier |
| ADR | (60 000 + 224 000) ÷ 9 = **31 556 FCFA** |
| RevPAR | 284 000 ÷ 23 = **12 348 FCFA** |

## 2.7 Contrôles de la conciergerie — formules

| Alerte | Calcul |
|---|---|
| Commission excessive | facturée − (taux × base selon la version de contrat en vigueur à la date de référence) > tolérance |
| Ménage hors tarif | ménage facturé pour le séjour ≠ tarif convenu (± tolérance), ou plusieurs ménages pour un même séjour |
| Facture sans justificatif | dépense non annulée sans document lié, plus de N jours après sa date |
| Intervention sans motif | dépense de la conciergerie sans réservation liée ni commentaire, hors prestations incluses ou facturables listées au contrat |
| Seuil de validation | montant TTC > seuil du contrat, sans mention « validé par le propriétaire » |
| Doublon probable | même fournisseur + même n° de facture ; ou même fournisseur, même montant, dates à ± 7 jours ; ou fichier identique (SHA-256) |
| Écart de versement | versement reçu − versement attendu ≠ 0 (au-delà de la tolérance) |
| Dépense inhabituelle | montant > médiane + 3 × écart absolu médian des 12 derniers mois de la même catégorie (au moins 6 points d'historique, sinon pas d'alerte) |

La **base de commission** et la **date de référence** (arrivée, départ ou versement) sont paramétrées dans le contrat. Rien n'est supposé : sans contrat saisi, les contrôles de commission affichent « conditions non renseignées ».
