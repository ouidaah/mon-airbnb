# 10. Premier rapprochement : export des réservations Airbnb ↔ comptes rendus (22/10/2026)

> Source : `reservations.csv` exporté par le propriétaire (co-hôte) depuis Airbnb — 14 réservations, annonce « Appartement Diamant », colonnes en français, UTF-8, séparateur virgule, dates `JJ/MM/AAAA` (début, fin) et `AAAA-MM-JJ` (réservée le), montant « Revenus » en euros (`329,22 €`) = montant revenant à l'hôte.
> Voyageurs désignés par leur initiale. Conversion de contrôle à la parité fixe 1 € = 655,957 FCFA.

## Résultat

| Constat | Détail |
|---|---|
| Séjours Airbnb déclarés présents dans l'export | **12 / 12** — aucun séjour déclaré absent d'Airbnb |
| Séjours Airbnb antérieurs au 08/09/2026 oubliés dans les comptes rendus | **aucun** |
| Montants (11 séjours aux mêmes dates) | conformes, convertis à ≈ **655,00** FCFA/€ au lieu de 655,957 : écart cumulé **−4 660 FCFA (−0,15 %)**, écart de change |
| **Séjour d'U. (CR n°3)** | Airbnb : 06/12 → 12/12/2025 (6 nuits, 292,94 € ≈ 192 156) ; déclaré : 09/12 → 18/12 (9 nuits, 251 260). **Dates et montant différents (+59 104 déclarés)** : prolongation réglée en direct ? nuits du 06 au 09/12 non déclarées ? |
| Nom différent (CR n°5) | M. dans le compte rendu, D. dans Airbnb, mêmes dates et montant : réservant ≠ occupant probable |
| Réservations non encore déclarées | 08 → 13/09/2026 (199,42 € ≈ 130 811) et 16 → 19/09/2026 (122,52 € ≈ 80 368) : attendues dans le **compte rendu n°11** (en retard) |

## Points à discuter avec KEVIN GROUP

1. Séjour d'U. en décembre 2025 : dates réelles, prolongation éventuelle et son mode de paiement.
2. Taux de conversion euro → FCFA appliqué aux versements Airbnb (655 au lieu de la parité 655,957).
3. Compte rendu n°11 : il doit inclure au moins les deux séjours Airbnb de septembre (≈ 211 179 FCFA).

## Limites

- L'export ne couvre que les réservations **Airbnb** : les séjours « Agence » se contrôleront par le calendrier (iCal).
- « Revenus » = montant hôte (après frais Airbnb), pas le prix payé par le voyageur.
- Import automatique de ce format : Sprint 4 (adaptateur « Réservations Airbnb — export co-hôte, FR »).
