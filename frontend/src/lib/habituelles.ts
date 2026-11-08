// Dépenses habituelles : celles qui reviennent dans l'historique (ménage, internet, linge…), proposées en un
// toucher à la saisie. Calculé à l'écran à partir des dépenses récentes : aucune donnée supplémentaire stockée.

import type { Depense } from "./types";

export type Habituelle = { libelle: string; montant: string; devise: string; categorie: number; fois: number };

/** Libellés revenus au moins deux fois, du plus fréquent au moins fréquent ; montant et catégorie de la dernière. */
export function depensesHabituelles(depenses: Depense[], maximum = 4): Habituelle[] {
  const groupes = new Map<string, { derniere: Depense; fois: number }>();
  for (const d of depenses) {
    if (d.status === "annule" || d.is_credit_note) continue;
    const cle = d.label.trim().toLocaleLowerCase("fr");
    const g = groupes.get(cle);
    if (!g) groupes.set(cle, { derniere: d, fois: 1 });
    else {
      g.fois += 1;
      if (d.expense_date > g.derniere.expense_date) g.derniere = d;
    }
  }
  return [...groupes.values()]
    .filter((g) => g.fois >= 2)
    .sort((a, b) => b.fois - a.fois || b.derniere.expense_date.localeCompare(a.derniere.expense_date))
    .slice(0, maximum)
    .map(({ derniere: d, fois }) => ({
      libelle: d.label.trim(), montant: d.amount_total, devise: d.currency, categorie: d.category_id, fois,
    }));
}

/** Catégories proposées en pastilles : les plus utilisées, complétées par les plus courantes si l'historique est court. */
export function categoriesFrequentes(depenses: Depense[], parDefaut: number[], maximum = 6): number[] {
  const comptes = new Map<number, number>();
  for (const d of depenses) {
    if (d.status !== "annule") comptes.set(d.category_id, (comptes.get(d.category_id) ?? 0) + 1);
  }
  const triees = [...comptes.entries()].sort((a, b) => b[1] - a[1]).map(([id]) => id);
  return [...new Set([...triees, ...parDefaut])].slice(0, maximum);
}
