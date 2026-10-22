# 7. Analyse du contrat de conciergerie

> Contrat de gestion « appartement sis à Zogbo », signé à Cotonou le 05/09/2025, entre KEVIN GROUP (conciergerie) et les propriétaires.
> Les identifiants personnels du contrat (NPI, IFU, téléphones) ne sont volontairement **pas** reproduits ici.
> Cette analyse est celle d'un contrôleur de gestion, **pas un avis juridique**.

## 7.1 Ce que dit le contrat (paramètres utilisables par l'application)

| Paramètre | Contrat | Article |
|---|---|---|
| Devise | FCFA (XOF) | 8 |
| Commission | **20 % des « bénéfices réalisés »** | 6 |
| Point de départ de la commission | « dès la mise en publication et le début de la gestion effective » | 6 |
| Charges | La conciergerie **paie toutes les charges**, fixes et variables | 5 |
| Reversement au propriétaire | « Périodiquement, les bénéfices », selon un mode « préalablement défini » | 7 |
| Compte rendu | Périodique, **sous 30 à 45 jours** | 5 |
| Justificatifs | Les factures des prestations et opérations sont **annexées** | 3 |
| Avantages | Aucun autre avantage que ceux du contrat | 3 |
| Durée | Essai de 6 mois, puis 12 mois renouvelables ; préavis de 30 jours | 2, 11 |
| Valeur de l'appartement | 10 607 130 FCFA | 8 |
| État des lieux | À l'entrée en gestion et en fin d'exploitation | 10 |

**Conséquence pour l'application** : il n'existe ni tarif de ménage, ni frais fixes, ni seuil de validation. Les alertes « ménage hors tarif » et « dépassement de seuil » sont donc **inactives** tant qu'un avenant ne les fixe pas. L'application ne les inventera pas.

## 7.2 Points flous ou incomplets

| # | Constat | Pourquoi c'est important |
|---|---|---|
| C1 | **« Bénéfices » n'est pas défini.** On ne sait pas si on part du revenu brut ou du net Airbnb, quelles charges sont admises, si les achats d'équipement sont déduits, ni si un mois déficitaire est reporté | Toute la commission en dépend. Deux lectures honnêtes peuvent donner des montants très différents |
| C2 | Les charges sont engagées **et** payées par la conciergerie, sans seuil d'accord préalable | Le propriétaire découvre les dépenses après coup |
| C3 | **Effet d'incitation à connaître.** Avec 20 % du bénéfice, une charge de 10 000 réduit la commission de 2 000. Si cette charge est une prestation facturée par la conciergerie elle-même (ménage, petite maintenance), elle lui rapporte 10 000 − 2 000 = **8 000 nets** | Ce n'est pas une faute, c'est une propriété du contrat : les prestations internes méritent un tarif convenu |
| C4 | Périodicité et mode de reversement non définis (art. 7) | Impossible de calculer un « reversement attendu à date » |
| C5 | Contenu du compte rendu non défini ; destinataire « M. [nom à préciser] » | Rien n'oblige à fournir la liste des réservations ou l'export Airbnb |
| C6 | Champs laissés vides : adresse (art. 8), dates de période (art. 9) | Contrat incomplet |
| C7 | Numérotation sautée (pas d'article 4) | Un article a peut-être été retiré : à vérifier |
| C8 | Sur la copie fournie, **une seule signature est visible** (côté propriétaires). La signature de KEVIN GROUP n'apparaît pas | Demander un exemplaire signé par les deux parties |
| C9 | Période d'essai de 6 mois à partir du 05/09/2025 : fin vers le 05/03/2026. Le contrat est depuis dans sa période de 12 mois (jusque vers le 05/03/2027) | Fenêtre naturelle pour négocier un avenant avant le renouvellement |

## 7.3 Points à clarifier par avenant (proposition)

1. **Définition du bénéfice** : revenu net Airbnb (après frais Airbnb) − charges d'exploitation justifiées de la période. Les équipements de plus de X FCFA sont exclus et traités à part. Un déficit est reporté sur la période suivante.
2. **Période** : mensuelle. Compte rendu et reversement au plus tard le 15 du mois suivant.
3. **Contenu minimal du compte rendu** : liste des réservations (code Airbnb, dates, montant), export CSV brut Airbnb du mois, liste des dépenses **avec chaque facture**, calcul du bénéfice et de la commission.
4. **Accord préalable** écrit (un message WhatsApp suffit) pour toute dépense supérieure à un seuil, par exemple 50 000 FCFA.
5. **Tarifs des prestations internes** : ménage par séjour, blanchisserie, petites interventions.
6. **Accès co-hôte complet** en consultation, pour voir les revenus.
7. **Mode de reversement** : compte, devise, frais bancaires à la charge de qui.
8. Compléter l'adresse et les dates, obtenir un exemplaire **signé par les deux parties**, et une copie de l'état des lieux d'entrée.
9. **Loyer** *(ajouté le 22/10/2026)* : le loyer de l'appartement est payé directement par le propriétaire, la conciergerie ne le déduit donc pas du « bénéfice » servant de base à sa commission. **Décision du propriétaire : régularisation à traiter plus tard avec la conciergerie.** En attendant, l'application enregistre le loyer comme charge du propriétaire (résultat et trésorerie), sans modifier le calcul de contrôle de la commission (base : comptes rendus).

## 7.4 Paramétrage retenu dans l'application (en attendant un avenant)

| Paramètre `contract_terms` | Valeur |
|---|---|
| effective_from | 05/09/2025 (à remplacer par la date de mise en publication si elle est différente, Q7) |
| commission_rate | 0,20 |
| commission_base | **`benefice_periode`** (nouvelle base, voir ci-dessous) |
| deficit_carry_forward | **non renseigné** : les deux calculs sont affichés |
| capex_in_benefice | **non renseigné** : les deux calculs sont affichés |
| cleaning_fee_per_stay, fixed_fee, approval_threshold | vides : contrôles correspondants inactifs |
| tolerance_amount | 100 FCFA |

### Calcul de contrôle de la commission (par période de compte rendu)

```
Bénéfice contractuel = Revenu net Airbnb de la période − Charges payées par la conciergerie
Commission théorique = 20 % × max(0, Bénéfice)        (si pas de report de déficit)
Reversement attendu  = Bénéfice − Commission théorique
Écart                = Reversement reçu (relevé bancaire) − Reversement attendu
```

**Exemple chiffré (fictif)** : revenu net Airbnb de 500 000, charges justifiées de 150 000.
Bénéfice = 350 000. Commission = 70 000. Reversement attendu = **280 000**.
- Si la conciergerie reverse 260 000 : l'écart de −20 000 est à expliquer.
- Si une facture de 30 000 n'a pas de justificatif : elle est signalée. Sans elle, le bénéfice serait de 380 000, la commission de 76 000 et le reversement attendu de 304 000. L'application montre **les deux calculs**.

Chaque lecture ambiguë du contrat (C1) est présentée sous forme de variantes côte à côte. L'application ne tranche jamais à votre place.
