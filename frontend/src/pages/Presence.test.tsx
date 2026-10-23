import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import Presence from "./Presence";

afterEach(() => vi.unstubAllGlobals());

const CAPTURE = {
  id: 7, mois: "2026-09", pris_le: "2026-10-23", document_id: 3, couvert_du: "2026-09-24", couvert_au: "2026-09-30",
  valide_le: null, jours_detectes: [],
};
const MOIS = {
  mois: "2026-09",
  jours: Array.from({ length: 30 }, (_, i) => ({
    date: `2026-09-${String(i + 1).padStart(2, "0")}`, etat: i + 1 >= 24 ? "detecte" : "non_couvert",
  })),
  captures: [CAPTURE],
};
const SYNTHESE = {
  couverture: { premier: "2026-09-24", dernier: "2026-10-23", jours_observes: 30, jours_detectes: 18 },
  periodes: [
    { debut: "2026-09-24", fin: "2026-10-06", duree: 13, nature: "probable", sans_sejour: true },
    { debut: "2026-10-17", fin: "2026-10-23", duree: 7, nature: "probable", sans_sejour: false },
  ],
  presences_sans_sejour: [{ debut: "2026-09-24", fin: "2026-10-06", duree: 13, nature: "probable", sans_sejour: true }],
  sejours_sans_detection: [],
};

function simuler() {
  const envois: { url: string; corps: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === "POST") envois.push({ url, corps: JSON.parse(String(init.body)) });
    const corps = url.startsWith("/api/presence/synthese") ? SYNTHESE : url.startsWith("/api/presence/mois") ? MOIS : CAPTURE;
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(corps) });
  }));
  return envois;
}

test("périodes, jours non couverts distingués des absences", async () => {
  simuler();
  render(<MemoryRouter><Presence /></MemoryRouter>);
  const periodes = await screen.findByRole("region", { name: "Périodes de présence" });
  expect(periodes).toHaveTextContent(/24\/09\/2026 → 06\/10\/2026 · 13 jour\(s\)\s*séjour probable\s*sans séjour déclaré/);
  expect(periodes).toHaveTextContent(/17\/10\/2026 → 23\/10\/2026 · 7 jour\(s\)\s*séjour probable\s*expliqué/);
  expect(screen.getByLabelText("10/09/2026 : non couvert")).toBeInTheDocument();
  expect(screen.getByLabelText("24/09/2026 : détection")).toBeInTheDocument();
});

test("saisie d'une capture : seuls les jours couverts se cochent, envoi des jours cochés", async () => {
  const envois = simuler();
  render(<MemoryRouter><Presence /></MemoryRouter>);
  await userEvent.click(await screen.findByRole("button", { name: "Saisir" }));
  const saisie = screen.getByRole("region", { name: "Saisie de la capture" });
  expect(within(saisie).getByRole("img")).toHaveAttribute("src", "/api/justificatifs/3/fichier");
  expect(within(saisie).getByRole("button", { name: "10/09/2026 (hors capture)" })).toBeDisabled();
  for (const jour of ["24", "25", "26"]) await userEvent.click(within(saisie).getByRole("button", { name: `${jour}/09/2026` }));
  await userEvent.click(within(saisie).getByRole("button", { name: "25/09/2026" })); // décoché
  expect(within(saisie).getByRole("button", { name: "24/09/2026" })).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(within(saisie).getByRole("button", { name: "Valider" }));
  expect(envois).toEqual([{ url: "/api/presence/captures/7/valider",
    corps: { couvert_du: "2026-09-24", couvert_au: "2026-09-30", jours_detectes: ["2026-09-24", "2026-09-26"] } }]);
});
