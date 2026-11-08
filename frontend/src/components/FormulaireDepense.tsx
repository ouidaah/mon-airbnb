import { type ChangeEvent, type FormEvent, useId, useState } from "react";

import { api } from "../lib/api";
import { aujourdhui, MOYENS_PAIEMENT, NATURES } from "../lib/format";
import { categoriesFrequentes, depensesHabituelles, type Habituelle } from "../lib/habituelles";
import { depuisCentimes, equivalentEuros, formaterMontant, formaterSaisie, versCentimes } from "../lib/montants";
import type { Categorie, Depense, DocumentJustificatif, Fournisseur } from "../lib/types";
import { useApi } from "../lib/useApi";
import { useNotifier } from "./Notifications";
import { Champ, Erreur } from "./ui";

// Saisie en 20 secondes : montant, libellé, catégorie, date, et la facture dans le même geste. Le reste (fournisseur,
// HT et taxes, paiement, n° de facture, période couverte, commentaires) est replié sous « Plus de détails ».

const CHAMPS_TEXTE = ["label", "expense_date", "payment_date", "service_period_start", "service_period_end",
  "invoice_number", "amount_excl_tax", "tax_amount", "amount_total", "currency", "payment_method", "status",
  "comments"] as const;
type Valeurs = Record<(typeof CHAMPS_TEXTE)[number], string> & { category_id: string; supplier_id: string };
const DETAILS: (keyof Valeurs)[] = ["supplier_id", "amount_excl_tax", "tax_amount", "payment_date", "payment_method",
  "invoice_number", "service_period_start", "service_period_end", "comments"];
// Pastilles proposées tant que l'historique ne suffit pas à trouver les catégories les plus utilisées
const CATEGORIES_COURANTES = ["menage", "linge", "consommables", "eau", "internet", "maintenance"];

function initiales(d?: Depense): Valeurs {
  const v = Object.fromEntries(CHAMPS_TEXTE.map((c) => [c, d ? String(d[c] ?? "") : ""])) as Valeurs;
  return {
    ...v,
    amount_total: v.amount_total ? formaterSaisie(v.amount_total.replace(/\.00$/, "")) : "",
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
  // Historique récent : dépenses habituelles et catégories les plus utilisées (seulement à la création)
  const recentes = useApi<{ depenses: Depense[] }>(depense ? null : "/api/depenses?limite=200");
  const notifier = useNotifier();
  const idMontant = useId();
  const [v, setV] = useState<Valeurs>(initiales(depense));
  const [fichier, setFichier] = useState<File | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [detailsOuverts] = useState(() => DETAILS.some((c) => initiales(depense)[c] !== "") || (depense?.status ?? "a_verifier") !== "a_verifier");
  const maj = (champ: keyof Valeurs) => (e: { target: { value: string } }) => setV({ ...v, [champ]: e.target.value });

  const actives = categories.donnees?.filter((c) => c.is_active || String(c.id) === v.category_id) ?? [];
  const parCle = new Map(actives.map((c) => [c.system_key, c.id]));
  const historique = recentes.donnees?.depenses ?? [];
  const pastilles = categoriesFrequentes(
    historique.filter((d) => d.category_id !== parCle.get("commission_conciergerie")),
    CATEGORIES_COURANTES.map((k) => parCle.get(k)).filter((id): id is number => id !== undefined),
  ).map((id) => actives.find((c) => c.id === id)).filter((c): c is Categorie => c !== undefined);
  const autre = !pastilles.some((c) => String(c.id) === v.category_id);
  const habituelles = depensesHabituelles(historique);
  const nature = actives.find((c) => String(c.id) === v.category_id)?.nature;
  const euros = v.currency === "XOF" ? equivalentEuros(versCentimes(v.amount_total) === null ? null : montant(v.amount_total)) : null;

  const reprendre = (h: Habituelle) =>
    setV({ ...v, label: h.libelle, amount_total: formaterSaisie(h.montant.replace(/\.00$/, "")), currency: h.devise,
      category_id: String(h.categorie) });

  const choisirFichier = (e: ChangeEvent<HTMLInputElement>) => setFichier(e.target.files?.[0] ?? null);

  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    if (!v.category_id) return setErreur("Choisissez une catégorie.");
    setEnvoi(true);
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
      let message = depense ? "Dépense modifiée" : "Dépense enregistrée";
      if (fichier) {
        // La dépense est déjà enregistrée : un justificatif refusé ne l'annule pas, il se rajoute depuis sa fiche
        try {
          const formulaire = new FormData();
          formulaire.append("fichier", fichier);
          const r = await api<{ document: DocumentJustificatif }>("/api/justificatifs", { methode: "POST", formulaire });
          await api(`/api/depenses/${resultat.id}/justificatifs/${r.document.id}`, { methode: "POST" });
          message = "Dépense enregistrée avec sa facture";
        } catch (err) {
          message = `Dépense enregistrée, mais la facture n'a pas été jointe : ${(err as Error).message}`;
        }
      }
      notifier(message);
      onEnregistre(resultat);
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <form onSubmit={soumettre} className="saisie-depense" aria-label={depense ? "Modifier la dépense" : "Nouvelle dépense"}>
      {habituelles.length > 0 && (
        <fieldset className="habituelles">
          <legend>Reprendre une dépense habituelle</legend>
          <div className="pastilles">
            {habituelles.map((h) => (
              <button key={h.libelle} type="button" className="pastille" onClick={() => reprendre(h)}
                aria-pressed={v.label === h.libelle}>
                {h.libelle} · {formaterMontant(h.montant, h.devise)}
              </button>
            ))}
          </div>
        </fieldset>
      )}

      <div className="montant-saisie">
        <label htmlFor={idMontant}>Montant</label>
        <span className="montant-ligne">
          <input id={idMontant} inputMode="decimal" value={v.amount_total} placeholder="0" required autoComplete="off"
            onChange={(e) => setV({ ...v, amount_total: formaterSaisie(e.target.value) })} />
          <span className="devise">{v.currency === "XOF" ? "FCFA" : v.currency}</span>
        </span>
        {euros && <small className="discret">{euros}</small>}
      </div>

      <Champ libelle="Libellé">
        <input value={v.label} onChange={maj("label")} required maxLength={200} placeholder="Ex. : Plombier, Isocèl, Draps" />
      </Champ>

      <fieldset className="categories">
        <legend>Catégorie{nature ? <span className="discret"> · {NATURES[nature]}</span> : null}</legend>
        <div className="pastilles">
          {pastilles.map((c) => (
            <label key={c.id} className="pastille">
              <input type="radio" name="categorie" value={c.id} checked={v.category_id === String(c.id)}
                onChange={maj("category_id")} />
              {c.name}
            </label>
          ))}
        </div>
        <Champ libelle="Autre catégorie">
          <select value={autre ? v.category_id : ""} onChange={maj("category_id")}>
            <option value="">—</option>
            {actives.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </Champ>
      </fieldset>

      <Champ libelle="Date"><input type="date" value={v.expense_date} onChange={maj("expense_date")} required /></Champ>

      {!depense && (
        <label className="justificatif-saisie">
          <input type="file" accept="application/pdf,image/jpeg,image/png" onChange={choisirFichier} />
          <span>{fichier ? `Facture : ${fichier.name}` : "Photographier ou joindre la facture"}</span>
          <small className="discret">{fichier ? "Elle sera jointe à l'enregistrement" : "Photo ou PDF · facultatif"}</small>
        </label>
      )}

      <details className="details-depense" open={detailsOuverts || undefined}>
        <summary>Plus de détails (facultatif)</summary>
        <div className="grille-champs">
          <Champ libelle="Fournisseur / bénéficiaire">
            <select value={v.supplier_id} onChange={maj("supplier_id")}>
              <option value="">—</option>
              {fournisseurs.donnees?.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </Champ>
          <Champ libelle="Devise">
            <select value={v.currency} onChange={maj("currency")}><option>XOF</option><option>EUR</option><option>USD</option></select>
          </Champ>
          <Champ libelle="Montant HT"><input inputMode="decimal" value={v.amount_excl_tax} onChange={maj("amount_excl_tax")} /></Champ>
          <Champ libelle="Taxes"><input inputMode="decimal" value={v.tax_amount} onChange={maj("tax_amount")} /></Champ>
          <Champ libelle="Statut">
            <select value={v.status} onChange={maj("status")}>
              <option value="a_verifier">À vérifier</option><option value="a_payer">À payer</option><option value="paye">Payé</option>
            </select>
          </Champ>
          <Champ libelle="Date de paiement" aide={v.status === "paye" ? "Obligatoire pour une dépense payée" : undefined}>
            <input type="date" value={v.payment_date} onChange={maj("payment_date")} />
          </Champ>
          <Champ libelle="Moyen de paiement">
            <select value={v.payment_method} onChange={maj("payment_method")}>
              <option value="">—</option>
              {Object.entries(MOYENS_PAIEMENT).map(([val, l]) => <option key={val} value={val}>{l}</option>)}
            </select>
          </Champ>
          <Champ libelle="N° de facture"><input value={v.invoice_number} onChange={maj("invoice_number")} maxLength={60} /></Champ>
          <Champ libelle="Période couverte : début" aide="Ex. facture d'eau de janvier-février">
            <input type="date" value={v.service_period_start} onChange={maj("service_period_start")} />
          </Champ>
          <Champ libelle="Période couverte : fin"><input type="date" value={v.service_period_end} onChange={maj("service_period_end")} /></Champ>
          <Champ libelle="Commentaires"><textarea value={v.comments} onChange={maj("comments")} rows={2} /></Champ>
        </div>
      </details>

      <Erreur message={erreur} />
      <button type="submit" className="bouton-principal" disabled={envoi}>
        {envoi ? "Enregistrement…" : depense ? "Enregistrer les modifications" : "Enregistrer la dépense"}
      </button>
    </form>
  );
}
