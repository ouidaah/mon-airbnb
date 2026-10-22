# Adaptateurs d'import

Un fichier n'est importé que si un adaptateur reconnaît **toutes** ses colonnes obligatoires. Aucun format n'est supposé : un fichier inconnu est refusé avec la liste des colonnes trouvées. Une ligne illisible est **rejetée avec son motif**, jamais devinée.

Code : `backend/app/domain/adaptateurs.py` · Tests : `backend/tests/test_adaptateurs.py`.

## `airbnb_reservations_fr` (version 1) — Airbnb, export des réservations, interface en français

| | |
|---|---|
| Où l'obtenir | Airbnb (co-hôte) → Réservations → Exporter (CSV) |
| Observé le | 22/10/2026 (fichier de 14 réservations, oct. 2025 → sept. 2026) |
| Encodage, séparateur | UTF-8 (BOM toléré, à défaut Windows-1252) ; séparateur détecté (`,` `;` tabulation) |

| Colonne | Obligatoire | Lecture |
|---|---|---|
| Code de confirmation | oui | 6 à 15 lettres majuscules/chiffres (ex. `HMCDAYMWD5`) ; clé du rapprochement |
| Statut | oui | « annul… » → ligne ignorée (séjour annulé) |
| Nom du voyageur | oui | **minimisé** : prénom + initiale du nom |
| Contact | non | **jamais lu** (téléphone) |
| # des adultes / enfants / bébés | non | additionnés (nombre de voyageurs) |
| Date de début, Date de fin | oui | `JJ/MM/AAAA` ou `AAAA-MM-JJ` ; la fin est le jour du départ |
| # des nuits | non | contrôle : doit égaler l'écart entre les dates, sinon rejet |
| Réservée | non | date de réservation |
| Annonce | non | nom de l'annonce |
| Revenus | oui | montant revenant à l'hôte avec sa devise (`329,22 €`) ; séparateurs français et anglais acceptés ; au plus 2 décimales |

## Effet d'un import confirmé

| Situation de la ligne | Effet |
|---|---|
| Code déjà importé, mêmes données | rien (*déjà importée*) |
| Séjour existant de mêmes dates (ou même code) | données Airbnb rattachées au séjour (*rapprochée*) |
| Séjour existant aux dates qui se chevauchent | données Airbnb rattachées, écart de dates signalé (*dates différentes*) |
| Aucun séjour | séjour Airbnb créé, signalé « non déclaré » tant qu'aucun compte rendu ne le reprend (*nouvelle*) |
| Séjour annulé | ignorée |

Les montants Airbnb ne s'ajoutent **jamais** au revenu : ils servent au rapprochement avec les montants déclarés par la conciergerie (conversion de contrôle à la parité fixe 1 € = 655,957 FCFA).

## Ajouter un format

1. Obtenir un fichier réel et noter ses colonnes ici.
2. Écrire un adaptateur (`reconnait`, `lire`) avec un numéro de version ; ne jamais modifier le comportement d'une version existante.
3. Ajouter des tests avec un fichier anonymisé.
