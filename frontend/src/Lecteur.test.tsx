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

test("le code à 6 chiffres est demandé seulement quand l'API l'exige, sans effacer le mot de passe", async () => {
  const corps: unknown[] = [];
  simulerApi({
    "GET /api/auth/session": { status: 401 },
    "POST /api/auth/login": (init) => {
      const envoye = JSON.parse(String(init?.body));
      corps.push(envoye);
      if (!envoye.code) return { status: 401, corps: { detail: { code_requis: true, message: "Saisissez le code à 6 chiffres de votre application d'authentification." } } };
      return { status: 200, corps: LECTEUR };
    },
    "GET /api/conciergerie/solde": { status: 200, corps: SOLDE },
    "GET /api/comptes-rendus": { status: 200, corps: [] },
    "GET /api/depenses": { status: 200, corps: { depenses: [], total_par_devise: {}, nombre: 0 } },
  });
  render(<App />);
  expect(screen.queryByLabelText("Code à 6 chiffres")).toBeNull();
  await userEvent.type(await screen.findByLabelText("Identifiant"), "cabinet");
  await userEvent.type(screen.getByLabelText("Mot de passe"), "Mot-de-passe-cabinet-2026");
  await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Saisissez le code à 6 chiffres");
  expect(screen.getByLabelText("Mot de passe")).toHaveValue("Mot-de-passe-cabinet-2026");
  await userEvent.type(screen.getByLabelText(/Code à 6 chiffres/), "123456");
  await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Accès en lecture seule — Cabinet X, jusqu'au 31/01/2027");
  expect(corps[1]).toEqual({ username: "cabinet", password: "Mot-de-passe-cabinet-2026", code: "123456" });
});

test("en lecture seule, les actions de saisie et les pages privées sont masquées", async () => {
  simulerApi({
    "GET /api/auth/session": { status: 200, corps: LECTEUR },
    "GET /api/conciergerie/solde": { status: 200, corps: SOLDE },
    "GET /api/comptes-rendus": { status: 200, corps: [] },
    "GET /api/depenses": { status: 200, corps: { depenses: [], total_par_devise: {}, nombre: 0 } },
  });
  render(<App />);
  expect(await screen.findByRole("link", { name: "Versements reçus" })).toBeInTheDocument();

  const navigation = screen.getByRole("navigation", { name: "Navigation principale" });
  await userEvent.click(within(navigation).getByRole("link", { name: /Comptes/ }));
  expect(await screen.findByRole("heading", { name: "Comptes rendus" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "+ Saisir" })).toBeNull();

  await userEvent.click(within(navigation).getByRole("link", { name: /Dépenses/ }));
  expect(await screen.findByRole("heading", { name: "Dépenses" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "+ Nouvelle" })).toBeNull();

  await userEvent.click(within(navigation).getByRole("link", { name: /Plus/ }));
  expect(await screen.findByRole("link", { name: "Exports (Excel, CSV)" })).toBeInTheDocument();
  for (const prive of ["Présence (caméra)", "Internet (rechargements Isocel)", "Santé de l'application", "Importer un export Airbnb (CSV)"]) {
    expect(screen.queryByRole("link", { name: prive })).toBeNull();
  }
  expect(screen.queryByRole("heading", { name: "Catégories de dépenses" })).toBeNull();
  expect(screen.getByRole("heading", { name: "Mot de passe" })).toBeInTheDocument();
});

test("une page privée ouverte par son adresse renvoie à l'accueil", async () => {
  window.history.pushState({}, "", "/presence");
  const appels = simulerApi({
    "GET /api/auth/session": { status: 200, corps: LECTEUR },
    "GET /api/conciergerie/solde": { status: 200, corps: SOLDE },
    "GET /api/comptes-rendus": { status: 200, corps: [] },
    "GET /api/depenses": { status: 200, corps: { depenses: [], total_par_devise: {}, nombre: 0 } },
  });
  render(<App />);
  expect(await screen.findByRole("link", { name: "Versements reçus" })).toBeInTheDocument();
  expect(window.location.pathname).toBe("/");
  expect(appels.some((a) => a.url.startsWith("/api/presence"))).toBe(false);
});
