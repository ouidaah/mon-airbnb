import { categoriesFrequentes, depensesHabituelles } from "./habituelles";
import { formaterSaisie } from "./montants";
import type { Depense } from "./types";

const d = (id: number, label: string, date: string, montant: string, categorie = 1, statut = "paye") =>
  ({ id, label, expense_date: date, amount_total: montant, currency: "XOF", category_id: categorie, status: statut,
     is_credit_note: false }) as Depense;

test("dépenses habituelles : revenues au moins deux fois, montant et catégorie de la dernière", () => {
  const liste = [
    d(1, "Entretien", "2026-08-05", "20000.00", 2), d(2, "entretien ", "2026-09-05", "40000.00", 2),
    d(3, "Entretien", "2026-10-05", "20000.00", 2), d(4, "Isocèl", "2026-09-05", "15000.00", 7),
    d(5, "Isocèl", "2026-10-05", "15000.00", 7), d(6, "Plombier", "2026-10-01", "9000.00", 8),
    d(7, "Isocèl", "2026-10-06", "99999.00", 7, "annule"),
  ];
  expect(depensesHabituelles(liste)).toEqual([
    { libelle: "Entretien", montant: "20000.00", devise: "XOF", categorie: 2, fois: 3 },
    { libelle: "Isocèl", montant: "15000.00", devise: "XOF", categorie: 7, fois: 2 },
  ]);
});

test("catégories en pastilles : les plus utilisées d'abord, complétées par défaut, sans doublon", () => {
  const liste = [d(1, "a", "2026-01-01", "1", 5), d(2, "b", "2026-01-01", "1", 5), d(3, "c", "2026-01-01", "1", 9)];
  expect(categoriesFrequentes(liste, [9, 2, 3, 4, 6, 7], 4)).toEqual([5, 9, 2, 3]);
});

test("montant mis en forme pendant la saisie", () => {
  expect(formaterSaisie("20000")).toBe("20 000");
  expect(formaterSaisie("1 234567")).toBe("1 234 567");
  expect(formaterSaisie("12500,5")).toBe("12 500,5");
  expect(formaterSaisie("12500.50")).toBe("12 500,50");
  expect(formaterSaisie("")).toBe("");
  expect(formaterSaisie("12a")).toBe("12a");
});
