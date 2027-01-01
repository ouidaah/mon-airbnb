import { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import ErreurEcran from "./components/ErreurEcran";
import { BoutonAjout, NavigationPrincipale } from "./components/Navigation";
import { Notifications } from "./components/Notifications";
import { Squelette } from "./components/ui";
import { api, definirJetonCsrf } from "./lib/api";
import { LectureSeule, PAGES_PROPRIETAIRE, type Session } from "./lib/session";

// Chaque écran est chargé à sa première visite : l'ouverture de l'application télécharge moins de code
const Acces = lazy(() => import("./pages/Acces"));
const Accueil = lazy(() => import("./pages/Accueil"));
const Argent = lazy(() => import("./pages/Argent"));
const Controle = lazy(() => import("./pages/Controle"));
const CompteRendu = lazy(() => import("./pages/CompteRendu"));
const ComptesRendus = lazy(() => import("./pages/ComptesRendus"));
const Connexion = lazy(() => import("./pages/Connexion"));
const Depense = lazy(() => import("./pages/Depense"));
const Depenses = lazy(() => import("./pages/Depenses"));
const NouveauCompteRendu = lazy(() => import("./pages/NouveauCompteRendu"));
const Parametres = lazy(() => import("./pages/Parametres"));
const Anomalies = lazy(() => import("./pages/Anomalies"));
const Contrat = lazy(() => import("./pages/Contrat"));
const Exports = lazy(() => import("./pages/Exports"));
const Imports = lazy(() => import("./pages/Imports"));
const Internet = lazy(() => import("./pages/Internet"));
const RapportMensuel = lazy(() => import("./pages/RapportMensuel"));
const Regularisation = lazy(() => import("./pages/Regularisation"));
const Rapprochement = lazy(() => import("./pages/Rapprochement"));
const Presence = lazy(() => import("./pages/Presence"));
const Reservations = lazy(() => import("./pages/Reservations"));
const PageSante = lazy(() => import("./pages/Sante"));
const TableauDeBord = lazy(() => import("./pages/TableauDeBord"));
const Versements = lazy(() => import("./pages/Versements"));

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

  if (session === undefined) return <main className="contenu"><Squelette lignes={4} /></main>;
  if (session === null) return <Connexion onConnecte={ouvrir} />;

  const deconnecter = async () => {
    await api("/api/auth/logout", { methode: "POST" }).catch(() => undefined);
    ouvrir(null);
  };

  const lecteur = session.role === "lecteur";
  const reserve = (chemin: string, page: JSX.Element) =>
    lecteur && PAGES_PROPRIETAIRE.includes(chemin) ? <Navigate to="/" /> : page;
  // expire_le : début du jour qui suit le dernier jour d'accès
  const dernierJour = session.expire_le ? new Date(Date.parse(session.expire_le) - 1000).toLocaleDateString("fr-FR") : null;

  return (
    <LectureSeule.Provider value={lecteur}>
    <Notifications>
    <BrowserRouter>
      <a className="lien-evitement" href="#contenu">Aller au contenu</a>
      <header className="entete">
        <strong>Mon Airbnb</strong>
        <span className="discret">Zogbo</span>
      </header>
      {lecteur && (
        <p className="bandeau-lecture" role="status">
          Accès en lecture seule{session.organisation ? ` — ${session.organisation}` : ""}
          {dernierJour ? `, jusqu'au ${dernierJour}` : ""}
        </p>
      )}
      <main className="contenu" id="contenu" tabIndex={-1}>
        <ErreurEcran>
        <Suspense fallback={<Squelette lignes={4} />}>
        <Routes>
          <Route path="/" element={<Accueil />} />
          <Route path="/argent" element={<Argent />} />
          <Route path="/controle" element={<Controle />} />
          <Route path="/tableau" element={<TableauDeBord />} />
          <Route path="/comptes-rendus" element={<ComptesRendus />} />
          <Route path="/comptes-rendus/nouveau" element={reserve("/comptes-rendus/nouveau", <NouveauCompteRendu />)} />
          <Route path="/comptes-rendus/:id" element={<CompteRendu />} />
          <Route path="/depenses" element={<Depenses />} />
          <Route path="/depenses/:id" element={<Depense />} />
          <Route path="/reservations" element={<Reservations />} />
          <Route path="/versements" element={<Versements />} />
          <Route path="/imports" element={reserve("/imports", <Imports />)} />
          <Route path="/rapprochement" element={<Rapprochement />} />
          <Route path="/anomalies" element={<Anomalies />} />
          <Route path="/contrat" element={<Contrat />} />
          <Route path="/rapport" element={<RapportMensuel />} />
          <Route path="/regularisation" element={<Regularisation />} />
          <Route path="/internet" element={reserve("/internet", <Internet />)} />
          <Route path="/exports" element={<Exports />} />
          <Route path="/sante" element={reserve("/sante", <PageSante />)} />
          <Route path="/presence" element={reserve("/presence", <Presence />)} />
          <Route path="/acces" element={reserve("/acces", <Acces />)} />
          <Route path="/parametres" element={<Parametres utilisateur={session.username} onDeconnexion={deconnecter} />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
        </Suspense>
        </ErreurEcran>
      </main>
      {!lecteur && <BoutonAjout />}
      <NavigationPrincipale />
    </BrowserRouter>
    </Notifications>
    </LectureSeule.Provider>
  );
}
