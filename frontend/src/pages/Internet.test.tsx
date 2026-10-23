import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import Internet from "./Internet";

afterEach(() => vi.unstubAllGlobals());

const cr = (numero: number, declare: string, rechargements: string[]) => ({
  numero, statement_id: numero, debut: "2026-05-05", fin: "2026-06-05", declare, rechargements,
  cumul_declare: "0", cumul_recharge: "0", ecart_cumule: "0",
});

const DONNEES = {
  recharges: [
    { id: 1, jour: "2025-12-24", compte: "7000014198", montant: "15000.00", jusqu_au: "2026-01-24T15:19", paye_en_ligne: true },
    { id: 2, jour: "2026-05-18", compte: "7000014198", montant: "15000.00", jusqu_au: "2026-06-25T21:57", paye_en_ligne: false },
  ],
  coupures: [{ du: "2026-06-25", au: "2026-07-06", jours: 11, en_cours: false }],
  comptes_rendus: [cr(8, "15000.00", ["2026-05-18"]), cr(9, "15000.00", [])],
  totaux: { declare: "135000.00", recharge_periode: "150000.00", nombre_periode: 10 },
  depassement: null,
  tolerance_jours: 15,
  dernier_releve: { date: "2026-10-23T05:15:00+00:00", statut: "ok", message: "0 nouveau(x) rechargement(s), 13 au total" },
};

test("contrôle concordant, coupures et relevé manuel", async () => {
  const appels: string[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    appels.push(`${init?.method ?? "GET"} ${url}`);
    const corps = url.endsWith("/releve") ? { nouveaux: 1, total: 14 } : DONNEES;
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(corps) });
  }));
  render(<MemoryRouter><Internet /></MemoryRouter>);
  const controle = await screen.findByRole("region", { name: "Contrôle des comptes rendus" });
  expect(controle).toHaveTextContent(/135\s000\sFCFA/);
  expect(controle).toHaveTextContent(/150\s000\sFCFA \(10 rechargements\)/);
  expect(controle).toHaveTextContent("Concordant");
  expect(screen.getByText("25/06/2026 → 06/07/2026")).toBeInTheDocument();
  expect(screen.getByText("payé en ligne")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Relever maintenant" }));
  expect(await screen.findByRole("status")).toHaveTextContent("1 nouveau(x) rechargement(s), 14 au total.");
  expect(appels).toContain("POST /api/internet/releve");
});

test("un dépassement cumulé est signalé « à vérifier »", async () => {
  const depassement = { ...cr(9, "15000.00", []), ecart_cumule: "30000.00" };
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({
    ok: true, status: 200, json: () => Promise.resolve({ ...DONNEES, depassement }),
  })));
  render(<MemoryRouter><Internet /></MemoryRouter>);
  const controle = await screen.findByRole("region", { name: "Contrôle des comptes rendus" });
  expect(controle).toHaveTextContent(/À vérifier\s*Jusqu'au compte rendu n°9,\s*30\s000\sFCFA déclarés de plus/);
});
