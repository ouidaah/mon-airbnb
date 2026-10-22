import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import Calendrier from "./Calendrier";

afterEach(() => vi.unstubAllGlobals());

const jour = (n: number, extra: object = {}) => ({
  date: `2026-11-${String(n).padStart(2, "0")}`, sejour: null, airbnb: null, blocage: null, ecarts: [], ...extra,
});

const VUE = {
  mois: "2026-11",
  fenetre: { debut: "2026-11-03", fin: "2026-11-25" },
  jours: Array.from({ length: 30 }, (_, i) => {
    const n = i + 1;
    if (n >= 3 && n < 8) return jour(n, { airbnb: { kind: "reserve", code: "HMABCD1234" }, ecarts: ["airbnb_non_declare"] });
    if (n >= 10 && n < 15) return jour(n, { sejour: { id: 2, source: "agence", libelle: "B", arrivee: n === 10 }, airbnb: { kind: "bloque", code: null } });
    return jour(n);
  }),
  ecarts_du_mois: [{ type: "airbnb_non_declare", debut: "2026-11-03", fin: "2026-11-08", nuits: 5,
    message: "Nuits réservées sur Airbnb sans séjour déclaré dans les comptes rendus" }],
};

test("calendrier : légende, jours à vérifier signalés autrement que par la couleur, détail au toucher", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string) => Promise.resolve({
    ok: true, status: 200, json: () => Promise.resolve(url.startsWith("/api/blocages") ? [] : VUE),
  })));
  render(<MemoryRouter><Calendrier /></MemoryRouter>);

  const jour3 = await screen.findByRole("gridcell", { name: /03\/11\/2026 : Réservé sur Airbnb \(HMABCD1234\), à vérifier/ });
  expect(jour3).toHaveTextContent("!");
  expect(screen.getByRole("gridcell", { name: /10\/11\/2026 : Séjour déclaré : B \(Agence \(hors Airbnb\)\), Bloqué sur Airbnb$/ })).toBeInTheDocument();
  expect(screen.getByRole("list", { name: "Légende" })).toHaveTextContent("À vérifier");

  await userEvent.click(jour3);
  expect(screen.getByRole("region", { name: "Détail du jour" })).toHaveTextContent("Réservé sur Airbnb (HMABCD1234)");
  expect(screen.getByRole("region", { name: "Écarts avec le calendrier Airbnb" }))
    .toHaveTextContent("03/11/2026 → 08/11/2026 · 5 nuit(s)");
});
