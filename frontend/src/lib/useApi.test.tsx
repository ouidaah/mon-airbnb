import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "./api";
import { useApi } from "./useApi";

afterEach(() => vi.unstubAllGlobals());

/** fetch contrôlé : chaque appel reste en attente jusqu'à ce que le test le résolve ; respecte l'annulation. */
function fetchControle() {
  const appels: { chemin: string; repondre: (corps: unknown) => void }[] = [];
  vi.stubGlobal("fetch", (chemin: string, options: { signal: AbortSignal }) =>
    new Promise((resolve, reject) => {
      options.signal.addEventListener("abort", () => reject(new DOMException("annulé", "AbortError")));
      appels.push({ chemin, repondre: (corps) => resolve(new Response(JSON.stringify(corps), { status: 200 })) });
    }));
  return appels;
}

describe("useApi", () => {
  it("une réponse tardive de l'ancien chemin n'écrase pas celle du nouveau", async () => {
    const appels = fetchControle();
    const { result, rerender } = renderHook(({ chemin }) => useApi<string>(chemin), { initialProps: { chemin: "/api/a" } });
    rerender({ chemin: "/api/b" });
    await waitFor(() => expect(appels).toHaveLength(2));
    await act(async () => appels[1].repondre("B"));
    await act(async () => appels[0].repondre("A")); // arrive après : doit être ignorée
    await waitFor(() => expect(result.current.donnees).toBe("B"));
    expect(result.current.chargement).toBe(false);
  });

  it("serveur injoignable : message clair en français, pas « Failed to fetch »", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
    await expect(api("/api/x")).rejects.toThrow("Impossible de joindre le serveur");
  });
});
