import { type ChangeEvent, useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Erreur, Etat } from "../components/ui";
import { api } from "../lib/api";
import { formaterDate } from "../lib/format";
import { formaterMontant } from "../lib/montants";
import { useApi } from "../lib/useApi";

type Ligne = {
  ligne: number;
  statut: string;
  messages: string[];
  donnees: { code?: string; voyageur?: string; debut?: string; fin?: string; revenu?: string; devise?: string };
};
type Lot = {
  id: number;
  fichier: string;
  statut: "previsualise" | "confirme" | "annule";
  compte: Record<string, number>;
  couverture: [string, string] | null;
  cree_le: string;
  lignes?: Ligne[];
};

const STATUTS: Record<string, { texte: string; ton: "ok" | "attention" | "alerte" | "neutre" }> = {
  rapprochee: { texte: "Rapprochée d'un séjour déclaré", ton: "ok" },
  deja_importee: { texte: "Déjà importée", ton: "neutre" },
  nouvelle: { texte: "Nouvelle : non déclarée", ton: "attention" },
  dates_differentes: { texte: "Dates différentes", ton: "alerte" },
  ignoree: { texte: "Ignorée (annulée)", ton: "neutre" },
  rejetee: { texte: "Rejetée", ton: "alerte" },
};
const ETATS_LOT = { previsualise: "À confirmer", confirme: "Confirmé", annule: "Annulé" };

function Apercu({ lot, onFini }: { lot: Lot; onFini: () => void }) {
  const [erreur, setErreur] = useState<string | null>(null);
  const agir = async (action: "confirmer" | "annuler") => {
    setErreur(null);
    try {
      await api(`/api/imports/${lot.id}/${action}`, { methode: "POST" });
      onFini();
    } catch (err) {
      setErreur((err as Error).message);
    }
  };
  return (
    <section className="carte" aria-label="Aperçu de l'import">
      <h2>{lot.statut === "previsualise" ? "Aperçu : rien n'est encore enregistré" : `Import ${ETATS_LOT[lot.statut].toLowerCase()}`}</h2>
      <p className="discret">
        {lot.fichier}{lot.couverture && ` · séjours du ${formaterDate(lot.couverture[0])} au ${formaterDate(lot.couverture[1])}`}
      </p>
      <p>{Object.entries(lot.compte).map(([s, n]) => <Badge key={s} ton={STATUTS[s]?.ton}>{n} · {STATUTS[s]?.texte ?? s}</Badge>)}</p>
      <ul className="lignes">
        {lot.lignes?.map((l) => (
          <li key={l.ligne}>
            <span>
              {l.donnees.debut ? `${formaterDate(l.donnees.debut)} → ${formaterDate(l.donnees.fin)}` : `Ligne ${l.ligne}`}
              {l.donnees.voyageur && ` · ${l.donnees.voyageur}`}
              {l.messages.map((m) => <small key={m} className="discret"><br />{m}</small>)}
            </span>
            <span>
              {l.donnees.revenu && formaterMontant(l.donnees.revenu, l.donnees.devise)}{" "}
              <Badge ton={STATUTS[l.statut]?.ton}>{STATUTS[l.statut]?.texte ?? l.statut}</Badge>
            </span>
          </li>
        ))}
      </ul>
      <p className="discret">Les montants Airbnb servent au contrôle : ils ne s'ajoutent jamais aux revenus déclarés par la conciergerie.</p>
      <Erreur message={erreur} />
      {lot.statut === "previsualise" && (
        <p>
          <button onClick={() => agir("confirmer")}>Confirmer l'import</button>{" "}
          <button className="secondaire" onClick={() => agir("annuler")}>Abandonner</button>
        </p>
      )}
    </section>
  );
}

export default function Imports() {
  const historique = useApi<Lot[]>("/api/imports");
  const [lot, setLot] = useState<Lot | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const deposer = async (e: ChangeEvent<HTMLInputElement>) => {
    const fichier = e.target.files?.[0];
    e.target.value = "";
    if (!fichier) return;
    setErreur(null);
    setEnvoi(true);
    const formulaire = new FormData();
    formulaire.append("fichier", fichier);
    try {
      setLot(await api<Lot>("/api/imports", { methode: "POST", formulaire }));
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      setEnvoi(false);
    }
  };

  const annulerConfirme = async (id: number) => {
    setErreur(null);
    try {
      await api(`/api/imports/${id}/annuler`, { methode: "POST" });
      historique.recharger();
    } catch (err) {
      setErreur((err as Error).message);
    }
  };

  return (
    <>
      <p><Link to="/parametres">← Plus</Link></p>
      <h1>Import Airbnb</h1>
      <p className="discret">
        Dans Airbnb : Réservations → Exporter (CSV). Déposez le fichier tel quel, sans l'ouvrir dans Excel.
        Vous verrez ce qui va changer avant de confirmer ; réimporter le même fichier ne crée aucun doublon.
      </p>
      <label className="bouton">
        {envoi ? "Analyse…" : "Choisir le fichier CSV"}
        <input type="file" accept=".csv,text/csv" onChange={deposer} hidden disabled={envoi} />
      </label>
      <Erreur message={erreur} />
      {lot && <Apercu lot={lot} onFini={() => { setLot(null); historique.recharger(); }} />}

      <h2>Historique</h2>
      <Etat chargement={historique.chargement} erreur={historique.erreur} onReessayer={historique.recharger} vide={historique.donnees?.length === 0 && "Aucun import."}>
        <ul className="lignes carte">
          {historique.donnees?.map((h) => (
            <li key={h.id}>
              <span>{formaterDate(h.cree_le)} · {h.fichier} <Badge ton={h.statut === "confirme" ? "ok" : "neutre"}>{ETATS_LOT[h.statut]}</Badge></span>
              {h.statut === "confirme" && <button className="secondaire" onClick={() => annulerConfirme(h.id)}>Annuler l'import</button>}
            </li>
          ))}
        </ul>
      </Etat>
      <p><Link to="/rapprochement">Voir le contrôle Airbnb ↔ comptes rendus →</Link></p>
    </>
  );
}
