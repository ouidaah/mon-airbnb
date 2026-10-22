import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";

import App from "./App";

afterEach(() => vi.unstubAllGlobals());

type Reponse = { status: number; corps?: unknown };

/** Simule l'API : chaque URL (méthode + chemin) renvoie une réponse ; les appels sont enregistrés. */
function simulerApi(routes: Record<string, Reponse | (() => Reponse)>) {
  const appels: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    appels.push({ url, init });
    const cle = `${init?.method ?? "GET"} ${url.split("?")[0]}`;
    const route = routes[cle];
    const r = typeof route === "function" ? route() : route ?? { status: 404, corps: { detail: "inconnu" } };
    return Promise.resolve({ ok: r.status < 400, status: r.status, json: () => Promise.resolve(r.corps) });
  }));
  return appels;
}

const SOLDE = {
  parts_declarees: "3221158.00", parts_recalculees: "3221159.00", versements_recus: "0", solde_du_declare: "3221158.00",
  solde_du_recalcule: "3221159.00", nombre_comptes_rendus: 10, dernier_compte_rendu_fin: "2026-08-19",
  plus_ancienne_part_non_versee: "2025-11-05",
};

test("sans session, l'écran de connexion s'affiche", async () => {
  simulerApi({ "GET /api/auth/session": { status: 401, corps: { detail: "Session absente" } } });
  render(<App />);
  expect(await screen.findByRole("button", { name: "Se connecter" })).toBeInTheDocument();
});

test("un mot de passe refusé affiche le message du serveur et vide le champ", async () => {
  simulerApi({
    "GET /api/auth/session": { status: 401 },
    "POST /api/auth/login": { status: 429, corps: { detail: "Trop de tentatives. Réessayez dans 1 minute(s)." } },
  });
  render(<App />);
  await userEvent.type(await screen.findByLabelText("Identifiant"), "proprietaire");
  await userEvent.type(screen.getByLabelText("Mot de passe"), "mauvais");
  await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Trop de tentatives");
  expect(screen.getByLabelText("Mot de passe")).toHaveValue("");
});

test("après connexion, l'accueil montre le solde dû et les requêtes portent le jeton CSRF", async () => {
  let connecte = false;
  const appels = simulerApi({
    "GET /api/auth/session": () => (connecte ? { status: 200, corps: { username: "proprietaire", csrf_token: "jeton-csrf" } } : { status: 401 }),
    "POST /api/auth/login": () => { connecte = true; return { status: 200, corps: { username: "proprietaire", csrf_token: "jeton-csrf" } }; },
    "GET /api/conciergerie/solde": { status: 200, corps: SOLDE },
    "GET /api/comptes-rendus": { status: 200, corps: [] },
    "GET /api/depenses": { status: 200, corps: { depenses: [], total_par_devise: {}, nombre: 4 } },
    "POST /api/auth/logout": { status: 204 },
  });
  render(<App />);
  await userEvent.type(await screen.findByLabelText("Identifiant"), "proprietaire");
  await userEvent.type(screen.getByLabelText("Mot de passe"), "un mot de passe");
  await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));

  const solde = await screen.findByRole("region", { name: "Solde dû par la conciergerie" });
  expect(solde).toHaveTextContent(/3\s221\s158\sFCFA/); // espaces fines insécables normalisées par le test
  expect(solde).toHaveTextContent("Déclaré par la conciergerie");
  expect(await screen.findByText("4 dépense(s) sans justificatif")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("link", { name: /Plus/ }));
  await userEvent.click(await screen.findByRole("button", { name: "Se déconnecter" }));
  const deconnexion = appels.find((a) => a.url === "/api/auth/logout");
  expect((deconnexion?.init?.headers as Record<string, string>)["X-CSRF-Token"]).toBe("jeton-csrf");
  expect(await screen.findByRole("button", { name: "Se connecter" })).toBeInTheDocument();
});
