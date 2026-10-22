export function formaterDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [a, m, j] = iso.slice(0, 10).split("-");
  return `${j}/${m}/${a}`;
}

export const STATUTS_DEPENSE: Record<string, string> = {
  a_payer: "À payer",
  paye: "Payé",
  a_verifier: "À vérifier",
  annule: "Annulé",
};

export const SOURCES: Record<string, string> = {
  airbnb: "Airbnb",
  agence: "Agence (hors Airbnb)",
  direct: "Direct",
  autre: "Autre",
};

export const MOYENS_PAIEMENT: Record<string, string> = {
  especes: "Espèces",
  virement: "Virement",
  mobile_money: "Mobile Money",
  carte: "Carte",
  cheque: "Chèque",
  paye_par_conciergerie: "Payé par la conciergerie",
  retenu_sur_reversement: "Retenu sur reversement",
  autre: "Autre",
};

export const NATURES: Record<string, string> = {
  exploitation: "Charge d'exploitation",
  investissement: "Investissement (hors résultat)",
  hors_resultat: "Hors résultat",
};

export const MOUVEMENTS: Record<string, string> = {
  montant_declare: "Montant déclaré (conciergerie)",
  hebergement: "Hébergement",
  menage_voyageur: "Ménage payé par le voyageur",
  frais_service_hote: "Frais de service Airbnb (négatif)",
  taxe_retenue: "Taxe retenue (négatif)",
  taxe_sejour_collectee: "Taxe de séjour collectée (hors revenu)",
  ajustement: "Ajustement",
  remboursement: "Remboursement (négatif)",
  indemnite_annulation: "Indemnité d'annulation",
  resolution: "Résolution",
  autre_retenue: "Autre retenue (négatif)",
};

export function aujourdhui(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
