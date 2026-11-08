import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";

import App from "./App";

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

type Reponse = { status: number; corps?: unknown };

function simulerApi(routes: Record<string, Reponse | ((init?: RequestInit) => Reponse)>) {
  const appels: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    appels.push({ url, init });
    const cle = `${init?.method ?? "GET"} ${url.split("?")[0]}`;
    const route = routes[cle];
    const r = typeof route === "function" ? route(init) : route ?? { status: 404, corps: { detail: "inconnu" } };
    return Promise.resolve({ ok: r.status < 400, status: r.status, json: () => Promise.resolve(r.corps) });
  }));
  return appels;
}

const LECTEUR = {
  username: "cabinet", csrf_token: "jeton", role: "lecteur", organisation: "Cabinet X",
  expire_le: "2027-01-31T23:00:00+00:00",
};
const SOLDE = {
  parts_declarees: "3563381.00", parts_recalculees: "3563381.00", versements_recus: "0", solde_du_declare: "3563381.00",
  solde_du_recalcule: "3563381.00", nombre_comptes_rendus: 11, dernier_compte_rendu_fin: "2026-10-05",
  plus_ancienne_part_non_versee: "2025-11-05",
};

test("connexion d'un cabinet : identifiant et mot de passe suffisent, bandeau de lecture seule", async () => {
  const corps: unknown[] = [];
  simulerApi({
    "GET /api/auth/session": { status: 401 },
    "POST /api/auth/login": (init) => {
      corps.push(JSON.parse(String(init?.body)));
      return { status: 200, corps: LECTEUR };
    },
    "GET /api/conciergerie/solde": { status: 200, corps: SOLDE },
    "GET /api/comptes-rendus": { status: 200, corps: [] },
    "GET /api/depenses": { status: 200, corps: { depenses: [], total_par_devise: {}, nombre: 0 } },
    "GET /api/anomalies": { status: 200, corps: [] },
  });
  render(<App />);
  await userEvent.type(await screen.findByLabelText("Identifiant"), "cabinet");
  await userEvent.type(screen.getByLabelText("Mot de passe"), "Mot-de-passe-cabinet-2026");
  await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
  expect(await screen.findByText(/Accès en lecture seule/)).toHaveTextContent("Accès en lecture seule — Cabinet X, jusqu'au 31/01/2027");
  expect(corps).toEqual([{ username: "cabinet", password: "Mot-de-passe-cabinet-2026" }]);
});

test("en lecture seule, les actions de saisie et les pages privées sont masquées", async () => {
  simulerApi({
    "GET /api/auth/session": { status: 200, corps: LECTEUR },
    "GET /api/conciergerie/solde": { status: 200, corps: SOLDE },
    "GET /api/comptes-rendus": { status: 200, corps: [] },
    "GET /api/depenses": { status: 200, corps: { depenses: [], total_par_devise: {}, nombre: 0 } },
    "GET /api/anomalies": { status: 200, corps: [] },
  });
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Aujourd'hui" })).toBeInTheDocument();
  expect(await screen.findByText("Rien à traiter : tous les contrôles sont à jour.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Ajouter" })).toBeNull(); // pas de bouton « + »

  const navigation = screen.getByRole("navigation", { name: "Navigation principale" });
  await userEvent.click(within(navigation).getByRole("link", { name: "Argent" }));
  await userEvent.click(await screen.findByRole("link", { name: /Comptes rendus/ }));
  expect(await screen.findByRole("heading", { name: "Comptes rendus" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "+ Saisir" })).toBeNull();
  // L'onglet reste allumé sur les écrans qu'il regroupe
  expect(within(navigation).getByRole("link", { name: "Argent" })).toHaveClass("active");

  await userEvent.click(within(navigation).getByRole("link", { name: "Argent" }));
  await userEvent.click(await screen.findByRole("link", { name: /^Dépenses/ }));
  expect(await screen.findByRole("heading", { name: "Dépenses" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "+ Nouvelle" })).toBeNull();

  await userEvent.click(within(navigation).getByRole("link", { name: "Contrôle" }));
  expect(await screen.findByRole("link", { name: /Points à vérifier/ })).toBeInTheDocument();
  for (const prive of [/Présence/, /Internet/, /Importer un export Airbnb/]) {
    expect(screen.queryByRole("link", { name: prive })).toBeNull();
  }

  await userEvent.click(within(navigation).getByRole("link", { name: "Réglages" }));
  expect(await screen.findByRole("heading", { name: "Mot de passe" })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Catégories de dépenses" })).toBeNull();
  for (const prive of [/Accès du cabinet/, /Santé de l'application/]) {
    expect(screen.queryByRole("link", { name: prive })).toBeNull();
  }
});

test("une page privée ouverte par son adresse renvoie à l'accueil", async () => {
  window.history.pushState({}, "", "/presence");
  const appels = simulerApi({
    "GET /api/auth/session": { status: 200, corps: LECTEUR },
    "GET /api/conciergerie/solde": { status: 200, corps: SOLDE },
    "GET /api/comptes-rendus": { status: 200, corps: [] },
    "GET /api/depenses": { status: 200, corps: { depenses: [], total_par_devise: {}, nombre: 0 } },
    "GET /api/anomalies": { status: 200, corps: [] },
  });
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Aujourd'hui" })).toBeInTheDocument();
  expect(window.location.pathname).toBe("/");
  expect(appels.some((a) => a.url.startsWith("/api/presence"))).toBe(false);
});
