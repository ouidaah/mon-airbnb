# 3. Modèle de données (PostgreSQL 16)

Conventions : clés `id BIGINT GENERATED ALWAYS AS IDENTITY`, horodatages `TIMESTAMPTZ` en UTC, dates métier `DATE` (fuseau du logement), montants `NUMERIC(14,2)` validés selon la devise (XOF entier), devises `CHAR(3)` en clé étrangère vers `currency`. Les énumérations sont des `TEXT` avec contrainte `CHECK`, plus simples à faire évoluer avec Alembic que les types `ENUM`. Extension `btree_gist` pour les contraintes de non-chevauchement.

## 3.1 Vue d'ensemble

```mermaid
erDiagram
    property ||--o{ reservation : ""
    property ||--o{ calendar_block : ""
    property ||--o{ expense : ""
    property ||--o{ payout : ""
    property ||--o{ management_contract : ""
    reservation ||--o{ money_movement : "mouvements"
    payout ||--o{ money_movement : "regroupe"
    payout ||--o{ expense : "retenues sur reversement"
    reservation |o--o{ expense : "liée à"
    expense_category ||--o{ expense : ""
    expense_category |o--o{ expense_category : "sous-catégorie"
    supplier |o--o{ expense : ""
    expense }o--o{ document : "expense_document"
    import_batch ||--o{ import_row : ""
    import_batch |o--o{ money_movement : ""
    import_batch |o--o{ reservation : ""
    management_contract ||--o{ contract_terms : "versions"
    supplier ||--o{ management_contract : "conciergerie"
    anomaly }o--|| property : ""
    app_user ||--o{ user_session : ""
    app_user ||--o{ audit_log : ""
```

## 3.2 Tables

### Sécurité
| Table | Colonnes principales | Contraintes et index |
|---|---|---|
| `app_user` | username, password_hash (Argon2id), is_active, failed_count, locked_until, last_login_at ; depuis le Sprint 9 : role (`proprietaire` ou `lecteur`), expires_at (obligatoire pour un lecteur), organisation. *La colonne TOTP prévue a été créée (0012) puis supprimée (0013, D31 révisée).* | `UNIQUE(username)` ; préfixe `ancien-lecteur-` réservé |
| `user_session` | user_id, token_hash (SHA-256 du jeton : le jeton brut n'est jamais stocké), csrf_hash, created_at, last_seen_at, expires_at, revoked_at, ip, user_agent | `UNIQUE(token_hash)`, index `(expires_at)` |
| `login_attempt` | username, ip, succeeded, at | index `(ip, at)`, `(username, at)` |
| `audit_log` | at, user_id, ip, action, entity_type, entity_id, before JSONB, after JSONB | **Ajout seul** : trigger refusant `UPDATE` et `DELETE`. Index `(entity_type, entity_id)`, `(at)` |

### Référentiels
| Table | Colonnes principales | Contraintes |
|---|---|---|
| `currency` | code PK, label, minor_units | Données initiales : XOF (0), EUR (2), USD (2) |
| `exchange_rate` | from_code, to_code, rate `NUMERIC(18,8)`, valid_on, source, note | `CHECK(rate > 0)`, `UNIQUE(from, to, valid_on, source)` |
| `property` | name, address, city, country (BJ), timezone, default_currency, commercial_start, commercial_end, airbnb_listing_id | `CHECK(commercial_end IS NULL OR commercial_end > commercial_start)` |
| `expense_category` | parent_id, name, nature (`exploitation`/`investissement`/`hors_resultat`), system_key, is_active, sort_order | `UNIQUE(parent_id, name)`, `UNIQUE(system_key)`, pas de sous-sous-catégorie (trigger) |
| `supplier` | name, normalized_name, kind (`conciergerie`, `artisan`, `fournisseur`, `administration`, `autre`), contact, notes, is_active | `UNIQUE(normalized_name)` |

`system_key` identifie les catégories utilisées par les calculs (`commission_conciergerie`, `menage`, `frais_airbnb`…). On peut les renommer, mais pas les supprimer.

### Dépenses et justificatifs
| Table | Colonnes principales |
|---|---|
| `expense` | property_id, category_id, supplier_id, label, expense_date, payment_date, service_period_start, service_period_end, invoice_number, amount_excl_tax, tax_amount, amount_total, currency, is_credit_note, payment_method, status, reservation_id, payout_id, owner_approved, cancel_reason, cancelled_at, comments, origin (`manuel`/`ocr`/`import`), version, created_at, updated_at |
| `document` | sha256, original_filename, storage_key (nom aléatoire), mime_type, size_bytes, kind (`facture`, `recu`, `releve`, `contrat`, `rapport_conciergerie`, `import`, `autre`), ocr_status, ocr_text, ocr_fields JSONB, uploaded_at |
| `expense_document` | expense_id, document_id — PK composite |

Contraintes de `expense` :
- `amount_total > 0` (un avoir se signale par `is_credit_note`).
- `amount_excl_tax + tax_amount = amount_total` si les deux sont renseignés.
- `status = 'paye'` ⇒ `payment_date` non nulle ; `status = 'annule'` ⇒ `cancel_reason` non nulle.
- `payment_method = 'retenu_sur_reversement'` ⇒ `payout_id` non nul (au plus tard à la validation du rapprochement).
- `service_period_end >= service_period_start`.
- Index : `(property_id, expense_date)`, `(status)`, `(supplier_id, invoice_number)`, `(category_id)`, `(reservation_id)`.
- `document.sha256` est `UNIQUE` : un même fichier ne peut être stocké qu'une fois.

### Réservations, mouvements, versements
| Table | Colonnes principales | Contraintes |
|---|---|---|
| `reservation` | property_id, source (`airbnb`/`direct`/`autre`), confirmation_code, booked_on, check_in, check_out, nights (**colonne générée** `check_out - check_in`), status (`confirmee`/`annulee`), cancelled_on, guest_label, guests_count, currency, import_id, notes | `CHECK(check_out > check_in)` ; `UNIQUE(source, confirmation_code)` ; **`EXCLUDE USING gist (property_id WITH =, daterange(check_in, check_out) WITH &&) WHERE (status <> 'annulee')`** : deux séjours actifs ne peuvent pas se chevaucher |
| `calendar_block` | property_id, start_date, end_date (exclue), reason, note, source | Même contrainte `EXCLUDE` entre blocages |
| `money_movement` | property_id, reservation_id, payout_id, kind, amount (signé), currency, movement_date, source (`airbnb_csv`/`manuel`), external_ref, import_id, import_row_id, natural_key | `UNIQUE(natural_key)` : empêche un double import. Index `(reservation_id)`, `(payout_id)`, `(movement_date)` |
| `payout` | property_id, payer (`airbnb`/`conciergerie`/`voyageur`/`autre`), reference, payout_date, amount, currency, destination_label, bank_received_on, bank_amount, bank_currency, exchange_rate_id, import_id, notes | `UNIQUE(payer, reference)` ; `CHECK(amount > 0)` |

`money_movement.kind` : `hebergement`, `menage_voyageur`, `frais_service_hote`, `taxe_retenue`, `taxe_sejour_collectee`, `ajustement`, `remboursement`, `indemnite_annulation`, `resolution`, `autre_retenue`.

Montant attendu d'un versement = Σ mouvements rattachés − Σ dépenses « retenu sur reversement » rattachées. **Écart** = `amount` − attendu, puis `bank_amount` − `amount` converti (écart de change ou de frais bancaires).

### Imports
| Table | Colonnes principales |
|---|---|
| `import_batch` | kind, adapter_key, adapter_version, document_id (fichier original), status (`analyse`/`previsualise`/`confirme`/`annule`/`echec`), counts JSONB, coverage_start, coverage_end, created_at, confirmed_at |
| `import_row` | import_id, row_number, raw JSONB, normalized JSONB, row_hash, status (`nouveau`/`doublon`/`maj_connue`/`rejete`/`corrige`/`ignore`), errors JSONB, target_type, target_id |
| `period_status` | property_id, month, declared_complete, note — permet au propriétaire de déclarer un mois complet sans import |

### Comptes rendus de la conciergerie (source principale de données)
| Table | Colonnes principales | Contraintes |
|---|---|---|
| `concierge_statement` | property_id, contract_id, period_start, period_end, received_on, document_id, declared_revenue, declared_expenses, declared_commission, declared_owner_amount, owner_payout_id, status (`saisi`/`rapproche`/`conteste`/`clos`), notes | `EXCLUDE` de non-chevauchement des périodes ; `CHECK(period_end > period_start)` |
| `concierge_statement_line` | statement_id, kind (`sejour`/`depense`), label_as_written, amount_as_written, reservation_id, expense_id | Conserve le libellé **tel qu'écrit** par la conciergerie, à côté de l'objet normalisé |

Pour chaque compte rendu, les totaux déclarés sont comparés au recalcul de l'application. `reservation.source` accepte aussi la valeur `agence` (réservation directe par la conciergerie), avec un mode d'encaissement.

### Contrat et contrôles
| Table | Colonnes principales | Contraintes |
|---|---|---|
| `management_contract` | property_id, supplier_id (conciergerie), title, signed_on, document_id, ended_on, notes | |
| `contract_terms` | contract_id, effective_from, effective_to, commission_rate `NUMERIC(6,4)`, commission_base (`brut_hors_menage`/`brut_avec_menage`/`net_airbnb`/`versement`/`benefice_periode`), reference_date (`arrivee`/`depart`/`versement`), deficit_carry_forward (booléen nullable : null = non défini au contrat), capex_in_benefice (booléen nullable), fixed_fee_amount, fixed_fee_period, cleaning_fee_per_stay, currency, included_services JSONB, billable_services JSONB (prestation → tarif), approval_threshold, tolerance_amount, created_at, change_reason | `EXCLUDE` de non-chevauchement des périodes par contrat ; `CHECK(commission_rate BETWEEN 0 AND 1)`. **Jamais modifiée une fois utilisée par un contrôle** : une nouvelle version est créée |
| `anomaly` | property_id, rule_key, rule_version, severity (`info`/`a_verifier`/`important`), status (`ouverte`/`en_discussion`/`justifiee`/`confirmee`/`close`), period_month, expense_id, reservation_id, payout_id, document_id, expected_amount, actual_amount, gap, currency, details JSONB (calcul complet), message, fingerprint, detected_at, resolved_at, resolution_note | `UNIQUE(fingerprint)` : relancer les contrôles ne crée pas de doublon d'alerte. Index `(status, period_month)` |

On utilise des clés étrangères **explicites** (expense_id, reservation_id…) plutôt qu'un couple polymorphe `entity_type/entity_id` : l'intégrité référentielle est ainsi garantie par la base.

## 3.3 Historique et annulation
- Toute création, modification ou annulation d'un objet financier écrit une ligne `audit_log` avec l'état avant et après, **dans la même transaction**.
- Les tables financières n'ont pas de `DELETE` exposé par l'API. L'annulation passe par un statut et un motif.
- Exception : l'annulation d'un import entier retire les lignes qu'il a créées si rien n'en dépend. L'opération est journalisée et le fichier d'origine est conservé.

## 3.4 Migrations
Alembic, une migration par évolution, relue avant application. `alembic upgrade head` s'exécute au démarrage du conteneur API **après** une sauvegarde automatique pré-migration. Chaque migration est testée en montée et en descente (`downgrade -1`) dans la CI.
