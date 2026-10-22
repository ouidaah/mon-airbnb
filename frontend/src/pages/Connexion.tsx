import { type FormEvent, useState } from "react";

import { Champ, Erreur } from "../components/ui";
import { api } from "../lib/api";

type Session = { username: string; csrf_token: string };

export default function Connexion({ onConnecte }: { onConnecte: (s: Session) => void }) {
  const [identifiant, setIdentifiant] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setEnvoi(true);
    setErreur(null);
    try {
      onConnecte(await api<Session>("/api/auth/login", { methode: "POST", corps: { username: identifiant, password: motDePasse } }));
    } catch (err) {
      setErreur((err as Error).message);
      setMotDePasse("");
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
            autoCapitalize="none" required />
        </Champ>
        <Champ libelle="Mot de passe">
          <input type="password" value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)}
            autoComplete="current-password" required />
        </Champ>
        <Erreur message={erreur} />
        <button type="submit" disabled={envoi}>{envoi ? "Connexion…" : "Se connecter"}</button>
      </form>
    </main>
  );
}
