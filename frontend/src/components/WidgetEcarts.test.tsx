import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import type { CompteRendu, Ecart, Solde } from "../lib/types";
import WidgetEcarts from "./WidgetEcarts";

const SOLDE = { parts_declarees: "3221158.00", parts_recalculees: "3221156.80" } as Solde;

function cr(id: number, ecarts: Partial<Ecart>[]): CompteRendu {
  return { id, number: id, ecarts } as unknown as CompteRendu;
}

// Écarts réels des comptes rendus 1 à 10 (docs/09)
const COMPTES = [
  cr(1, [{ libelle: "Reste à amortir", ecart: "23840.00" }]),
  cr(2, []),
  cr(9, [{ libelle: "Reste à amortir", ecart: "44000.00" }]),
  cr(10, [{ libelle: "Chiffre d'affaires cumulé", ecart: "-428033.00" }, { libelle: "Bénéfice cumulé", ecart: "434850.00" }]),
];

test("totalise l'impact sur les parts dues, pas la somme trompeuse des écarts", () => {
  render(<MemoryRouter><WidgetEcarts comptes={COMPTES} solde={SOLDE} /></MemoryRouter>);
  const widget = screen.getByRole("region", { name: "Écarts dans les comptes rendus" });
  expect(widget).toHaveTextContent(/Impact sur ce qui vous est dû\s*1,20\sFCFA\s*en votre faveur/);
  expect(widget).toHaveTextContent("4 dans 3 compte(s) rendu(s)");
  expect(widget).not.toHaveTextContent(/74\s657/); // la somme brute des écarts n'est jamais affichée
  expect(within(widget).getAllByText("présentation")).toHaveLength(4);
  expect(within(widget).getByRole("link", { name: "N°10 · Bénéfice cumulé" })).toHaveAttribute("href", "/comptes-rendus/10");
});

test("un écart sur la part due est signalé comme tel", () => {
  const solde = { parts_declarees: "500000.00", parts_recalculees: "480000.00" } as Solde;
  render(<MemoryRouter><WidgetEcarts comptes={[cr(11, [{ libelle: "Part propriétaire (Total 2)", ecart: "20000.00" }])]} solde={solde} /></MemoryRouter>);
  expect(screen.getByText("montant dû")).toBeInTheDocument();
  expect(screen.getByRole("region")).toHaveTextContent(/20\s000\sFCFA\s*en votre faveur/);
});
