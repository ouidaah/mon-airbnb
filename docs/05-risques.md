# 5. Risques et dépendances externes

## 5.1 Risques fonctionnels et financiers

| # | Risque | Impact | Probabilité | Parade |
|---|---|---|---|---|
| R1 | **Confirmé** : la conciergerie gère l'annonce et encaisse les versements ; le propriétaire, co-hôte, ne voit pas les revenus | Les chiffres de la conciergerie servent à contrôler la conciergerie | **Certaine** | 1) Demander l'accès co-hôte complet. 2) À défaut, exiger chaque mois l'export CSV **brut** d'Airbnb. 3) Recoupements indépendants : reversements reçus sur le relevé bancaire du propriétaire, nuits occupées via le calendrier ou l'iCal visible par le co-hôte, cohérence prix × nuits. 4) Étiquette `déclaré` sur les revenus non recoupés |
| R10 | **Aucun reversement reçu depuis octobre 2025** : les sommes dues au propriétaire restent chez la conciergerie (**≈ 3,2 M FCFA** selon les comptes rendus 1 à 10, voir doc 09) | Exposition financière croissante, sans échéancier | **Constatée** | Indicateur « **Solde dû par la conciergerie** » (Σ parts annoncées dans les comptes rendus − Σ reversements reçus), mis en avant sur le tableau de bord ; demander un relevé de solde et fixer le mode de paiement prévu à l'article 7 |
| R11 | Sous-location : le propriétaire est **locataire** (bail Zogbo, bailleur Gérard Z., loyer 320 000 FCFA/mois) ; les quittances interdisent la sous-location sans accord écrit du bailleur | Fragilisation du bail | **Levé le 22/10/2026** : accord du bailleur confirmé par le propriétaire | Conserver une copie de l'accord dans l'application (justificatif de type « contrat ») |
| R2 | Formats CSV Airbnb variables (langue, colonnes, séparateurs) et évolutifs | Import erroné | Élevée | Adaptateurs versionnés et testés sur vos fichiers ; détection stricte des colonnes ; rejet plutôt que supposition |
| R3 | **Double devise** : annonce en XOF, versement en EUR sur un compte français | Faux écarts de versement | Probable | Montants stockés par devise ; taux explicite ; écarts de change séparés des écarts de conciergerie |
| R4 | Conditions de conciergerie inconnues ou orales | Contrôles impossibles | Moyenne | Saisie du contrat obligatoire avant tout contrôle ; « conditions non renseignées » affiché à la place |
| R5 | Historique lacunaire : paiements en espèces ou Mobile Money, reçus manuscrits | Résultat sous-estimé ou non justifié | Élevée | Statut « sans justificatif » assumé ; mois « incomplets » signalés ; photo du reçu depuis l'iPhone |
| R6 | OCR peu fiable sur reçus manuscrits ou photos | Saisies erronées | Élevée | OCR = pré-remplissage seulement ; validation obligatoire ; affichage du niveau de confiance |
| R7 | Résultat estimé pris pour un résultat fiscal | Mauvaise déclaration | Moyenne | Mention systématique ; pas de calcul fiscal (Bénin ou France) : à voir avec un expert-comptable |
| R8 | Interprétation d'un écart comme une faute de la conciergerie | Conflit injustifié | Moyenne | Ton neutre ; calcul et pièces affichés ; statut « justifiée » possible |
| R9 | Données personnelles des voyageurs (RGPD, vous résidez en France) | Non-conformité | Faible | Prénom ou initiale uniquement ; pas de téléphone, d'e-mail ni de pièce d'identité |

## 5.2 Risques techniques

| # | Risque | Parade |
|---|---|---|
| T1 | VPS de 3,8 Go **sans swap**, 6 applications déjà en place | Images construites en CI ; limites mémoire par conteneur ; swap de 2 Go recommandé (validation requise) |
| T2 | Sauvegardes du VPS actuel sur le même disque | Copie chiffrée hors du VPS pour Mon Airbnb (D5) |
| T3 | Docker contourne UFW (cas déjà présent sur le port 8100) | Publication sur `127.0.0.1` uniquement ; vérification au Sprint 0 |
| T4 | DuckDNS (gratuit, sans SLA) peut tomber | Sous-domaine de `agridev-solutions.work` en alternative (D3) |
| T5 | Docker absent du poste Windows | D7 |
| T6 | VPS unique, point de défaillance | Restauration testée sur une machine vierge ; temps de reprise visé : moins de 2 h |

## 5.3 Dépendances externes et coûts

| Dépendance | Coût | Intérêt | Alternative |
|---|---|---|---|
| Let's Encrypt / Certbot | Gratuit | HTTPS, déjà en place | — |
| DuckDNS | Gratuit | Déjà utilisé | Sous-domaine `agridev-solutions.work` (déjà détenu) |
| GitHub (dépôt privé, Actions, GHCR) | Gratuit dans les quotas | CI et déploiement, comme vos autres projets | Déploiement manuel `git pull` + build sur le VPS |
| Stockage de sauvegarde hors VPS | **Backblaze B2** : environ 0,006 $/Go/mois, soit quelques centimes par mois pour vos volumes · **Google Drive** via rclone : gratuit jusqu'à 15 Go | Survie des données en cas de perte du VPS | Rapatriement automatique sur votre PC (gratuit, mais le PC doit être allumé) |
| Tesseract, pdfplumber | Gratuit, local | OCR sans fuite de données | OCR payant (Mindee, Google Document AI, API Claude vision) : quelques centimes par facture, meilleur sur les photos ; à évaluer au Sprint 5 seulement si besoin |
| API Airbnb | **Inaccessible** (réservée aux partenaires agréés) | — | Exports CSV manuels + iCal |
| Lien iCal Airbnb | Gratuit | Synchronisation automatique du calendrier (nuits réservées ou bloquées, sans montants) | Saisie manuelle |
