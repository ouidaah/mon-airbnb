// Accès à l'API : cookie de session (same-origin) + jeton CSRF sur toute requête modifiante.

let jetonCsrf: string | null = null;

export function definirJetonCsrf(jeton: string | null) {
  jetonCsrf = jeton;
}

export class ErreurApi extends Error {
  constructor(
    public statut: number,
    message: string,
    public detail: unknown = null,
  ) {
    super(message);
  }
}

type Options = { methode?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"; corps?: unknown; formulaire?: FormData };

function messageErreur(detail: unknown, statut: number): string {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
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

export async function api<T>(chemin: string, { methode = "GET", corps, formulaire }: Options = {}): Promise<T> {
  const entetes: Record<string, string> = {};
  if (corps !== undefined) entetes["Content-Type"] = "application/json";
  if (methode !== "GET" && jetonCsrf) entetes["X-CSRF-Token"] = jetonCsrf;
  const reponse = await fetch(chemin, {
    method: methode,
    headers: entetes,
    credentials: "same-origin",
    body: formulaire ?? (corps !== undefined ? JSON.stringify(corps) : undefined),
  });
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
    throw new ErreurApi(reponse.status, messageErreur(detail, reponse.status), detail);
  }
  if (reponse.status === 204) return undefined as T;
  return (await reponse.json()) as T;
}
