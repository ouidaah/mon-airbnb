import { type ChangeEvent, useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Champ, Erreur, Etat } from "../components/ui";
import { api } from "../lib/api";
import { aujourdhui, formaterDate } from "../lib/format";
import { useApi } from "../lib/useApi";

type JourPresence = { date: string; etat: "detecte" | "non_detecte" | "non_couvert" };
type Capture = {
  id: number;
  mois: string;
  pris_le: string;
  document_id: number;
  couvert_du: string | null;
  couvert_au: string | null;
  valide_le: string | null;
  jours_detectes: string[];
};
type VueMois = { mois: string; jours: JourPresence[]; captures: Capture[] };
type Periode = { debut: string; fin: string; duree: number; nature: string; sans_sejour: boolean };
type Synthese = {
  couverture: { premier: string; dernier: string; jours_observes: number; jours_detectes: number } | null;
  periodes: Periode[];
  presences_sans_sejour: Periode[];
  sejours_sans_detection: { reservation_id: number; arrivee: string; depart: string; libelle: string }[];
};

const NOMS_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const NATURES: Record<string, { texte: string; ton: "neutre" | "attention" | "alerte" }> = {
  passage: { texte: "passage", ton: "neutre" },
  possible: { texte: "séjour possible", ton: "attention" },
  probable: { texte: "séjour probable", ton: "attention" },
};
const ENTETES = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"];

function joursDuMois(mois: string): string[] {
  const [a, m] = mois.split("-").map(Number);
  const nombre = new Date(a, m, 0).getDate();
  return Array.from({ length: nombre }, (_, i) => `${mois}-${String(i + 1).padStart(2, "0")}`);
}

function decalage(mois: string): number {
  const [a, m] = mois.split("-").map(Number);
  return (new Date(a, m - 1, 1).getDay() + 6) % 7; // semaine commençant le lundi
}

function libelleMois(mois: string): string {
  const [a, m] = mois.split("-").map(Number);
  return `${NOMS_MOIS[m - 1]} ${a}`;
}

/** Saisie des jours marqués d'un point bleu sur la capture, à côté de l'image. */
function Validation({ capture, onFini }: { capture: Capture; onFini: () => void }) {
  const [du, setDu] = useState(capture.couvert_du ?? `${capture.mois}-01`);
  const [au, setAu] = useState(capture.couvert_au ?? `${capture.mois}-01`);
  const [coches, setCoches] = useState<Set<string>>(new Set(capture.jours_detectes));
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const cochable = (j: string) => (j >= du && j <= au) || j === capture.pris_le;
  const basculer = (j: string) => {
    const suivant = new Set(coches);
    if (suivant.has(j)) suivant.delete(j);
    else suivant.add(j);
    setCoches(suivant);
  };
  const valider = async () => {
    setErreur(null);
    setEnvoi(true);
    try {
      await api(`/api/presence/captures/${capture.id}/valider`, {
        methode: "POST",
        corps: { couvert_du: du, couvert_au: au, jours_detectes: [...coches].filter(cochable).sort() },
      });
      onFini();
    } catch (e) {
      setErreur((e as Error).message);
    } finally {
      setEnvoi(false);
    }
  };
  return (
    <section className="carte" aria-label="Saisie de la capture">
      <h2>Capture de {libelleMois(capture.mois)}</h2>
      <div className="capture-et-saisie">
        <img src={`/api/justificatifs/${capture.document_id}/fichier`} alt={`Capture du calendrier de la caméra, ${libelleMois(capture.mois)}`} className="capture-image" />
        <div>
          <p className="discret">
            Touchez chaque jour marqué d'un point bleu sur la capture. Les jours grisés sont hors de la période que la
            capture peut montrer (environ 30 jours avant le {formaterDate(capture.pris_le)}) : ils ne comptent pas comme
            des absences.
          </p>
          <div className="grille-calendrier" role="group" aria-label="Jours avec détection">
            {ENTETES.map((j) => <span key={j} className="entete-jour">{j}</span>)}
            {Array.from({ length: decalage(capture.mois) }, (_, i) => <span key={`v${i}`} />)}
            {joursDuMois(capture.mois).map((j) => (
              <button key={j} type="button" className={`jour jour-presence${coches.has(j) && cochable(j) ? " detecte" : ""}`}
                disabled={!cochable(j)} aria-pressed={coches.has(j) && cochable(j)} onClick={() => basculer(j)}
                aria-label={`${formaterDate(j)}${cochable(j) ? "" : " (hors capture)"}`}>
                <span className="numero">{Number(j.slice(8))}</span>
                {coches.has(j) && cochable(j) && <i className="point-presence" aria-hidden="true" />}
              </button>
            ))}
          </div>
          <div className="grille-champs">
            <Champ libelle="Période couverte : du"><input type="date" value={du} onChange={(e) => setDu(e.target.value)} /></Champ>
            <Champ libelle="au" aide="La veille de la capture au plus tard"><input type="date" value={au} onChange={(e) => setAu(e.target.value)} /></Champ>
          </div>
          <p>{[...coches].filter(cochable).length} jour(s) coché(s).</p>
          <Erreur message={erreur} />
          <button onClick={valider} disabled={envoi}>{envoi ? "Enregistrement…" : "Valider"}</button>{" "}
          <button className="secondaire" onClick={onFini}>Fermer</button>
        </div>
      </div>
    </section>
  );
}

function Ajout({ mois, onDepose }: { mois: string; onDepose: (c: Capture) => void }) {
  const [prisLe, setPrisLe] = useState(aujourdhui());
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
    formulaire.append("mois", mois);
    formulaire.append("pris_le", prisLe);
    try {
      onDepose(await api<Capture>("/api/presence/captures", { methode: "POST", formulaire }));
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      setEnvoi(false);
    }
  };
  return (
    <section className="carte">
      <h2>Ajouter une capture de {libelleMois(mois)}</h2>
      <Champ libelle="Capture faite le"><input type="date" value={prisLe} max={aujourdhui()} onChange={(e) => setPrisLe(e.target.value)} /></Champ>
      <label className="bouton">
        {envoi ? "Envoi…" : "Choisir la capture"}
        <input type="file" accept="image/png,image/jpeg" onChange={deposer} hidden disabled={envoi} />
      </label>
      <Erreur message={erreur} />
    </section>
  );
}

export default function Presence() {
  const maintenant = new Date();
  const [mois, setMois] = useState(`${maintenant.getFullYear()}-${String(maintenant.getMonth() + 1).padStart(2, "0")}`);
  const [enCours, setEnCours] = useState<Capture | null>(null);
  const vue = useApi<VueMois>(`/api/presence/mois?mois=${mois}`);
  const synthese = useApi<Synthese>("/api/presence/synthese");
  const actualiser = () => {
    setEnCours(null);
    vue.recharger();
    synthese.recharger();
  };

  return (
    <>
      <p><Link to="/parametres">← Plus</Link></p>
      <h1>Présence</h1>
      <p className="discret">
        Jours de passage enregistrés par la caméra du palier, saisis à partir des captures du calendrier Tapo (le 1er
        et le 15 du mois). Solution d'attente avant la serrure Nuki. Ce sont des indices, pas des preuves.
      </p>
      <Champ libelle="Mois"><input type="month" value={mois} onChange={(e) => e.target.value && setMois(e.target.value)} /></Champ>

      {enCours ? <Validation capture={enCours} onFini={actualiser} /> : <Ajout mois={mois} onDepose={setEnCours} />}

      <Etat chargement={vue.chargement} erreur={vue.erreur} onReessayer={vue.recharger}>
        {vue.donnees && (
          <section className="carte" aria-label={`Présence en ${libelleMois(mois)}`}>
            <h2>{libelleMois(mois)}</h2>
            <ul className="legende-calendrier" aria-label="Légende">
              <li><i className="point-presence" />Détection</li>
              <li><i className="case-non-couvert" />Non couvert par une capture</li>
            </ul>
            <div className="grille-calendrier">
              {ENTETES.map((j) => <span key={j} className="entete-jour">{j}</span>)}
              {Array.from({ length: decalage(mois) }, (_, i) => <span key={`v${i}`} />)}
              {vue.donnees.jours.map((j) => (
                <span key={j.date} className={`jour jour-presence ${j.etat}`}
                  aria-label={`${formaterDate(j.date)} : ${j.etat === "detecte" ? "détection" : j.etat === "non_detecte" ? "aucune détection" : "non couvert"}`}>
                  <span className="numero">{Number(j.date.slice(8))}</span>
                  {j.etat === "detecte" && <i className="point-presence" aria-hidden="true" />}
                </span>
              ))}
            </div>
            {vue.donnees.captures.length > 0 && (
              <ul className="lignes">
                {vue.donnees.captures.map((c) => (
                  <li key={c.id}>
                    <span>
                      Capture du {formaterDate(c.pris_le)}{" "}
                      {c.valide_le ? <Badge ton="ok">validée</Badge> : <Badge ton="attention">à saisir</Badge>}
                    </span>
                    <button className="secondaire" onClick={() => setEnCours(c)}>{c.valide_le ? "Modifier" : "Saisir"}</button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </Etat>

      <Etat chargement={synthese.chargement} erreur={synthese.erreur} onReessayer={synthese.recharger}>
        {synthese.donnees && (
          <section className="carte" aria-label="Périodes de présence">
            <h2>Périodes de présence</h2>
            {synthese.donnees.couverture ? (
              <p className="discret">
                Jours couverts : du {formaterDate(synthese.donnees.couverture.premier)} au{" "}
                {formaterDate(synthese.donnees.couverture.dernier)} ({synthese.donnees.couverture.jours_observes} jours).
              </p>
            ) : <p className="discret">Aucune capture saisie pour l'instant.</p>}
            <ul className="lignes">
              {synthese.donnees.periodes.map((p) => (
                <li key={p.debut}>
                  <span>{formaterDate(p.debut)} → {formaterDate(p.fin)} · {p.duree} jour(s)</span>
                  <span>
                    <Badge ton={NATURES[p.nature].ton}>{NATURES[p.nature].texte}</Badge>{" "}
                    {p.nature !== "passage" && (p.sans_sejour ? <Badge ton="alerte">sans séjour déclaré</Badge> : <Badge ton="ok">expliqué</Badge>)}
                  </span>
                </li>
              ))}
            </ul>
            {synthese.donnees.sejours_sans_detection.length > 0 && (
              <>
                <h3>Séjours déclarés sans détection</h3>
                <ul className="lignes">
                  {synthese.donnees.sejours_sans_detection.map((s) => (
                    <li key={s.reservation_id}><span>{s.libelle}</span><span>{formaterDate(s.arrivee)} → {formaterDate(s.depart)}</span></li>
                  ))}
                </ul>
              </>
            )}
            <p className="discret">
              Une présence est expliquée par un séjour déclaré ou par un blocage « usage personnel » ou « travaux »
              (Séjours → Calendrier). <Link to="/anomalies">Voir les points à vérifier</Link>
            </p>
          </section>
        )}
      </Etat>
    </>
  );
}
