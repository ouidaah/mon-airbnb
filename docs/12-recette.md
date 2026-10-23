# 12. Recette finale — 23/10/2026

Vérifications faites en production (https://monairbnb-zogbo.duckdns.org) et en intégration continue, après le déploiement du Sprint 6 (migration 0010). Chiffres sur la période octobre 2025 → octobre 2026.

## Les 11 critères de réussite du cahier des charges

| # | Le propriétaire peut… | Résultat | Preuve |
|---|---|---|---|
| 1 | Accéder seul à son application | ✅ | 1 seul compte en base ; les 63 routes de l'API refusent tout accès sans session (test `test_toutes_les_routes_sont_protegees`) ; vérifié en production (`/api/exports/…`, `/api/sante` → 401) ; blocage progressif après 5 échecs, limite Nginx sur la connexion ; HTTPS, HSTS, CSP, X-Frame-Options vérifiés en production |
| 2 | Consulter revenus, dépenses et résultats mensuels | ✅ | Tableau de bord : revenu net 4 679 389, dépenses 623 943, loyer et charges 4 050 000, commission 805 287, résultat estimé −799 841, trésorerie −3 997 500 ; 11 mois sur 13 couverts par un compte rendu, les 2 autres affichés « données insuffisantes » (jamais 0) ; export mensuel au franc près égal au tableau (test) |
| 3 | Importer ses historiques Airbnb sans doublons | ✅ | Import réel en production (14 réservations : 11 rapprochées, 1 aux dates différentes, 2 nouvelles) ; réimport du même fichier : 14 « déjà importée » (test et parcours iPhone) |
| 4 | Joindre et retrouver chaque justificatif | ✅ (fonction) | 8 justificatifs en production rattachés à 10 dépenses ; ajout d'une photo de facture et réouverture testés sur iPhone. **Réserve de données** : 50 dépenses restent sans facture, faute de factures transmises par la conciergerie (point inscrit au registre et au mail de points à discuter) |
| 5 | Calculer son taux d'occupation | ✅ | 59,1 % (195 nuits) sur les mois couverts ; l'exemple du document 02 (23 / 9 / 39,1 %) est reproduit (test) |
| 6 | Comparer commissions et frais de ménage aux conditions convenues | ✅ commission / ➖ ménage | Commission recalculée par compte rendu selon le contrat versionné (20 % du bénéfice, loyer déduit) : 589 950 à régulariser. Le contrat ne fixe pas de tarif de ménage par séjour : rien à comparer (« conditions non renseignées ») ; coût réel affiché : 8 080 par séjour |
| 7 | Identifier les dépenses non justifiées et les écarts de versement | ✅ | Registre : 27 points dont 10 groupes de factures manquantes, 3 221 158 annoncés et non versés, écarts de cumul des comptes rendus, 5 montants inhabituels, compte rendu n°11 en retard ; aucun n'est qualifié de fraude (test) |
| 8 | Générer un rapport mensuel compréhensible | ✅ | PDF généré en production (janvier 2026 : 4 Ko, 3 points) ; téléchargement testé sur iPhone ; envoi automatique le 15 au propriétaire seul |
| 9 | Sauvegarder et restaurer ses données | ✅ | Sauvegarde quotidienne (3 h 30) et sauvegarde de recette du 23/10 ; restauration dans une base temporaire : comptages identiques table par table (seul `task_run` diffère de 1 : la sauvegarde s'inscrit au journal après la copie) |
| 10 | Utiliser l'application depuis son iPhone | ✅ | 5 parcours Playwright dans WebKit (Safari) au format iPhone 13, en CI ; 8 écrans de contrôle sans défilement horizontal |
| 11 | Continuer à fonctionner sans connexion directe à Airbnb | ✅ | Aucun identifiant Airbnb : seuls l'export iCal (lien chiffré) et le fichier CSV ; un lien iCal invalide laisse les données intactes (test du Sprint 3) ; contrôles indépendants supplémentaires : rechargements Isocel (13 relevés) |

## Critères d'acceptation du Sprint 6

| # | Critère | Résultat |
|---|---|---|
| 1 | Relevé Gmail : 13 rechargements, sans doublon, erreur claire | ✅ en production : 13 rechargements, 39 messages lus ; rejouable sans doublon et mot de passe refusé sans perte de données (tests) |
| 2 | Lecture seule, deux expéditeurs | ✅ test (EXAMINE, BODY.PEEK, aucune commande d'écriture) ; en production, un message non lu est resté non lu, historique Gmail inchangé |
| 3 | Rapprochement conforme au document 11 | ✅ 135 000 déclarés / 150 000 rechargés, aucun point |
| 4 | Exports au franc près | ✅ test (mensuel CSV = tableau de bord ; dépenses XLSX = 652 943 + 805 287) |
| 5 | Échec de sauvegarde notifié | ✅ test (`signaler-tache` → e-mail au propriétaire seul, une fois par jour) ; contrôle des retards à 6 h 30 |
| 6 | Dépendances et en-têtes | ✅ serveur : aucune faille connue (pip-audit) ; navigateur : aucune haute dans le code livré (2 modérées React Router non applicables) ; outils de test non livrés : alertes suivies. En-têtes vérifiés en production |
| 7 | Tests iPhone en CI | ✅ 5 parcours verts |
| 8 | Restauration complète | ✅ voir critère 9 ci-dessus |
| 9 | 11 critères de réussite prouvés | ✅ ce document |

## Défaut trouvé pendant la recette, corrigé

La synchronisation automatique du calendrier (6 h) enregistrait bien les données, mais la commande lisait son résultat après la fermeture de la session et s'arrêtait en erreur (défaut présent depuis le Sprint 3, reproduit par le nouveau code du journal des tâches : il aurait déclenché une notification d'échec chaque matin). Test de non-régression ajouté, correction déployée le 23/10 ; synchronisation relancée en production : succès.

## Constats d'exploitation du 23/10

- Relance automatique du compte rendu n°11 envoyée à la conciergerie à 8 h (délai contractuel dépassé depuis le 03/10).
- Détection des anomalies de 6 h 30 : 27 points, aucun nouveau.
- Les tâches s'inscrivent au journal (page Santé) depuis le déploiement ; la première nuit complète sera celle du 24/10.
