import { type FormEvent, useState } from "react";

import { Champ, Erreur } from "../components/ui";
import { api, ErreurApi } from "../lib/api";
import type { Session } from "../lib/session";

function codeRequis(err: unknown): boolean {
  const detail = err instanceof ErreurApi ? err.detail : null;
  return Boolean(detail && typeof detail === "object" && "code_requis" in detail);
}

export default function Connexion({ onConnecte }: { onConnecte: (s: Session) => void }) {
  const [identifiant, setIdentifiant] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [code, setCode] = useState("");
  // Double authentification : le champ n'apparaît que si l'API la demande (comptes lecteurs)
  const [avecCode, setAvecCode] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setEnvoi(true);
    setErreur(null);
    try {
      onConnecte(await api<Session>("/api/auth/login", {
        methode: "POST",
        corps: { username: identifiant, password: motDePasse, ...(avecCode ? { code } : {}) },
      }));
    } catch (err) {
      setErreur((err as Error).message);
      setCode("");
      if (codeRequis(err)) {
        setAvecCode(true);
      } else {
        setMotDePasse("");
        setAvecCode(false);
      }
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <main className="connexion">
      <h1>Mon Airbnb</h1>
      <p className="discret">Pilotage locatif — accès privé</p>
      <form onSubmit={soumettre} className="carte">
        <Champ libelle="Identifiant">
          <input value={identifiant} onChange={(e) => setIdentifiant(e.target.value)} autoComplete="username"
            autoCapitalize="none" required readOnly={avecCode} />
        </Champ>
        <Champ libelle="Mot de passe">
          <input type="password" value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)}
            autoComplete="current-password" required readOnly={avecCode} />
        </Champ>
        {avecCode && (
          <Champ libelle="Code à 6 chiffres" aide="Affiché par votre application d'authentification.">
            <input value={code} onChange={(e) => setCode(e.target.value)} inputMode="numeric" pattern="[0-9 ]{6,7}"
              autoComplete="one-time-code" required autoFocus />
          </Champ>
        )}
        <Erreur message={erreur} />
        <button type="submit" disabled={envoi}>{envoi ? "Connexion…" : "Se connecter"}</button>
      </form>
    </main>
  );
}
