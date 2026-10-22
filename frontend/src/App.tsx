import { useEffect, useState } from "react";

type Sante = { status: string; version: string; database: string; migration: string | null };
type Etat = { chargement: true } | { chargement: false; sante: Sante | null };

export default function App() {
  const [etat, setEtat] = useState<Etat>({ chargement: true });

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json() as Promise<Sante>)
      .then((sante) => setEtat({ chargement: false, sante }))
      .catch(() => setEtat({ chargement: false, sante: null }));
  }, []);

  return (
    <main>
      <h1>Mon Airbnb</h1>
      <p className="sous-titre">Pilotage locatif — appartement de Zogbo</p>
      <section aria-label="État de l'application">
        {etat.chargement ? (
          <p>Vérification en cours…</p>
        ) : etat.sante === null ? (
          <p className="alerte">Application injoignable.</p>
        ) : (
          <ul>
            <li>Version : {etat.sante.version}</li>
            <li className={etat.sante.database === "ok" ? "" : "alerte"}>
              Base de données : {etat.sante.database}
            </li>
          </ul>
        )}
      </section>
    </main>
  );
}
