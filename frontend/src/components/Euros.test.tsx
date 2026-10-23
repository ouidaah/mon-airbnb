import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import Parametres from "../pages/Parametres";
import { Montant } from "./ui";

afterEach(() => vi.unstubAllGlobals());

test("équivalent en euros affiché à côté des montants en FCFA, jamais pour un montant déjà en euros", () => {
  window.localStorage.setItem("monairbnb.euros", "oui");
  render(<p data-testid="xof"><Montant valeur="3221158.00" /></p>);
  expect(screen.getByTestId("xof")).toHaveTextContent(/^3\s221\s158 FCFA\s≈ 4\s911 €$/);
  render(<p data-testid="eur"><Montant valeur="236.60" devise="EUR" /></p>);
  expect(screen.getByTestId("eur")).toHaveTextContent(/^236,60 €$/);
});

test("l'option de Plus masque et réaffiche les euros", async () => {
  window.localStorage.setItem("monairbnb.euros", "oui");
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([]) })));
  render(
    <MemoryRouter>
      <p data-testid="montant"><Montant valeur="655957" /></p>
      <Parametres utilisateur="proprietaire" onDeconnexion={() => undefined} />
    </MemoryRouter>,
  );
  const option = screen.getByLabelText(/Afficher l'équivalent en euros/);
  expect(screen.getByTestId("montant")).toHaveTextContent(/≈ 1\s000 €/);
  await act(() => userEvent.click(option));
  expect(screen.getByTestId("montant")).not.toHaveTextContent("€");
  expect(window.localStorage.getItem("monairbnb.euros")).toBe("non");
  await act(() => userEvent.click(option));
  expect(screen.getByTestId("montant")).toHaveTextContent(/≈ 1\s000 €/);
});
