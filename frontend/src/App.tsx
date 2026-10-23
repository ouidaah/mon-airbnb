import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, NavLink, Navigate, Route, Routes } from "react-router-dom";

import { api, definirJetonCsrf } from "./lib/api";
import Accueil from "./pages/Accueil";
import CompteRendu from "./pages/CompteRendu";
import ComptesRendus from "./pages/ComptesRendus";
import Connexion from "./pages/Connexion";
import Depense from "./pages/Depense";
import Depenses from "./pages/Depenses";
import NouveauCompteRendu from "./pages/NouveauCompteRendu";
import Parametres from "./pages/Parametres";
import Anomalies from "./pages/Anomalies";
import Contrat from "./pages/Contrat";
import Exports from "./pages/Exports";
import Imports from "./pages/Imports";
import Internet from "./pages/Internet";
import RapportMensuel from "./pages/RapportMensuel";
import Regularisation from "./pages/Regularisation";
import Rapprochement from "./pages/Rapprochement";
import Presence from "./pages/Presence";
import Reservations from "./pages/Reservations";
import PageSante from "./pages/Sante";
import TableauDeBord from "./pages/TableauDeBord";
import Versements from "./pages/Versements";

type Session = { username: string; csrf_token: string };

const NAVIGATION = [
  { vers: "/", libelle: "Accueil", icone: "⌂" },
  { vers: "/tableau", libelle: "Tableau", icone: "▥" },
  { vers: "/comptes-rendus", libelle: "Comptes", icone: "▤" },
  { vers: "/depenses", libelle: "Dépenses", icone: "₣" },
  { vers: "/reservations", libelle: "Séjours", icone: "▦" },
  { vers: "/parametres", libelle: "Plus", icone: "⋯" },
];

export default function App() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);

  const ouvrir = useCallback((s: Session | null) => {
    definirJetonCsrf(s?.csrf_token ?? null);
    setSession(s);
  }, []);

  useEffect(() => {
    api<Session>("/api/auth/session").then(ouvrir).catch(() => ouvrir(null));
    const expiree = () => ouvrir(null);
    window.addEventListener("session-expiree", expiree);
    return () => window.removeEventListener("session-expiree", expiree);
  }, [ouvrir]);

  if (session === undefined) return <p className="discret centre">Chargement…</p>;
  if (session === null) return <Connexion onConnecte={ouvrir} />;

  const deconnecter = async () => {
    await api("/api/auth/logout", { methode: "POST" }).catch(() => undefined);
    ouvrir(null);
  };

  return (
    <BrowserRouter>
      <header className="entete">
        <strong>Mon Airbnb</strong>
        <span className="discret">Zogbo</span>
      </header>
      <main className="contenu">
        <Routes>
          <Route path="/" element={<Accueil />} />
          <Route path="/tableau" element={<TableauDeBord />} />
          <Route path="/comptes-rendus" element={<ComptesRendus />} />
          <Route path="/comptes-rendus/nouveau" element={<NouveauCompteRendu />} />
          <Route path="/comptes-rendus/:id" element={<CompteRendu />} />
          <Route path="/depenses" element={<Depenses />} />
          <Route path="/depenses/:id" element={<Depense />} />
          <Route path="/reservations" element={<Reservations />} />
          <Route path="/versements" element={<Versements />} />
          <Route path="/imports" element={<Imports />} />
          <Route path="/rapprochement" element={<Rapprochement />} />
          <Route path="/anomalies" element={<Anomalies />} />
          <Route path="/contrat" element={<Contrat />} />
          <Route path="/rapport" element={<RapportMensuel />} />
          <Route path="/regularisation" element={<Regularisation />} />
          <Route path="/internet" element={<Internet />} />
          <Route path="/exports" element={<Exports />} />
          <Route path="/sante" element={<PageSante />} />
          <Route path="/presence" element={<Presence />} />
          <Route path="/parametres" element={<Parametres utilisateur={session.username} onDeconnexion={deconnecter} />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
      <nav className="navigation" aria-label="Navigation principale">
        {NAVIGATION.map((n) => (
          <NavLink key={n.vers} to={n.vers} end={n.vers === "/"}>
            <span aria-hidden="true">{n.icone}</span>
            {n.libelle}
          </NavLink>
        ))}
      </nav>
    </BrowserRouter>
  );
}
