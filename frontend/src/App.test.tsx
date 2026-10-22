import { render, screen } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import App from "./App";

afterEach(() => vi.unstubAllGlobals());

function reponseApi(corps: object) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ json: () => Promise.resolve(corps) }));
}

test("affiche l'état de la base quand l'API répond", async () => {
  reponseApi({ status: "ok", version: "0.1.0", database: "ok", migration: "0001" });
  render(<App />);
  expect(await screen.findByText("Base de données : ok")).toBeInTheDocument();
  expect(screen.getByText("Version : 0.1.0")).toBeInTheDocument();
});

test("signale une base indisponible", async () => {
  reponseApi({ status: "degrade", version: "0.1.0", database: "indisponible", migration: null });
  render(<App />);
  expect(await screen.findByText("Base de données : indisponible")).toHaveClass("alerte");
});

test("signale une application injoignable", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("réseau")));
  render(<App />);
  expect(await screen.findByText("Application injoignable.")).toBeInTheDocument();
});
