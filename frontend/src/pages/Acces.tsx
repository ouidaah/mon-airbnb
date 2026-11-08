import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Champ, Erreur, Etat } from "../components/ui";
import { api } from "../lib/api";
import { formaterDate } from "../lib/format";
import { useApi } from "../lib/useApi";
import { useNotifier } from "../components/Notifications";

type Compte = {
  id: number;
  username: string;
  organisation: string | null;
  actif: boolean;
  revoque: boolean;
  dernier_jour: string | null;
  derniere_connexion: string | null;
  cree_le: string;
};
type Identifiants = { compte: Compte; mot_de_passe: string };

function dansJours(jours: number): string {
  const d = new Date();
  d.setDate(d.getDate() + jours);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Identifiants affichés une seule fois, juste après la création. */
function AfficheUneFois({ id, onFerme }: { id: Identifiants; onFerme: () => void }) {
  const copier = (texte: string) => navigator.clipboard?.writeText(texte);
  return (
    <section className="carte carte-alerte" aria-label="Identifiants du cabinet">
      <h2>Identifiants de {id.compte.username}</h2>
      <p className="alerte">
        Notez ce mot de passe maintenant : il ne sera plus jamais affiché. Transmettez-le au cabinet séparément de
        l'identifiant (par exemple l'un par e-mail, l'autre par téléphone).
      </p>
      <dl className="details details-empilees">
        <dt>Adresse</dt><dd>{window.location.origin}</dd>
        <dt>Identifiant</dt><dd><code>{id.compte.username}</code></dd>
        <dt>Mot de passe</dt>
        <dd><code>{id.mot_de_passe}</code> <button className="secondaire" onClick={() => copier(id.mot_de_passe)}>Copier</button></dd>
        <dt>Valable jusqu'au</dt><dd>{formaterDate(id.compte.dernier_jour)} inclus</dd>
      </dl>
      <p className="discret">Le cabinet pourra ensuite changer son mot de passe dans « Plus ».</p>
      <button onClick={onFerme}>J'ai noté ces informations</button>
    </section>
  );
}

function Creation({ onCree }: { onCree: (id: Identifiants) => void }) {
  const [username, setUsername] = useState("");
  const [organisation, setOrganisation] = useState("");
  const [dernierJour, setDernierJour] = useState(dansJours(90));
  const [motDePasse, setMotDePasse] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    setEnvoi(true);
    try {
      onCree(await api<Identifiants>("/api/comptes/lecteurs", {
        methode: "POST",
        corps: { username, organisation: organisation || null, dernier_jour: dernierJour, mot_de_passe: motDePasse },
      }));
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      setMotDePasse("");
      setEnvoi(false);
    }
  };

  return (
    <form className="carte grille-champs" onSubmit={soumettre} aria-label="Nouvel accès">
      <h2 className="pleine-largeur">Nouvel accès</h2>
      <Champ libelle="Identifiant" aide="Ex. : cabinet-dupont (minuscules, chiffres, tiret).">
        <input value={username} onChange={(e) => setUsername(e.target.value)} autoCapitalize="none" autoComplete="off"
          required minLength={3} maxLength={64} pattern="[A-Za-z0-9][A-Za-z0-9._\-]{2,63}" />
      </Champ>
      <Champ libelle="Cabinet (facultatif)">
        <input value={organisation} onChange={(e) => setOrganisation(e.target.value)} maxLength={120} />
      </Champ>
      <Champ libelle="Dernier jour d'accès" aide="Un an au plus ; prolongeable.">
        <input type="date" value={dernierJour} onChange={(e) => setDernierJour(e.target.value)} min={dansJours(0)}
          max={dansJours(365)} required />
      </Champ>
      <Champ libelle="Votre mot de passe" aide="Pour confirmer que c'est bien vous.">
        <input type="password" value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)}
          autoComplete="current-password" required />
      </Champ>
      <Erreur message={erreur} />
      <button type="submit" disabled={envoi}>{envoi ? "Création…" : "Créer l'accès"}</button>
    </form>
  );
}

function LigneCompte({ c, onChange, onIdentifiants }: { c: Compte; onChange: () => void; onIdentifiants: (id: Identifiants) => void }) {
  // Prolonger : même mot de passe. Réactiver (révoqué, expiré) ou nouveau mot de passe (actif) : mot de passe régénéré
  const [mode, setMode] = useState<"prolonger" | "reactiver" | null>(null);
  const [dernierJour, setDernierJour] = useState(dansJours(90));
  const [motDePasse, setMotDePasse] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const notifier = useNotifier();

  const agir = async (action: () => Promise<unknown>, confirmation?: string) => {
    setErreur(null);
    try {
      await action();
      setMode(null);
      onChange();
      if (confirmation) notifier(confirmation);
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      setMotDePasse("");
    }
  };

  const titre = mode === "prolonger" ? "Prolonger" : c.actif ? "Nouveau mot de passe" : "Réactiver";

  const revoquer = () => {
    if (window.confirm(`Couper immédiatement l'accès de ${c.username} ?`)) {
      agir(() => api(`/api/comptes/lecteurs/${c.id}/revoquer`, { methode: "POST" }), `Accès de ${c.username} révoqué`);
    }
  };

  return (
    <li className="carte">
      <div className="ligne-titre">
        <strong>{c.username}{c.organisation && <span className="discret"> — {c.organisation}</span>}</strong>
        <Badge ton={c.actif ? "ok" : "neutre"}>{c.revoque ? "Révoqué" : c.actif ? "Actif" : "Expiré"}</Badge>
      </div>
      <p className="discret">
        {c.revoque ? "Accès coupé" : `Jusqu'au ${formaterDate(c.dernier_jour)} inclus`} · créé le {formaterDate(c.cree_le)} ·{" "}
        {c.derniere_connexion ? `dernière connexion le ${formaterDate(c.derniere_connexion)}` : "jamais connecté"}
      </p>
      {!mode && (
        <p>
          {c.actif ? (
            <>
              <button className="secondaire" onClick={() => setMode("prolonger")}>Prolonger</button>{" "}
              <button className="secondaire" onClick={() => setMode("reactiver")}>Nouveau mot de passe</button>{" "}
              <button className="danger" onClick={revoquer}>Révoquer</button>
            </>
          ) : (
            <button onClick={() => setMode("reactiver")}>Réactiver</button>
          )}
        </p>
      )}
      {mode && (
        <form className="grille-champs" aria-label={`${titre} ${c.username}`} onSubmit={(e) => {
          e.preventDefault();
          const corps = { dernier_jour: dernierJour, mot_de_passe: motDePasse };
          agir(async () => {
            if (mode === "prolonger") return api(`/api/comptes/lecteurs/${c.id}/prolonger`, { methode: "POST", corps });
            onIdentifiants(await api<Identifiants>(`/api/comptes/lecteurs/${c.id}/reactiver`, { methode: "POST", corps }));
          }, mode === "prolonger" ? `Accès de ${c.username} prolongé` : undefined);
        }}>
          {mode === "reactiver" && (
            <p className="pleine-largeur discret">
              Un nouveau mot de passe sera généré et affiché une seule fois ; l'ancien ne fonctionnera plus.
            </p>
          )}
          <Champ libelle="Nouveau dernier jour">
            <input type="date" value={dernierJour} onChange={(e) => setDernierJour(e.target.value)} min={dansJours(0)} max={dansJours(365)} required />
          </Champ>
          <Champ libelle="Votre mot de passe">
            <input type="password" value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)} autoComplete="current-password" required />
          </Champ>
          <button type="submit">{titre}</button>{" "}
          <button type="button" className="secondaire" onClick={() => setMode(null)}>Abandonner</button>
        </form>
      )}
      <Erreur message={erreur} />
    </li>
  );
}

export default function Acces() {
  const { donnees, erreur, chargement, recharger } = useApi<Compte[]>("/api/comptes/lecteurs");
  const [identifiants, setIdentifiants] = useState<Identifiants | null>(null);
  const [creation, setCreation] = useState(false);

  return (
    <>
      <p><Link to="/parametres">← Plus</Link></p>
      <div className="ligne-titre">
        <h1>Accès du cabinet</h1>
        {!creation && !identifiants && <button onClick={() => setCreation(true)}>+ Nouvel accès</button>}
      </div>
      <p className="discret">
        Un cabinet d'audit ou comptable consulte l'application <strong>sans pouvoir rien modifier</strong>. Il ne voit
        ni la présence (caméra) ni le relevé internet. Ses connexions, consultations et exports sont enregistrés au
        journal. Vous recevez un e-mail à chaque création ou réactivation d'accès.
      </p>
      {identifiants && <AfficheUneFois id={identifiants} onFerme={() => setIdentifiants(null)} />}
      {creation && !identifiants && (
        <Creation onCree={(id) => { setIdentifiants(id); setCreation(false); recharger(); }} />
      )}
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger} vide={donnees?.length === 0 && "Aucun accès pour l'instant."}>
        <ul className="liste">
          {donnees?.map((c) => <LigneCompte key={c.id} c={c} onChange={recharger} onIdentifiants={setIdentifiants} />)}
        </ul>
      </Etat>
    </>
  );
}
