import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";

import { Notifications, useNotifier } from "./Notifications";
import { Etat } from "./ui";

afterEach(() => vi.useRealTimers());

test("chargement : une silhouette annoncée aux lecteurs d'écran, pas de texte « Chargement… »", () => {
  render(<Etat chargement erreur={null}>contenu</Etat>);
  expect(screen.getByRole("status", { name: "Chargement" })).toHaveAttribute("aria-busy", "true");
  expect(screen.queryByText("contenu")).toBeNull();
});

test("erreur : le message et un bouton « Réessayer » qui relance le chargement", async () => {
  const relancer = vi.fn();
  render(<Etat chargement={false} erreur="Erreur 502" onReessayer={relancer}>contenu</Etat>);
  expect(screen.getByRole("alert")).toHaveTextContent("Erreur 502");
  await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
  expect(relancer).toHaveBeenCalledOnce();
});

function Bouton() {
  const notifier = useNotifier();
  return <button onClick={() => notifier("Dépense enregistrée")}>Enregistrer</button>;
}

test("confirmation après une action, puis disparition", () => {
  vi.useFakeTimers();
  render(<Notifications><Bouton /></Notifications>);
  act(() => screen.getByRole("button", { name: "Enregistrer" }).click());
  expect(screen.getByRole("status")).toHaveTextContent("Dépense enregistrée");
  act(() => { vi.advanceTimersByTime(4100); });
  expect(screen.getByRole("status")).not.toHaveTextContent("Dépense enregistrée");
});
