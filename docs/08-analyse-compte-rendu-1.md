# 8. Analyse du 1er compte rendu de KEVIN GROUP (06/10/2025 → 05/11/2025)

> ⚠️ Ce document analyse la **version PDF**. Une **version Word différente** existe : 4 dépenses en moins et une part propriétaire de 361 806 au lieu de 337 966. C'est elle que reprennent les comptes rendus suivants. Voir [09-audit-comptes-rendus-1-a-10.md](09-audit-comptes-rendus-1-a-10.md) §9.2.

> Recalcul indépendant de chaque chiffre. Les voyageurs sont désignés par leur initiale (minimisation des données).
> Ton neutre : un écart est un point à vérifier, pas une faute.

## 8.1 Contenu du compte rendu

| Séjour | Canal | Arrivée | Départ | Nuits* | Montant | Par nuit* |
|---|---|---|---|---:|---:|---:|
| S. | Airbnb | 10/10/25 | 19/10/25 | 9 | 215 495 | 23 944 |
| T. | **Agence** | 22/10/25 | 28/10/25 | 6 | 145 410 | 24 235 |
| G. | **Agence** | 28/10/25 | 03/11/25 | 6 | 145 410 | 24 235 |
| **Total** | | | | **21** | **506 315** | **24 110** |

\* Colonnes recalculées : elles ne figurent pas dans le compte rendu.

Charges : 11 « dépenses annexes » (70 500) + 3 « achats ou paiements » (13 357) = **83 857**.

## 8.2 Vérification arithmétique

| Ligne du compte rendu | Rapport | Recalcul | Verdict |
|---|---:|---:|---|
| Total des séjours | 506 315 | 506 315 | ✅ |
| Dépenses annexes | 70 500 | 70 500 | ✅ |
| Achats ou paiements | 13 357 | 13 357 | ✅ |
| « Entrées » (séjours − annexes) | 435 815 | 435 815 | ✅ |
| « Total 1 » = bénéfice | 422 458 | 422 458 | ✅ |
| Commission 20 % | 84 491 | 84 491,60 | ✅ (arrondi inférieur, en votre faveur) |
| « Total 2 » = votre part | 337 966 | 422 458 − 84 491 = **337 967** | ⚠️ 1 FCFA d'écart (arrondi), négligeable |
| « Retour sur investissement » | 10 269 164 | 10 607 130 − 337 966 | ✅ calcul juste, **intitulé trompeur** |

**Conclusion** : les calculs sont justes. La commission est calculée **après déduction de toutes les charges**, ce qui confirme la lecture « bénéfice = revenus − charges » de l'article 6. Cette lecture vous est favorable.

## 8.3 Indicateurs que le compte rendu ne donne pas

| Indicateur | Valeur | Fiabilité |
|---|---|---|
| Nuits de la période | 31 | — |
| Nuits occupées | 21 | déclaré |
| Taux d'occupation | **67,7 %** | déclaré (aucune nuit bloquée connue) |
| Prix moyen par nuit (ADR) | 24 110 FCFA | déclaré |
| Charges / chiffre d'affaires | 16,6 % | déclaré, sans justificatif |
| Commission / chiffre d'affaires | 16,7 % | calculé |
| Votre part / chiffre d'affaires | 66,7 % | calculé |
| Capital récupéré | 337 966 / 10 607 130 = **3,2 %** | calculé |

La dernière ligne du rapport (« 10 269 164 ») est le **montant restant à récupérer**, et non un retour sur investissement. Le vrai indicateur est le pourcentage déjà récupéré. Ce premier mois ne permet aucune projection : il faudra au moins 6 à 12 mois pour tenir compte de la saisonnalité.

## 8.4 Points à discuter avec la conciergerie (formulation neutre)

| # | Point | Pourquoi |
|---|---|---|
| P1 | **2 séjours sur 3 viennent de l'« Agence »**, hors Airbnb | Ces revenus ne seront **jamais** visibles sur Airbnb, même avec un accès co-hôte complet. Comment sont-ils encaissés (espèces, Mobile Money, virement) ? Existe-t-il un reçu ou un registre ? |
| P2 | Les deux séjours Agence ont un montant **identique et non rond** (145 410) | Quel est le tarif pratiqué en direct ? Le montant est-il calculé (prix − remise ?) |
| P3 | Montant Airbnb : brut voyageur, brut hôte ou versement net ? | Pour savoir si les frais Airbnb sont déjà déduits. Joindre l'export ou la capture du versement Airbnb |
| P4 | **Aucun justificatif joint**, alors que l'article 3 prévoit des factures annexées | 14 dépenses sans pièce |
| P5 | **Aucune date par dépense** | Impossible de rattacher une dépense à un séjour ou de repérer un doublon |
| P6 | « Dédommagement cliente 10 000 » | Quel séjour ? Quel incident ? Est-il lié aux interventions du plombier ou de l'électricien ? |
| P7 | Électricité : ampérage SBEE 15 000 + une seule recharge de 10 000 pour 21 nuits | Frais de mise en service ponctuels ? Le crédit de compteur restant en fin de période ? À suivre chaque mois (coût d'électricité par nuit occupée) |
| P8 | « Premier entretien 5 000 » + « Entretien 7 000 » pour 3 séjours | Qui fait le ménage (personnel de la conciergerie ou prestataire) ? Quel tarif par séjour ? |
| P9 | Linge : 4 serviettes 13 800 + draps et serviettes 4 000 | Achat, ou blanchisserie ? |
| P10 | Votre part de 337 966 : quand, comment et sur quel compte a-t-elle été versée ? | Indispensable pour le rapprochement avec votre relevé bancaire |

## 8.5 Conséquences pour l'application

1. **Le compte rendu de la conciergerie est la source principale de données.** Sa saisie (ou son import) passe en **priorité au Sprint 1**.
2. **Périodes décalées** : la conciergerie raisonne du 6 au 5 du mois suivant. L'application gardera les deux vues :
   - mois civils pour le tableau de bord ;
   - périodes de compte rendu pour le rapprochement avec la conciergerie.
3. **Canal « Agence »** (réservation directe par la conciergerie) : ajouté comme source de réservation, avec son mode d'encaissement.
4. **Tableau de rapprochement** : pour chaque compte rendu, les totaux déclarés sont comparés au recalcul de l'application. Ce premier compte rendu devient le **test de non-régression n°1** (422 458 / 84 491,60 / 337 966).
5. **Classement proposé des 14 dépenses** :

| Catégorie | Lignes | Total |
|---|---|---:|
| Consommables | raclette, acide, sopalin, papier toilette | 8 700 |
| Ménage | premier entretien, entretien | 12 000 |
| Linge et blanchisserie | 4 serviettes, draps et serviettes | 17 800 |
| Maintenance et réparations | plombier, électricien | 8 000 |
| Électricité | ampérage SBEE, recharge du compteur | 25 000 |
| Eau | facture | 2 357 |
| Divers (dédommagement voyageur) | dédommagement cliente | 10 000 |
| **Total** | | **83 857** ✅ |
