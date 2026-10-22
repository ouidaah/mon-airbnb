import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import Rapprochement from "./Rapprochement";

afterEach(() => vi.unstubAllGlobals());

const ligne = (statut: string, libelle: string, extra: object = {}) => ({
  statut, libelle, code: "HMTEST0001", voyageur: "U.", source_declaree: "airbnb", declare_du: "2025-12-09",
  declare_au: "2025-12-18", airbnb_du: "2025-12-06", airbnb_au: "2025-12-12", airbnb_revenu: "292.94",
  airbnb_devise: "EUR", airbnb_equivalent_xof: "192156", declare_xof: "251260.00", ecart_xof: "59104.00",
  taux_implicite: "857.72", ...extra,
});

const DONNEES = {
  parite: "1 € = 655,957 FCFA", imports: 1,
  synthese: {
    ecart_change: { libelle: "Concordant (écart de change)", nombre: 11, ecart_xof: "-4660.00", airbnb_equivalent_xof: "0" },
    dates_differentes: { libelle: "Dates différentes", nombre: 1, ecart_xof: "59104.00", airbnb_equivalent_xof: "192156" },
    non_declare: { libelle: "Réservé sur Airbnb, pas encore déclaré", nombre: 2, ecart_xof: "0", airbnb_equivalent_xof: "211179" },
  },
  lignes: [
    ligne("ecart_change", "Concordant (écart de change)", { voyageur: "S.", declare_du: "2025-10-10", airbnb_du: "2025-10-10" }),
    ligne("dates_differentes", "Dates différentes"),
  ],
};

test("par défaut, seuls les séjours à vérifier sont listés ; synthèse chiffrée", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(DONNEES) })));
  render(<MemoryRouter><Rapprochement /></MemoryRouter>);
  const synthese = await screen.findByRole("region", { name: "Synthèse du contrôle" });
  expect(synthese).toHaveTextContent(/2 séjour\(s\)\s*≈\s*211\s179\sFCFA selon Airbnb/);
  expect(synthese).toHaveTextContent(/écart\s*−4\s660\sFCFA/);
  expect(screen.getAllByRole("listitem").filter((li) => li.className === "carte")).toHaveLength(1);
  const carte = screen.getByText("U.").closest("li")!;
  expect(within(carte).getByText("Dates différentes")).toBeInTheDocument();
  expect(carte).toHaveTextContent(/06\/12\/2025 → 12\/12\/2025/);
  await userEvent.click(screen.getByLabelText(/Afficher aussi les séjours concordants/));
  expect(screen.getAllByRole("listitem").filter((li) => li.className === "carte")).toHaveLength(2);
});
