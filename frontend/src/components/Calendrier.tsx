import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../lib/api";
import { formaterDate, SOURCES } from "../lib/format";
import { useApi } from "../lib/useApi";
import { Badge, Champ, Erreur, Etat } from "./ui";
import { useLectureSeule } from "../lib/session";
import { useNotifier } from "./Notifications";
import { useEnvoi } from "../lib/useEnvoi";

type Jour = {
  date: string;
  sejour: { id: number; source: string; libelle: string; arrivee: boolean } | null;
  airbnb: { kind: "reserve" | "bloque"; code: string | null } | null;
  blocage: { id: number; reason: string } | null;
  ecarts: string[];
  presence: boolean | null;
};
type EcartCal = { type: string; debut: string; fin: string; nuits: number; message: string };
type Vue = { mois: string; jours: Jour[]; fenetre: { debut: string; fin: string } | null; ecarts_du_mois: EcartCal[] };
type Blocage = { id: number; start_date: string; end_date: string; reason: string; note: string | null };

const MOTIFS: Record<string, string> = {
  usage_proprietaire: "Usage personnel",
  travaux: "Travaux",
  non_commercialise: "Non commercialisé",
  autre: "Autre",
};
const NOMS_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];

function decaler(mois: string, n: number): string {
  const [a, m] = mois.split("-").map(Number);
  const d = new Date(a, m - 1 + n, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function description(j: Jour): string[] {
  const lignes: string[] = [];
  if (j.sejour) lignes.push(`Séjour déclaré : ${j.sejour.libelle} (${SOURCES[j.sejour.source] ?? j.sejour.source})`);
  if (j.airbnb) lignes.push(j.airbnb.kind === "reserve" ? `Réservé sur Airbnb${j.airbnb.code ? ` (${j.airbnb.code})` : ""}` : "Bloqué sur Airbnb");
  if (j.blocage) lignes.push(`Bloqué par vous : ${MOTIFS[j.blocage.reason]}`);
  if (j.presence === true) lignes.push("Passage enregistré par la caméra");
  if (!lignes.length) lignes.push("Libre");
  return lignes;
}

function NouveauBlocage({ onCree }: { onCree: () => void }) {
  const [debut, setDebut] = useState("");
  const [reprise, setReprise] = useState("");
  const [motif, setMotif] = useState("usage_proprietaire");
  const [erreur, setErreur] = useState<string | null>(null);
  const { envoi, garder } = useEnvoi();
  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    const liberer = garder();
    if (!liberer) return;
    try {
      await api("/api/blocages", { methode: "POST", corps: { start_date: debut, end_date: reprise, reason: motif } });
      setDebut("");
      setReprise("");
      onCree();
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      liberer();
    }
  };
  return (
    <form onSubmit={soumettre} className="grille-champs">
      <Champ libelle="Première nuit bloquée"><input type="date" value={debut} onChange={(e) => setDebut(e.target.value)} required /></Champ>
      <Champ libelle="Jour de reprise" aide="Premier jour de nouveau disponible"><input type="date" value={reprise} onChange={(e) => setReprise(e.target.value)} required /></Champ>
      <Champ libelle="Motif">
        <select value={motif} onChange={(e) => setMotif(e.target.value)}>
          {Object.entries(MOTIFS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </Champ>
      <Erreur message={erreur} />
      <button type="submit" disabled={envoi}>{envoi ? "Enregistrement…" : "Bloquer ces dates"}</button>
    </form>
  );
}

export default function Calendrier() {
  const lecteur = useLectureSeule();
  const notifier = useNotifier();
  const maintenant = new Date();
  const [mois, setMois] = useState(`${maintenant.getFullYear()}-${String(maintenant.getMonth() + 1).padStart(2, "0")}`);
  const [choisi, setChoisi] = useState<Jour | null>(null);
  const [ajout, setAjout] = useState(false);
  const vue = useApi<Vue>(`/api/calendrier/mois?mois=${mois}`);
  const blocages = useApi<Blocage[]>("/api/blocages");
  const [a, m] = mois.split("-").map(Number);
  const decalage = (new Date(a, m - 1, 1).getDay() + 6) % 7; // semaine commençant le lundi

  const actualiser = () => {
    vue.recharger();
    blocages.recharger();
  };
  const retirer = async (id: number) => {
    await api(`/api/blocages/${id}`, { methode: "DELETE" });
    actualiser();
    notifier("Blocage retiré");
  };

  return (
    <>
      <div className="ligne-titre">
        <button className="secondaire" aria-label="Mois précédent" onClick={() => { setMois(decaler(mois, -1)); setChoisi(null); }}>‹</button>
        <h2>{NOMS_MOIS[m - 1]} {a}</h2>
        <button className="secondaire" aria-label="Mois suivant" onClick={() => { setMois(decaler(mois, 1)); setChoisi(null); }}>›</button>
      </div>
      <ul className="legende-calendrier" aria-label="Légende">
        <li><i className="case-sejour serie-1" />Séjour Airbnb</li>
        <li><i className="case-sejour serie-2" />Séjour Agence</li>
        <li><i className="case-blocage" />Bloqué par vous</li>
        <li><i className="repere-airbnb" />Réservé ou bloqué sur Airbnb</li>
        {!lecteur && <li><i className="point-presence" />Passage (caméra)</li>}
        <li><span className="marque-ecart">!</span>À vérifier</li>
      </ul>
      <Etat chargement={vue.chargement} erreur={vue.erreur} onReessayer={vue.recharger}>
        {vue.donnees && (
          <>
            {!vue.donnees.fenetre && (
              <p className="discret">Calendrier Airbnb non synchronisé{lecteur ? "." : <> : <Link to="/parametres">ajoutez le lien d'export</Link> pour comparer avec les séjours déclarés.</>}</p>
            )}
            <div className="grille-calendrier" role="grid" aria-label={`Calendrier de ${NOMS_MOIS[m - 1]} ${a}`}>
              {["lun", "mar", "mer", "jeu", "ven", "sam", "dim"].map((j) => <span key={j} className="entete-jour" role="columnheader">{j}</span>)}
              {Array.from({ length: decalage }, (_, i) => <span key={`v${i}`} />)}
              {vue.donnees.jours.map((j) => {
                const classes = ["jour", j.sejour ? `occupe ${j.sejour.source === "airbnb" ? "serie-1" : "serie-2"}` : "",
                  j.blocage ? "bloque-vous" : "", choisi?.date === j.date ? "choisi" : ""].join(" ");
                return (
                  <button key={j.date} role="gridcell" className={classes} onClick={() => setChoisi(j)}
                    aria-label={`${formaterDate(j.date)} : ${description(j).join(", ")}${j.ecarts.length ? ", à vérifier" : ""}`}>
                    <span className="numero">{Number(j.date.slice(8))}</span>
                    {j.airbnb && <i className={`repere-airbnb ${j.airbnb.kind}`} aria-hidden="true" />}
                    {j.presence && <i className="point-presence" aria-hidden="true" />}
                    {j.ecarts.length > 0 && <span className="marque-ecart" aria-hidden="true">!</span>}
                  </button>
                );
              })}
            </div>
            {choisi && (
              <section className="carte" aria-label="Détail du jour">
                <strong>{formaterDate(choisi.date)}</strong>
                <ul className="lignes">{description(choisi).map((l) => <li key={l}>{l}</li>)}</ul>
                {choisi.ecarts.length > 0 && <p className="attention">⚠ À vérifier : voir la liste ci-dessous.</p>}
              </section>
            )}
            {vue.donnees.ecarts_du_mois.length > 0 && (
              <section className="carte carte-alerte" aria-label="Écarts avec le calendrier Airbnb">
                <h2>À vérifier avec la conciergerie</h2>
                <ul className="lignes">
                  {vue.donnees.ecarts_du_mois.map((e) => (
                    <li key={`${e.type}-${e.debut}`}>
                      <span>{e.message}</span>
                      <span className="discret">{formaterDate(e.debut)} → {formaterDate(e.fin)} · {e.nuits} nuit(s)</span>
                    </li>
                  ))}
                </ul>
                <p className="discret">Ce sont des différences entre le calendrier Airbnb et les comptes rendus, pas des conclusions.</p>
              </section>
            )}
            {vue.donnees.fenetre && (
              <p className="discret">Calendrier Airbnb connu du {formaterDate(vue.donnees.fenetre.debut)} au {formaterDate(vue.donnees.fenetre.fin)}.</p>
            )}
          </>
        )}
      </Etat>

      <section className="carte">
        <div className="ligne-titre">
          <h2>{lecteur ? "Blocages" : "Vos blocages"}</h2>
          {!lecteur && <button className="secondaire" onClick={() => setAjout(!ajout)}>{ajout ? "Fermer" : "+ Bloquer"}</button>}
        </div>
        {ajout && <NouveauBlocage onCree={() => { setAjout(false); actualiser(); notifier("Dates bloquées"); }} />}
        {blocages.donnees?.length === 0 && <p className="discret">Aucun blocage.</p>}
        <ul className="lignes">
          {blocages.donnees?.map((b) => (
            <li key={b.id}>
              <span>{formaterDate(b.start_date)} → {formaterDate(b.end_date)} <Badge>{MOTIFS[b.reason]}</Badge></span>
              {!lecteur && <button className="secondaire" onClick={() => retirer(b.id)}>Retirer</button>}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
