// Accès à l'API : cookie de session (same-origin) + jeton CSRF sur toute requête modifiante.

let jetonCsrf: string | null = null;

export function definirJetonCsrf(jeton: string | null) {
  jetonCsrf = jeton;
}

export class ErreurApi extends Error {
  constructor(
    public statut: number,
    message: string,
  ) {
    super(message);
  }
}

type Options = {
  methode?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  corps?: unknown;
  formulaire?: FormData;
  signal?: AbortSignal; // annulation par l'appelant (ex. l'écran change avant la réponse)
};

const DELAI_MAXIMAL_MS = 60_000;

function messageErreur(detail: unknown, statut: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((e: { loc?: (string | number)[]; msg?: string }) => {
        const champ = e.loc?.filter((x) => x !== "body").join(" › ");
        return `${champ ? champ + " : " : ""}${(e.msg ?? "").replace(/^Value error, /, "")}`;
      })
      .join(" ; ");
  }
  return `Erreur ${statut}`;
}

export async function api<T>(chemin: string, { methode = "GET", corps, formulaire, signal }: Options = {}): Promise<T> {
  const entetes: Record<string, string> = {};
  if (corps !== undefined) entetes["Content-Type"] = "application/json";
  if (methode !== "GET" && jetonCsrf) entetes["X-CSRF-Token"] = jetonCsrf;
  // Un seul contrôle d'annulation pour « l'appelant annule » et « délai dépassé » (sans AbortSignal.any/timeout,
  // absents des iPhone un peu anciens)
  const controle = new AbortController();
  let delaiDepasse = false;
  const minuteur = setTimeout(() => { delaiDepasse = true; controle.abort(); }, DELAI_MAXIMAL_MS);
  const annuler = () => controle.abort();
  signal?.addEventListener("abort", annuler);
  let reponse: Response;
  try {
    reponse = await fetch(chemin, {
      method: methode,
      headers: entetes,
      credentials: "same-origin",
      body: formulaire ?? (corps !== undefined ? JSON.stringify(corps) : undefined),
      signal: controle.signal,
    });
  } catch (e) {
    if (signal?.aborted) throw e; // annulation voulue : l'appelant l'ignore
    throw new ErreurApi(0, delaiDepasse
      ? "Le serveur met trop de temps à répondre. Réessayez dans un instant."
      : "Impossible de joindre le serveur. Vérifiez votre connexion, puis réessayez.");
  } finally {
    clearTimeout(minuteur);
    signal?.removeEventListener("abort", annuler);
  }
  if (reponse.status === 401 && !chemin.endsWith("/auth/login")) {
    window.dispatchEvent(new Event("session-expiree"));
  }
  if (!reponse.ok) {
    let detail: unknown = null;
    try {
      detail = (await reponse.json()).detail;
    } catch {
      /* réponse sans JSON */
    }
    throw new ErreurApi(reponse.status, messageErreur(detail, reponse.status));
  }
  if (reponse.status === 204) return undefined as T;
  return (await reponse.json()) as T;
}
