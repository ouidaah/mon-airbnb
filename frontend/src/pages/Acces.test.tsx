import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import Acces from "./Acces";

afterEach(() => vi.unstubAllGlobals());

const COMPTE = {
  id: 7, username: "cabinet-y", organisation: "Cabinet Y", actif: true, revoque: false, dernier_jour: "2027-01-31",
  derniere_connexion: null, cree_le: "2026-10-27T10:00:00+00:00",
};

test("création d'un accès : mot de passe redemandé, identifiants affichés une fois, puis révocation", async () => {
  let comptes: unknown[] = [];
  const appels: { url: string; corps?: unknown }[] = [];
  vi.stubGlobal("confirm", () => true);
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const corps = init?.body ? JSON.parse(String(init.body)) : undefined;
    appels.push({ url, corps });
    const repondre = (status: number, r: unknown) =>
      Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(r) });
    if (init?.method === "POST" && url === "/api/comptes/lecteurs") {
      if (corps.mot_de_passe !== "Mon-mot-de-passe-2026") return repondre(400, { detail: "Votre mot de passe est incorrect." });
      comptes = [COMPTE];
      return repondre(201, { compte: COMPTE, mot_de_passe: "Kp7mq-xR4tz-9wQcE-hn3Ub" });
    }
    if (init?.method === "POST" && url.endsWith("/revoquer")) {
      comptes = [{ ...COMPTE, actif: false, revoque: true }];
      return repondre(200, comptes[0]);
    }
    if (init?.method === "POST" && url.endsWith("/reactiver")) {
      comptes = [COMPTE];
      return repondre(200, { compte: COMPTE, mot_de_passe: "Nouv1-Mot2d-Passe-Abc34" });
    }
    return repondre(200, comptes);
  }));

  render(<MemoryRouter><Acces /></MemoryRouter>);
  expect(await screen.findByText("Aucun accès pour l'instant.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "+ Nouvel accès" }));
  await userEvent.type(screen.getByLabelText(/^Identifiant/), "cabinet-y");
  await userEvent.type(screen.getByLabelText(/^Cabinet/), "Cabinet Y");
  await userEvent.type(screen.getByLabelText(/^Votre mot de passe/), "faux");
  await userEvent.click(screen.getByRole("button", { name: "Créer l'accès" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Votre mot de passe est incorrect.");
  expect(screen.getByLabelText(/^Votre mot de passe/)).toHaveValue("");

  await userEvent.type(screen.getByLabelText(/^Votre mot de passe/), "Mon-mot-de-passe-2026");
  await userEvent.click(screen.getByRole("button", { name: "Créer l'accès" }));
  const encadre = await screen.findByRole("region", { name: "Identifiants du cabinet" });
  expect(encadre).toHaveTextContent("Kp7mq-xR4tz-9wQcE-hn3Ub");
  expect(encadre).toHaveTextContent("ne sera plus jamais affiché");
  expect(encadre).not.toHaveTextContent("double authentification");
  await userEvent.click(screen.getByRole("button", { name: "J'ai noté ces informations" }));
  expect(screen.queryByText("Kp7mq-xR4tz-9wQcE-hn3Ub")).toBeNull();

  expect(await screen.findByText("Jusqu'au 31/01/2027 inclus", { exact: false })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Révoquer" }));
  expect(await screen.findByText("Révoqué")).toBeInTheDocument();
  expect(appels.some((a) => a.url === "/api/comptes/lecteurs/7/revoquer")).toBe(true);

  // Compte révoqué : réactivation avec un nouveau mot de passe, affiché une seule fois
  await userEvent.click(screen.getByRole("button", { name: "Réactiver" }));
  await userEvent.type(screen.getByLabelText("Votre mot de passe"), "Mon-mot-de-passe-2026");
  await userEvent.click(within(screen.getByRole("form", { name: "Réactiver cabinet-y" })).getByRole("button", { name: "Réactiver" }));
  expect(await screen.findByRole("region", { name: "Identifiants du cabinet" })).toHaveTextContent("Nouv1-Mot2d-Passe-Abc34");
  expect(appels.at(-2)?.corps).toMatchObject({ mot_de_passe: "Mon-mot-de-passe-2026" });
});
