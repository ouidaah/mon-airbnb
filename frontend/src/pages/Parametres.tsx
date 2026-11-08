import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Champ, Erreur } from "../components/ui";
import { api } from "../lib/api";
import { formaterDate, NATURES } from "../lib/format";
import type { Categorie, Fournisseur } from "../lib/types";
import { definirEuros, useEuros } from "../lib/preferences";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";

function Categories() {
  const { donnees, recharger } = useApi<Categorie[]>("/api/categories");
  const [nom, setNom] = useState("");
  const [nature, setNature] = useState("exploitation");
  const [erreur, setErreur] = useState<string | null>(null);

  const enregistrer = async (corps: object, id?: number) => {
    setErreur(null);
    try {
      await api(id ? `/api/categories/${id}` : "/api/categories", { methode: id ? "PATCH" : "POST", corps });
      recharger();
    } catch (err) {
      setErreur((err as Error).message);
    }
  };

  return (
    <section className="carte">
      <h2>Catégories de dépenses</h2>
      <ul className="lignes">
        {donnees?.map((c) => (
          <li key={c.id}>
            <span>{c.name} {!c.is_active && <Badge>désactivée</Badge>}</span>
            <span>
              <select aria-label={`Nature de ${c.name}`} value={c.nature}
                onChange={(e) => enregistrer({ name: c.name, nature: e.target.value, parent_id: c.parent_id, is_active: c.is_active }, c.id)}>
                {Object.entries(NATURES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>{" "}
              <button className="secondaire" onClick={() => enregistrer({ name: c.name, nature: c.nature, parent_id: c.parent_id, is_active: !c.is_active }, c.id)}>
                {c.is_active ? "Désactiver" : "Réactiver"}
              </button>
            </span>
          </li>
        ))}
      </ul>
      <form className="ligne-charge" onSubmit={(e) => { e.preventDefault(); enregistrer({ name: nom, nature }).then(() => setNom("")); }}>
        <input aria-label="Nouvelle catégorie" placeholder="Nouvelle catégorie" value={nom} onChange={(e) => setNom(e.target.value)} required />
        <select aria-label="Nature" value={nature} onChange={(e) => setNature(e.target.value)}>
          {Object.entries(NATURES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <button type="submit">Ajouter</button>
      </form>
      <Erreur message={erreur} />
    </section>
  );
}

function Fournisseurs() {
  const { donnees, recharger } = useApi<Fournisseur[]>("/api/fournisseurs");
  const [nom, setNom] = useState("");
  const [type, setType] = useState("artisan");
  const [erreur, setErreur] = useState<string | null>(null);

  const ajouter = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    try {
      await api("/api/fournisseurs", { methode: "POST", corps: { name: nom, kind: type } });
      setNom("");
      recharger();
    } catch (err) {
      setErreur((err as Error).message);
    }
  };

  return (
    <section className="carte">
      <h2>Fournisseurs et bénéficiaires</h2>
      <ul className="lignes">{donnees?.map((f) => <li key={f.id}><span>{f.name}</span><span className="discret">{f.kind}</span></li>)}</ul>
      <form className="ligne-charge" onSubmit={ajouter}>
        <input aria-label="Nouveau fournisseur" placeholder="Nom" value={nom} onChange={(e) => setNom(e.target.value)} required />
        <select aria-label="Type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="artisan">Artisan</option><option value="fournisseur">Fournisseur</option>
          <option value="administration">Administration</option><option value="conciergerie">Conciergerie</option><option value="autre">Autre</option>
        </select>
        <button type="submit">Ajouter</button>
      </form>
      <Erreur message={erreur} />
    </section>
  );
}

function MotDePasse() {
  const [actuel, setActuel] = useState("");
  const [nouveau, setNouveau] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  const changer = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    setMessage(null);
    if (nouveau !== confirmation) return setErreur("Les deux saisies du nouveau mot de passe diffèrent.");
    try {
      await api("/api/auth/mot-de-passe", { methode: "POST", corps: { actuel, nouveau } });
      setMessage("Mot de passe changé. Vos autres sessions ont été fermées.");
      setActuel(""); setNouveau(""); setConfirmation("");
    } catch (err) {
      setErreur((err as Error).message);
    }
  };

  return (
    <form className="carte grille-champs" onSubmit={changer}>
      <h2 className="pleine-largeur">Mot de passe</h2>
      <Champ libelle="Mot de passe actuel"><input type="password" value={actuel} onChange={(e) => setActuel(e.target.value)} autoComplete="current-password" required /></Champ>
      <Champ libelle="Nouveau (12 caractères minimum)"><input type="password" value={nouveau} onChange={(e) => setNouveau(e.target.value)} autoComplete="new-password" required minLength={12} /></Champ>
      <Champ libelle="Confirmation"><input type="password" value={confirmation} onChange={(e) => setConfirmation(e.target.value)} autoComplete="new-password" required /></Champ>
      {message && <p className="ok">{message}</p>}
      <Erreur message={erreur} />
      <button type="submit">Changer le mot de passe</button>
    </form>
  );
}

type Synchro = { date: string; status: string; message: string | null; origine: string };
type EtatCalendrier = { configure: boolean; lien_masque: string | null; derniere: Synchro | null; historique: Synchro[] };

function CalendrierAirbnb() {
  const { donnees: etat, recharger } = useApi<EtatCalendrier>("/api/calendrier/synchronisation");
  const [lien, setLien] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  // La synchronisation se fait en arrière-plan (jusqu'à 20 s si Airbnb est lent) : le résultat est relu ensuite
  const agir = async (action: () => Promise<unknown>, synchronise = false) => {
    setErreur(null);
    setInfo(null);
    setEnvoi(true);
    try {
      await action();
      setLien("");
      recharger();
      if (synchronise) {
        setInfo("Synchronisation lancée : le résultat s'affiche dans quelques secondes.");
        [3000, 10000, 25000].forEach((delai) => setTimeout(recharger, delai));
      }
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <section className="carte" aria-label="Calendrier Airbnb">
      <h2>Calendrier Airbnb</h2>
      <p className="discret">
        Dans Airbnb : Calendrier → Disponibilités → Synchroniser les calendriers → <strong>Exporter le calendrier</strong>,
        puis collez le lien ici. Il reste confidentiel : il est chiffré et n'est plus jamais affiché en entier.
      </p>
      {etat?.configure && (
        <dl className="details details-empilees">
          <dt>Lien enregistré</dt><dd>{etat.lien_masque}</dd>
          <dt>Dernière synchronisation</dt>
          <dd>
            {etat.derniere ? (
              <>{formaterDate(etat.derniere.date)} <Badge ton={etat.derniere.status === "ok" ? "ok" : "alerte"}>{etat.derniere.status === "ok" ? "Réussie" : "Échec"}</Badge> {etat.derniere.message}</>
            ) : "jamais"}
          </dd>
        </dl>
      )}
      <form className="ligne-charge" onSubmit={(e) => { e.preventDefault(); agir(() => api("/api/calendrier/lien", { methode: "PUT", corps: { url: lien } }), true); }}>
        <input type="url" aria-label="Lien d'export du calendrier Airbnb" placeholder="https://www.airbnb.fr/calendar/ical/…"
          value={lien} onChange={(e) => setLien(e.target.value)} autoComplete="off" spellCheck={false} required />
        <button type="submit" disabled={envoi}>{etat?.configure ? "Remplacer" : "Enregistrer"}</button>
      </form>
      {etat?.configure && (
        <p>
          <button disabled={envoi} onClick={() => agir(() => api("/api/calendrier/synchroniser", { methode: "POST" }), true)}>
            {envoi ? "Envoi…" : "Synchroniser maintenant"}
          </button>{" "}
          <button className="secondaire" disabled={envoi} onClick={() => agir(() => api("/api/calendrier/lien", { methode: "DELETE" }))}>Retirer le lien</button>
        </p>
      )}
      <p className="discret">Synchronisation automatique chaque matin à 6 h.</p>
      {info && <p className="ok" role="status">{info}</p>}
      <Erreur message={erreur} />
    </section>
  );
}

function Affichage() {
  const euros = useEuros();
  return (
    <section className="carte">
      <h2>Affichage</h2>
      <label className="case">
        <input type="checkbox" checked={euros} onChange={(e) => definirEuros(e.target.checked)} />{" "}
        Afficher l'équivalent en euros à côté des montants
      </label>
      <p className="discret">Parité fixe : 1 € = 655,957 FCFA. Les calculs restent faits en FCFA. Réglage propre à cet appareil.</p>
    </section>
  );
}

export default function Parametres({ utilisateur, onDeconnexion }: { utilisateur: string; onDeconnexion: () => void }) {
  const lecteur = useLectureSeule();
  return (
    <>
      <h1>Plus</h1>
      <section className="carte">
        <p>Connecté en tant que <strong>{utilisateur}</strong></p>
        <p><Link to="/anomalies">Points à vérifier</Link></p>
        <p><Link to="/rapport">Rapport mensuel (PDF)</Link></p>
        <p><Link to="/contrat">Contrat de conciergerie</Link></p>
        <p><Link to="/versements">Versements reçus de la conciergerie</Link></p>
        {!lecteur && <p><Link to="/imports">Importer un export Airbnb (CSV)</Link></p>}
        <p><Link to="/rapprochement">Contrôle Airbnb ↔ comptes rendus</Link></p>
        {!lecteur && <p><Link to="/presence">Présence (caméra)</Link></p>}
        {!lecteur && <p><Link to="/internet">Internet (rechargements Isocel)</Link></p>}
        <p><Link to="/exports">Exports (Excel, CSV)</Link></p>
        {!lecteur && <p><Link to="/acces">Accès du cabinet (lecture seule)</Link></p>}
        {!lecteur && <p><Link to="/sante">Santé de l'application</Link></p>}
        <button className="secondaire" onClick={onDeconnexion}>Se déconnecter</button>
      </section>
      <Affichage />
      {!lecteur && (
        <>
          <CalendrierAirbnb />
          <Categories />
          <Fournisseurs />
        </>
      )}
      <MotDePasse />
    </>
  );
}
