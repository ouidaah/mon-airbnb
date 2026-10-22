import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import TableauDeBord from "./TableauDeBord";

afterEach(() => vi.unstubAllGlobals());

const ind = (cle: string, libelle: string, valeur: string | null, unite: string, fiabilite: string) =>
  ({ cle, libelle, valeur, unite, fiabilite, definition: `Définition de ${libelle}` });

const REPONSE = {
  debut: "2025-10",
  fin: "2026-09",
  indicateurs: [
    ind("revenu_net", "Revenu net", "4679389.00", "XOF", "declare"),
    ind("resultat", "Résultat d'exploitation estimé", "3250159.00", "XOF", "estime"),
    ind("versements_recus", "Versements reçus", "0", "XOF", "verifie"),
    ind("revenu_brut", "Revenu brut Airbnb", null, "XOF", "indisponible"),
    ind("taux_occupation", "Taux d'occupation", "60.4", "%", "declare"),
  ],
  mois: [
    { mois: "2025-10", couverture: "complet", revenu_net: "461620.00", charges_totales: "120000.00", resultat: "341620.00", taux_occupation: "73.1" },
    { mois: "2026-09", couverture: "non_couvert", revenu_net: "26958.00", charges_totales: "0", resultat: "26958.00", taux_occupation: "20.0" },
  ],
  categories: [{ cle: "commission_conciergerie", nom: "Commission de conciergerie", nature: "exploitation", montant: "805287.00" }],
  avertissements: ["Mois sans compte rendu complet (données insuffisantes ou partielles) : 2026-09."],
  investissement: {
    mise_de_depart: "10607130.00", dont_caution: "960000.00", avant_le: "2025-10-06", parts_annoncees: "3221158.00",
    versements_recus: "0", pct_annonce: "30.4", pct_recu: "0.0", definition: "Investissements avant l'ouverture.",
  },
};

test("indicateurs, fiabilité, définitions, mois incomplets et tableau équivalent", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(REPONSE) })));
  render(<MemoryRouter><TableauDeBord /></MemoryRouter>);

  const financiers = await screen.findByRole("region", { name: "Indicateurs financiers" });
  expect(financiers).toHaveTextContent(/Revenu net\s*4\s679\s389\sFCFA\s*Déclaré/);
  expect(financiers).toHaveTextContent(/Résultat d'exploitation estimé\s*3\s250\s159\sFCFA\s*Estimé/);
  expect(within(financiers).getAllByText("Définition")).toHaveLength(3);
  expect(screen.getByRole("region", { name: "Activité" })).toHaveTextContent(/Revenu brut Airbnb\s*—\s*Non disponible/);
  expect(screen.getByText(/2026-09\./)).toBeInTheDocument();

  const graphique = screen.getByRole("figure", { name: "Revenu net et charges par mois (FCFA)" });
  expect(within(graphique).getAllByText("Charges (loyer et commission compris)")).toHaveLength(2); // légende + en-tête du tableau
  expect(within(graphique).getByText("sep*")).toBeInTheDocument(); // mois incomplet signalé
  const lignes = within(graphique).getAllByRole("row");
  expect(lignes[2]).toHaveTextContent(/sept\. 2026 \*\s*26\s958\sFCFA/);
});

test("section investissement : mise de départ et part réellement récupérée", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(REPONSE) })));
  render(<MemoryRouter><TableauDeBord /></MemoryRouter>);
  const section = await screen.findByRole("region", { name: "Votre investissement" });
  expect(section).toHaveTextContent(/Mise de départ \(avant le 06\/10\/2025\)\s*10\s607\s130\sFCFA/);
  expect(section).toHaveTextContent(/selon les comptes rendus\s*3\s221\s158\sFCFA · 30,4 %/);
  expect(section).toHaveTextContent(/Réellement récupéré \(versements reçus\)\s*0\sFCFA · 0,0 %/);
});
