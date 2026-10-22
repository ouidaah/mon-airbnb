import { type FormEvent, useState } from "react";

import { api } from "../lib/api";
import { aujourdhui, MOYENS_PAIEMENT, NATURES } from "../lib/format";
import { depuisCentimes, versCentimes } from "../lib/montants";
import type { Categorie, Depense, Fournisseur } from "../lib/types";
import { useApi } from "../lib/useApi";
import { Champ, Erreur } from "./ui";

const CHAMPS_TEXTE = ["label", "expense_date", "payment_date", "service_period_start", "service_period_end",
  "invoice_number", "amount_excl_tax", "tax_amount", "amount_total", "currency", "payment_method", "status",
  "comments"] as const;
type Valeurs = Record<(typeof CHAMPS_TEXTE)[number], string> & { category_id: string; supplier_id: string };

function initiales(d?: Depense): Valeurs {
  const v = Object.fromEntries(CHAMPS_TEXTE.map((c) => [c, d ? String(d[c] ?? "") : ""])) as Valeurs;
  return {
    ...v,
    expense_date: v.expense_date || aujourdhui(),
    currency: v.currency || "XOF",
    status: v.status || "a_verifier",
    category_id: d ? String(d.category_id) : "",
    supplier_id: d?.supplier_id ? String(d.supplier_id) : "",
  };
}

function montant(saisie: string): string | null {
  if (!saisie.trim()) return null;
  const c = versCentimes(saisie);
  if (c === null) throw new Error(`Montant illisible : « ${saisie} »`);
  return depuisCentimes(c);
}

export default function FormulaireDepense({ depense, onEnregistre }: { depense?: Depense; onEnregistre: (d: Depense) => void }) {
  const categories = useApi<Categorie[]>("/api/categories");
  const fournisseurs = useApi<Fournisseur[]>("/api/fournisseurs");
  const [v, setV] = useState<Valeurs>(initiales(depense));
  const [erreur, setErreur] = useState<string | null>(null);
  const maj = (champ: keyof Valeurs) => (e: { target: { value: string } }) => setV({ ...v, [champ]: e.target.value });
  const nature = categories.donnees?.find((c) => String(c.id) === v.category_id)?.nature;

  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    try {
      const corps = {
        category_id: Number(v.category_id),
        supplier_id: v.supplier_id ? Number(v.supplier_id) : null,
        label: v.label,
        expense_date: v.expense_date,
        payment_date: v.payment_date || null,
        service_period_start: v.service_period_start || null,
        service_period_end: v.service_period_end || null,
        invoice_number: v.invoice_number || null,
        amount_excl_tax: montant(v.amount_excl_tax),
        tax_amount: montant(v.tax_amount),
        amount_total: montant(v.amount_total),
        currency: v.currency,
        payment_method: v.payment_method || null,
        status: v.status,
        comments: v.comments || null,
        ...(depense ? { version: depense.version, reservation_id: depense.reservation_id } : {}),
      };
      const resultat = depense
        ? await api<Depense>(`/api/depenses/${depense.id}`, { methode: "PATCH", corps })
        : await api<Depense>("/api/depenses", { methode: "POST", corps });
      onEnregistre(resultat);
    } catch (err) {
      setErreur((err as Error).message);
    }
  };

  return (
    <form onSubmit={soumettre} className="grille-champs">
      <Champ libelle="Libellé"><input value={v.label} onChange={maj("label")} required maxLength={200} /></Champ>
      <Champ libelle="Catégorie" aide={nature ? NATURES[nature] : undefined}>
        <select value={v.category_id} onChange={maj("category_id")} required>
          <option value="">—</option>
          {categories.donnees?.filter((c) => c.is_active || String(c.id) === v.category_id).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </Champ>
      <Champ libelle="Fournisseur / bénéficiaire">
        <select value={v.supplier_id} onChange={maj("supplier_id")}>
          <option value="">—</option>
          {fournisseurs.donnees?.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select>
      </Champ>
      <Champ libelle="Montant total"><input inputMode="decimal" value={v.amount_total} onChange={maj("amount_total")} required /></Champ>
      <Champ libelle="Devise">
        <select value={v.currency} onChange={maj("currency")}><option>XOF</option><option>EUR</option><option>USD</option></select>
      </Champ>
      <Champ libelle="Montant HT (facultatif)"><input inputMode="decimal" value={v.amount_excl_tax} onChange={maj("amount_excl_tax")} /></Champ>
      <Champ libelle="Taxes (facultatif)"><input inputMode="decimal" value={v.tax_amount} onChange={maj("tax_amount")} /></Champ>
      <Champ libelle="Date de la dépense"><input type="date" value={v.expense_date} onChange={maj("expense_date")} required /></Champ>
      <Champ libelle="Statut">
        <select value={v.status} onChange={maj("status")}>
          <option value="a_verifier">À vérifier</option><option value="a_payer">À payer</option><option value="paye">Payé</option>
        </select>
      </Champ>
      <Champ libelle="Date de paiement"><input type="date" value={v.payment_date} onChange={maj("payment_date")} required={v.status === "paye"} /></Champ>
      <Champ libelle="Moyen de paiement">
        <select value={v.payment_method} onChange={maj("payment_method")}>
          <option value="">—</option>
          {Object.entries(MOYENS_PAIEMENT).map(([val, l]) => <option key={val} value={val}>{l}</option>)}
        </select>
      </Champ>
      <Champ libelle="N° de facture"><input value={v.invoice_number} onChange={maj("invoice_number")} maxLength={60} /></Champ>
      <Champ libelle="Période couverte : début" aide="Ex. facture d'eau de janvier-février"><input type="date" value={v.service_period_start} onChange={maj("service_period_start")} /></Champ>
      <Champ libelle="Période couverte : fin"><input type="date" value={v.service_period_end} onChange={maj("service_period_end")} /></Champ>
      <Champ libelle="Commentaires"><textarea value={v.comments} onChange={maj("comments")} rows={2} /></Champ>
      <Erreur message={erreur} />
      <button type="submit">{depense ? "Enregistrer les modifications" : "Enregistrer la dépense"}</button>
    </form>
  );
}
