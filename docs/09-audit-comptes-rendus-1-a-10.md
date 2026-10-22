# 9. Audit des comptes rendus n°1 à 10 (06/10/2025 → 07/09/2026)

> Sources : `exemples/zogbo (1).zip` (10 fichiers Word) et les PDF n°1 à 6. Les PDF 2 à 6 sont identiques aux fichiers Word ; **le n°1 existe en deux versions différentes** (voir §9.2).
> Recalcul indépendant de chaque ligne. Voyageurs désignés par leur initiale. Ton neutre : un écart est un point à vérifier.
> Toutes les données sont **déclarées** par la conciergerie : aucune n'est encore recoupée avec Airbnb ou avec un relevé bancaire.

## 9.1 Synthèse

| Indicateur (10 comptes rendus) | Valeur |
|---|---:|
| Chiffre d'affaires déclaré | **4 679 389 FCFA** |
| Charges déclarées | 652 943 (14,0 % du CA) |
| Commissions KEVIN GROUP | 805 287 (17,2 % du CA) |
| **Parts revenant aux propriétaires (Σ « Total 2 »)** | **3 221 158 FCFA** (≈ 4 911 €) |
| **Reçu par le propriétaire** | **0** |
| Séjours / nuits occupées | 23 séjours / 201 nuits |
| Occupation du 10/10/2025 au 07/09/2026 | **60,5 %** (201 / 332 nuits) |

**Le solde dû au propriétaire s'élève à environ 3,2 millions de FCFA d'après les propres chiffres de la conciergerie**, hors période postérieure au 07/09/2026 (aucun compte rendu reçu depuis). Le montant exact dépend de la version retenue du compte rendu n°1 (3 221 158 ou 3 197 318).

## 9.2 Contrôle arithmétique, compte rendu par compte rendu

| N° | Période | CA | Charges | Commission | Part propriétaire | Verdict |
|---|---|---:|---:|---:|---:|---|
| 1 | 06/10 → 05/11/25 | 506 315 | 54 057 | 90 451 | 361 806 | ⚠️ voir ci-dessous |
| 2 | 05/11 → 05/12/25 | 271 455 | 17 700 | 50 751 | 203 004 | ✅ |
| 3 | 05/12 → 10/01/26 | 654 085 | 48 179 | 121 181 | 484 725 | ✅ |
| 4 | 10/01 → 05/02/26 | 406 650 | 71 600 | 67 010 | 268 040 | ✅ |
| 5 | 05/02 → 08/03/26 | 356 934 | 126 712 | 46 044 | 184 178 | ✅ |
| 6 | 08/03 → 05/04/26 | 345 000 | 41 600 | 60 680 | 242 720 | ✅ |
| 7 | 05/04 → 05/05/26 | 480 000 | 39 200 | 88 160 | 352 640 | ✅ (montant SONEB laissé vide) |
| 8 | 05/05 → 05/06/26 | 169 674 | 47 636 | 24 407 | 97 631 | ✅ |
| 9 | 05/06 → 05/07/26 | 465 580 | 49 800 | 83 156 | 332 624 | ✅ (ligne cumulée fausse, voir §9.3) |
| 10 | 18/07 → 19/08/26 | 1 023 696 | 156 459 | 173 447 | 693 790 | ✅ (ligne cumulée fausse, voir §9.3) |
| | **Total** | **4 679 389** | **652 943** | **805 287** | **3 221 158** | |

**Les calculs de chaque période sont justes** : commission = 20 % × (CA − charges), arrondie à l'unité inférieure. Les écarts d'1 FCFA sont des arrondis sans importance.

**Compte rendu n°1 : deux versions différentes**

| | PDF (reçu en premier) | Word (dans le zip) |
|---|---:|---:|
| Dépenses annexes | 11 lignes, 70 500 | 7 lignes, 40 700 (total écrit : 40 500) |
| Lignes absentes du Word | 4 serviettes 13 800, sopalin 4 000, papier toilette 2 000, 1re recharge compteur 10 000 | — |
| Commission | 84 491 | **90 451** (+5 960) |
| Part propriétaire | 337 966 | **361 806** (+23 840) |

Les comptes rendus suivants reprennent la version Word (cumul de 361 806), mais la ligne « reste à amortir » du Word utilise encore 337 966. **Quelle version fait foi ? Les 29 800 FCFA retirés ont-ils été payés par quelqu'un d'autre ?**

## 9.3 Erreurs dans les lignes cumulées (« Chiffre d'affaires / Bénéfice / Retour sur investissement »)

| N° | Ligne | Déclaré | Recalculé | Écart |
|---|---|---:|---:|---:|
| 9 | Reste à amortir | 8 123 763 | 8 079 763 | +44 000 |
| 10 | CA cumulé | 4 251 356 | 4 679 389 | **−428 033** |
| 10 | Bénéfice cumulé | 3 656 008 | 3 221 158 | **+434 850** |

Ces lignes n'entrent pas dans le calcul de la commission. Mais elles sont les seules à présenter un cumul : **elles ne peuvent pas servir de référence pour le solde dû.** Le bon chiffre est la somme des « Total 2 » (3 221 158).

## 9.4 Revenus

| Canal | Séjours | Nuits | Montant | Par nuit |
|---|---:|---:|---:|---:|
| Airbnb | 12 | 134 | 3 063 569 | 22 862 |
| **Agence** (hors Airbnb) | 11 | 67 | **1 615 820** (34,5 % du CA) | 24 117 |

- Un tiers du chiffre d'affaires est encaissé **hors Airbnb**, sans trace vérifiable à ce jour. Les tarifs Agence varient de 16 900 à 35 000 FCFA par nuit.
- Les montants Airbnb ne sont pas ronds (cohérent avec des versements nets de frais), sauf M. (n°6) : 105 000 FCFA tout rond.
- Dates manifestement erronées, corrigées pour le calcul : Y. (n°7) départ « 03/04 » → **03/05** ; O. (n°8) départ « 25/06 » → **25/05** (sinon 34 nuits à 2 343 FCFA et chevauchement avec R.).
- Les séjours sont rattachés au compte rendu de leur arrivée, même s'ils se terminent après la fin de la période (n°9, n°10). La règle est cohérente, mais elle n'est pas écrite.

## 9.5 Occupation par mois civil (calculée à partir des séjours déclarés)

| Mois | Oct. 25 | Nov. | Déc. | Janv. 26 | Févr. | Mars | Avr. | Mai | Juin | Juil. | Août | Sept.* |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Nuits | 19/31 | 13/30 | 18/31 | 25/31 | 13/28 | 18/31 | 15/30 | 8/31 | 13/30 | 23/31 | 30/31 | 6/30 |
| Taux | 61 % | 43 % | 58 % | 81 % | 46 % | 58 % | 50 % | **26 %** | 43 % | 74 % | **97 %** | — |

\* Septembre incomplet : aucun compte rendu après le 07/09. Calcul sur toutes les nuits du mois, aucun blocage n'étant connu.

## 9.6 Charges

| Constat | Détail |
|---|---|
| Électricité | ✅ *Expliqué le 21/10/2026* : **le compteur prépayé SBEE est rechargé par le voyageur.** L'absence de charge est donc normale. Seuls l'ampérage (15 000) et la 1re recharge (10 000) du n°1 sont des frais de mise en service |
| Ménage (« Entretien ») | Forfait mensuel et non par séjour : 15 000 (n°2-3), puis 20 000 (n°4-9), 40 000 au n°10 |
| Internet (Isocèl) | 15 000 par mois à partir du n°3 ; **30 000 au n°10** |
| n°10 | Ménage et internet comptés **en double** pour une période d'un mois. Couvrent-ils aussi la période du 05/07 au 18/07, non couverte par les comptes rendus ? |
| Blanchisserie (« Draps et serviettes ») | Entre 2 700 et 14 700 par période |
| Équipement | Ventilateur 15 000, poubelle 14 000, draps 39 000, serviettes 10 000 + 13 800 (n°1 PDF) |
| Réparations | Plomberie 3 000 + 9 000, électricien 5 000, machine à laver 65 000, flexible de douche 5 000 |
| Eau (SONEB) | Irrégulière : 2 357 / 3 779 / 14 312 / vide / 7 836 / 5 759 |
| Justificatifs | **Aucun** sur 10 comptes rendus (article 3 du contrat) |

## 9.7 Points à discuter avec KEVIN GROUP (formulation neutre)

1. **Versements** : aucun versement reçu à ce jour, pour environ 3,2 M FCFA de parts déclarées. Demander un état du solde et fixer le mode de paiement (article 7).
2. **Compte rendu n°1** : quelle version fait foi (337 966 ou 361 806) ?
3. **Ligne cumulée du n°10** : CA cumulé sous-évalué de 428 033 et bénéfice cumulé surévalué de 434 850. À corriger.
4. **Réservations Agence** (11 séjours, 1,6 M FCFA) : mode d'encaissement, reçus, tarif appliqué.
5. ~~Électricité~~ : expliqué, rechargée par le voyageur. Reste à vérifier que l'annonce Airbnb le mentionne clairement, pour éviter les litiges et les dédommagements.
6. **n°10** : ménage et internet doublés. Quelle période couvrent-ils ?
7. **Dates à corriger** : n°7 (Y.) et n°8 (O.) ; montant SONEB manquant au n°7.
8. **Compte rendu suivant** : aucun séjour déclaré après le 07/09/2026.
9. **Justificatifs** : transmettre les factures, comme prévu à l'article 3.

## 9.8 Utilisation dans l'application

- Ces 10 comptes rendus constitueront le **jeu de reprise de l'historique** (Sprint 1) et le **jeu de tests de non-régression** : chaque total déclaré et chaque écart listé ici devra être retrouvé automatiquement.
- Les corrections de dates (§9.4) seront saisies comme **corrections tracées**, avec la valeur d'origine conservée.
