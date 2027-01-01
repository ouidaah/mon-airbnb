import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Champ, Erreur, Etat, Montant, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { formaterDate } from "../lib/format";
import { useLectureSeule } from "../lib/session";
import { useNotifier } from "../components/Notifications";

type Anomalie = {
  id: number;
  regle: string;
  regle_libelle: string;
  gravite: "important" | "a_verifier" | "info";
  statut: string;
  titre: string;
  message: string;
  montant: string | null;
  mois: string | null;
  reservation_id: number | null;
  expense_id: number | null;
  statement_id: number | null;
  note: string | null;
};

const GRAVITES = [
  { cle: "important", titre: "Important", ton: "alerte" },
  { cle: "a_verifier", titre: "À vérifier", ton: "attention" },
  { cle: "info", titre: "Pour information", ton: "neutre" },
] as const;
const STATUTS: Record<string, string> = {
  ouverte: "Ouverte", en_discussion: "En discussion", justifiee: "Justifiée", confirmee: "Confirmée", close: "Close",
};

function Traitement({ a, onFait }: { a: Anomalie; onFait: () => void }) {
  const [statut, setStatut] = useState(a.statut);
  const [note, setNote] = useState(a.note ?? "");
  const notifier = useNotifier();
  const [erreur, setErreur] = useState<string | null>(null);
  const enregistrer = async () => {
    setErreur(null);
    try {
      await api(`/api/anomalies/${a.id}`, { methode: "PATCH", corps: { statut, note } });
      notifier("Point mis à jour");
      onFait();
    } catch (err) {
      setErreur((err as Error).message);
    }
  };
  return (
    <div className="grille-champs">
      <Champ libelle="Statut">
        <select value={statut} onChange={(e) => setStatut(e.target.value)}>
          {Object.entries(STATUTS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </Champ>
      <Champ libelle="Votre note" aide="Obligatoire pour « justifiée » ou « close »">
        <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} />
      </Champ>
      <Erreur message={erreur} />
      <button className="secondaire" onClick={enregistrer}>Enregistrer</button>
    </div>
  );
}

function Message({ ids, onEnvoye }: { ids: number[]; onEnvoye: (texte: string) => void }) {
  const [brouillon, setBrouillon] = useState<{ objet: string; corps: string; destinataire: string } | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  useEffect(() => {
    api<{ objet: string; corps: string; destinataire: string }>("/api/anomalies/brouillon", { methode: "POST", corps: { ids } })
      .then(setBrouillon).catch((e: Error) => setErreur(e.message));
  }, [ids]);
  const envoyer = async () => {
    if (!brouillon || !window.confirm(`Envoyer ce message à ${brouillon.destinataire} (copie à vous) ?`)) return;
    setEnvoi(true);
    setErreur(null);
    try {
      const r = await api<{ message: string }>("/api/conciergerie/message", { methode: "POST", corps: { objet: brouillon.objet, corps: brouillon.corps, ids } });
      onEnvoye(r.message);
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      setEnvoi(false);
    }
  };
  if (!brouillon) return <Erreur message={erreur} />;
  return (
    <section className="carte" aria-label="Message à la conciergerie">
      <h2>Message à la conciergerie</h2>
      <p className="discret">Relisez et modifiez librement. Rien n'est envoyé sans votre clic. Destinataire : {brouillon.destinataire || "non configuré"}.</p>
      <Champ libelle="Objet"><input value={brouillon.objet} onChange={(e) => setBrouillon({ ...brouillon, objet: e.target.value })} /></Champ>
      <Champ libelle="Message"><textarea rows={16} value={brouillon.corps} onChange={(e) => setBrouillon({ ...brouillon, corps: e.target.value })} /></Champ>
      <Erreur message={erreur} />
      <p>
        <button onClick={envoyer} disabled={envoi}>{envoi ? "Envoi…" : "Envoyer à la conciergerie"}</button>{" "}
        <button className="secondaire" onClick={() => navigator.clipboard?.writeText(`${brouillon.objet}\n\n${brouillon.corps}`)}>Copier le texte</button>
      </p>
    </section>
  );
}

export default function Anomalies() {
  const lecteur = useLectureSeule();
  const [liste, setListe] = useState<Anomalie[] | null>(null);
  const [toutes, setToutes] = useState(false);
  const [ouverte, setOuverte] = useState<number | null>(null);
  const [choisies, setChoisies] = useState<number[]>([]);
  const [redaction, setRedaction] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const charger = async (detecter = false) => {
    try {
      if (detecter) await api("/api/anomalies/detecter", { methode: "POST" });
      const l = await api<Anomalie[]>(`/api/anomalies${toutes ? "?toutes=true" : ""}`);
      setListe(l);
      setChoisies((c) => (c.length ? c : l.filter((a) => a.gravite !== "info" && a.statut === "ouverte").map((a) => a.id)));
    } catch (err) {
      setErreur((err as Error).message);
    }
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { charger(true); }, [toutes]);
  const basculer = (id: number) => setChoisies((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]));

  return (
    <>
      <PageHeader titre="Points à vérifier" description="Tous les contrôles réunis : comptes rendus, Airbnb, calendrier, justificatifs, montants inhabituels et retards. Ce sont des questions à éclaircir, pas des conclusions." />
      <div className="filtres">
        <label className="case"><input type="checkbox" checked={toutes} onChange={(e) => setToutes(e.target.checked)} /> Afficher aussi les points traités</label>
        {!lecteur && <button onClick={() => { setRedaction(true); setInfo(null); }} disabled={!choisies.length}>Préparer un message ({choisies.length})</button>}
      </div>
      {info && <p className="ok">{info}</p>}
      {redaction && <Message ids={choisies} onEnvoye={(t) => { setInfo(t); setRedaction(false); setChoisies([]); charger(); }} />}
      <Etat chargement={liste === null && !erreur} erreur={erreur} vide={liste?.length === 0 && "Aucun point ouvert."}>
        {GRAVITES.map((g) => {
          const groupe = liste?.filter((a) => a.gravite === g.cle) ?? [];
          if (!groupe.length) return null;
          return (
            <section key={g.cle} aria-label={g.titre}>
              <h2>{g.titre} ({groupe.length})</h2>
              <ul className="liste">
                {groupe.map((a) => (
                  <li key={a.id} className="carte">
                    <div className="ligne-titre">
                      {lecteur ? <strong>{a.titre}</strong> : (
                        <label className="case">
                          <input type="checkbox" checked={choisies.includes(a.id)} onChange={() => basculer(a.id)} aria-label={`Inclure « ${a.titre} » dans le message`} />
                          <strong>{a.titre}</strong>
                        </label>
                      )}
                      <Badge ton={a.statut === "ouverte" ? g.ton : "neutre"}>{STATUTS[a.statut]}</Badge>
                    </div>
                    <p>{a.message}</p>
                    <p className="discret">
                      {a.regle_libelle}{a.mois && ` · ${formaterDate(a.mois).slice(3)}`}{a.montant && <> · <Montant valeur={a.montant} /></>}
                      {a.statement_id && <> · <Link to={`/comptes-rendus/${a.statement_id}`}>compte rendu</Link></>}
                      {a.expense_id && <> · <Link to={`/depenses/${a.expense_id}`}>dépense</Link></>}
                      {a.regle === "airbnb" && <> · <Link to="/rapprochement">contrôle Airbnb</Link></>}
                    </p>
                    {a.note && <p className="discret">Note : {a.note}</p>}
                    {!lecteur && (ouverte === a.id
                      ? <Traitement a={a} onFait={() => { setOuverte(null); charger(); }} />
                      : <button className="secondaire" onClick={() => setOuverte(a.id)}>Mettre à jour</button>)}
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </Etat>
    </>
  );
}
