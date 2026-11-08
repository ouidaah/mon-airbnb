import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";

import FormulaireDepense from "./FormulaireDepense";
import { Notifications } from "./Notifications";

afterEach(() => vi.unstubAllGlobals());

const CATEGORIES = [
  { id: 1, name: "Commission de conciergerie", nature: "exploitation", parent_id: null, system_key: "commission_conciergerie", is_active: true },
  { id: 2, name: "Ménage", nature: "exploitation", parent_id: null, system_key: "menage", is_active: true },
  { id: 3, name: "Linge et blanchisserie", nature: "exploitation", parent_id: null, system_key: "linge", is_active: true },
  { id: 7, name: "Internet", nature: "exploitation", parent_id: null, system_key: "internet", is_active: true },
  { id: 8, name: "Maintenance et réparations", nature: "exploitation", parent_id: null, system_key: "maintenance", is_active: true },
  { id: 9, name: "Équipements et mobilier", nature: "investissement", parent_id: null, system_key: "equipements", is_active: true },
];
const passee = (id: number, label: string, date: string, montant: string, categorie: number) => ({
  id, label, expense_date: date, amount_total: montant, currency: "XOF", category_id: categorie, status: "a_verifier",
  is_credit_note: false,
});
const HISTORIQUE = [
  passee(1, "Isocèl", "2026-09-05", "15000.00", 7), passee(2, "Isocèl", "2026-10-05", "15000.00", 7),
  passee(3, "Entretien", "2026-10-05", "20000.00", 2),
];

function simuler() {
  const appels: { url: string; methode: string; corps?: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const methode = init?.method ?? "GET";
    appels.push({ url, methode, corps: typeof init?.body === "string" ? JSON.parse(init.body) : init?.body });
    const repondre = (corps: unknown, status = 200) =>
      Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(corps) });
    if (url === "/api/categories") return repondre(CATEGORIES);
    if (url === "/api/fournisseurs") return repondre([]);
    if (url.startsWith("/api/depenses?")) return repondre({ depenses: HISTORIQUE, total_par_devise: {}, nombre: 3 });
    if (methode === "POST" && url === "/api/depenses") return repondre({ ...passee(42, "Isocèl", "2026-11-08", "15000.00", 7), documents: [] }, 201);
    if (methode === "POST" && url === "/api/justificatifs") return repondre({ document: { id: 5 }, deja_present: false }, 201);
    if (methode === "POST" && url === "/api/depenses/42/justificatifs/5") return repondre({});
    return repondre({ detail: "inconnu" }, 404);
  }));
  return appels;
}

test("saisie rapide : dépense habituelle en un toucher, facture jointe dans le même envoi", async () => {
  const appels = simuler();
  const enregistre = vi.fn();
  render(<Notifications><FormulaireDepense onEnregistre={enregistre} /></Notifications>);

  // Seule « Isocèl » revient deux fois : c'est la seule dépense habituelle proposée
  const habituelles = await screen.findByRole("group", { name: "Reprendre une dépense habituelle" });
  expect(within(habituelles).getAllByRole("button").map((b) => b.textContent?.replace(/\s/g, " "))).toEqual(["Isocèl · 15 000 FCFA"]);
  // Les détails sont repliés : 4 champs visibles
  expect(screen.getByText("Plus de détails (facultatif)").closest("details")).not.toHaveAttribute("open");

  await userEvent.click(within(habituelles).getByRole("button"));
  expect(screen.getByLabelText("Montant")).toHaveValue("15 000");
  expect(screen.getByLabelText("Libellé")).toHaveValue("Isocèl");
  expect(screen.getByRole("radio", { name: "Internet" })).toBeChecked();
  expect(screen.getByText("≈ 23 €")).toBeInTheDocument();
  // La commission (générée par les comptes rendus) n'est jamais proposée en pastille
  expect(screen.queryByRole("radio", { name: "Commission de conciergerie" })).toBeNull();

  const facture = new File(["%PDF-1.4"], "isocel-novembre.pdf", { type: "application/pdf" });
  await userEvent.upload(screen.getByLabelText(/Photographier ou joindre la facture/), facture);
  expect(screen.getByText("Facture : isocel-novembre.pdf")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer la dépense" }));

  expect(await screen.findByText(/Dépense enregistrée avec sa facture/)).toBeInTheDocument();
  expect(enregistre).toHaveBeenCalledOnce();
  const creation = appels.find((a) => a.methode === "POST" && a.url === "/api/depenses");
  expect(creation?.corps).toMatchObject({ label: "Isocèl", amount_total: "15000.00", category_id: 7, currency: "XOF", status: "a_verifier" });
  expect(appels.some((a) => a.url === "/api/depenses/42/justificatifs/5")).toBe(true);
});

test("montant mis en forme pendant la frappe, catégorie obligatoire", async () => {
  simuler();
  render(<Notifications><FormulaireDepense onEnregistre={vi.fn()} /></Notifications>);
  await screen.findByRole("radio", { name: "Ménage" });
  await userEvent.type(screen.getByLabelText("Montant"), "125000");
  expect(screen.getByLabelText("Montant")).toHaveValue("125 000");
  await userEvent.type(screen.getByLabelText("Libellé"), "Plombier");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer la dépense" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Choisissez une catégorie.");
  await userEvent.selectOptions(screen.getByLabelText("Autre catégorie"), "Équipements et mobilier");
  expect(screen.getByText(/Investissement/i)).toBeInTheDocument(); // nature rappelée à côté de « Catégorie »
});
