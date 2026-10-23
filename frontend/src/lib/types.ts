// Formats renvoyés par l'API (montants en chaînes décimales).

export type Categorie = {
  id: number;
  name: string;
  nature: string;
  parent_id: number | null;
  system_key: string | null;
  is_active: boolean;
};

export type Fournisseur = { id: number; name: string; kind: string; contact: string | null; is_active: boolean };

export type Ecart = { libelle: string; declare: string; recalcule: string; ecart: string };

export type LigneCompteRendu = {
  id: number;
  kind: "sejour" | "charge";
  position: number;
  label_as_written: string;
  amount_as_written: string | null;
  reservation_id: number | null;
  expense_id: number | null;
  note: string | null;
};

export type TotauxDeclares = {
  revenue: string | null;
  expenses: string | null;
  profit: string | null;
  commission: string | null;
  owner_amount: string | null;
  cumulative_revenue: string | null;
  cumulative_profit: string | null;
  remaining: string | null;
};

export type CompteRendu = {
  id: number;
  number: number;
  period_start: string;
  period_end: string;
  status: string;
  commission_rate: string;
  notes: string | null;
  chiffre_affaires: string;
  charges: string;
  benefice: string;
  commission_theorique: string;
  part_proprietaire_theorique: string;
  declare: TotauxDeclares;
  ecarts: Ecart[];
  nuits: number;
  sejours: number;
  justificatifs_manquants: number;
  lignes: LigneCompteRendu[];
};

export type Solde = {
  parts_declarees: string;
  parts_recalculees: string;
  versements_recus: string;
  solde_du_declare: string;
  solde_du_recalcule: string;
  nombre_comptes_rendus: number;
  dernier_compte_rendu_fin: string | null;
  plus_ancienne_part_non_versee: string | null;
  regularisation_commission: string | null;
  solde_du_regularise: string | null;
};

export type Versement = {
  id: number;
  payer: string;
  payout_date: string;
  amount: string;
  currency: string;
  reference: string | null;
  payment_method: string | null;
  notes: string | null;
};

export type DocumentJustificatif = { id: number; original_filename: string; mime_type: string; size_bytes: number };

export type Depense = {
  id: number;
  category_id: number;
  supplier_id: number | null;
  label: string;
  expense_date: string;
  payment_date: string | null;
  service_period_start: string | null;
  service_period_end: string | null;
  invoice_number: string | null;
  amount_excl_tax: string | null;
  tax_amount: string | null;
  amount_total: string;
  currency: string;
  is_credit_note: boolean;
  payment_method: string | null;
  status: string;
  reservation_id: number | null;
  statement_id: number | null;
  owner_approved: boolean;
  cancel_reason: string | null;
  comments: string | null;
  origin: string;
  version: number;
  documents: DocumentJustificatif[];
};

export type Mouvement = { id: number; kind: string; amount: string; currency: string; movement_date: string };

export type Reservation = {
  id: number;
  source: string;
  confirmation_code: string | null;
  check_in: string;
  check_out: string;
  nights: number;
  status: string;
  cancel_reason: string | null;
  guest_label: string | null;
  currency: string;
  statement_id: number | null;
  notes: string | null;
  version: number;
  movements: Mouvement[];
  revenu_net: string;
};
