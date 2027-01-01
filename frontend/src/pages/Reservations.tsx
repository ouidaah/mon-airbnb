import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import Calendrier from "../components/Calendrier";
import { Badge, Champ, Erreur, Etat, Montant, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { formaterDate, MOUVEMENTS, SOURCES } from "../lib/format";
import { depuisCentimes, versCentimes } from "../lib/montants";
import type { Reservation } from "../lib/types";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";
import { useNotifier } from "../components/Notifications";
import { useEnvoi } from "../lib/useEnvoi";

type Mvt = { kind: string; amount: string };

function NouvelleReservation({ onEnregistre }: { onEnregistre: () => void }) {
  const [source, setSource] = useState("airbnb");
  const [arrivee, setArrivee] = useState("");
  const [depart, setDepart] = useState("");
  const [client, setClient] = useState("");
  const [code, setCode] = useState("");
  const [mouvements, setMouvements] = useState<Mvt[]>([{ kind: "hebergement", amount: "" }]);
  const [erreur, setErreur] = useState<string | null>(null);

  const { envoi, garder } = useEnvoi();
  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    const liberer = garder();
    if (!liberer) return;
    try {
      const mvts = mouvements.filter((m) => m.amount.trim()).map((m) => {
        const c = versCentimes(m.amount);
        if (c === null) throw new Error(`Montant illisible : « ${m.amount} »`);
        return { kind: m.kind, amount: depuisCentimes(c) };
      });
      await api("/api/reservations", {
        methode: "POST",
        corps: { source, check_in: arrivee, check_out: depart, guest_label: client || null,
          confirmation_code: code || null, mouvements: mvts },
      });
      onEnregistre();
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      liberer();
    }
  };

  return (
    <form onSubmit={soumettre} className="grille-champs">
      <Champ libelle="Canal">
        <select value={source} onChange={(e) => setSource(e.target.value)}>
          {Object.entries(SOURCES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </Champ>
      <Champ libelle="Arrivée"><input type="date" value={arrivee} onChange={(e) => setArrivee(e.target.value)} required /></Champ>
      <Champ libelle="Départ"><input type="date" value={depart} onChange={(e) => setDepart(e.target.value)} required /></Champ>
      <Champ libelle="Client (prénom ou initiale)"><input value={client} onChange={(e) => setClient(e.target.value)} maxLength={60} /></Champ>
      <Champ libelle="Code de confirmation"><input value={code} onChange={(e) => setCode(e.target.value)} maxLength={40} /></Champ>
      <fieldset className="pleine-largeur">
        <legend>Montants</legend>
        <p className="discret">Les frais et retenues se saisissent en négatif (ex. −2 700). Le revenu net est calculé, jamais saisi.</p>
        {mouvements.map((m, i) => (
          <div key={i} className="ligne-charge">
            <select aria-label={`Type de montant ${i + 1}`} value={m.kind}
              onChange={(e) => setMouvements(mouvements.map((x, j) => (j === i ? { ...x, kind: e.target.value } : x)))}>
              {Object.entries(MOUVEMENTS).filter(([k]) => k !== "montant_declare").map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
            <input aria-label={`Montant ${i + 1}`} inputMode="numeric" value={m.amount}
              onChange={(e) => setMouvements(mouvements.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))} />
          </div>
        ))}
        <button type="button" className="secondaire" onClick={() => setMouvements([...mouvements, { kind: "frais_service_hote", amount: "" }])}>+ Montant</button>
      </fieldset>
      <Erreur message={erreur} />
      <button type="submit" disabled={envoi}>{envoi ? "Enregistrement…" : "Enregistrer le séjour"}</button>
    </form>
  );
}

export default function Reservations() {
  const lecteur = useLectureSeule();
  const notifier = useNotifier();
  const { donnees, erreur, chargement, recharger } = useApi<Reservation[]>("/api/reservations");
  const [creation, setCreation] = useState(false);
  const [vue, setVue] = useState<"calendrier" | "liste">("calendrier");

  return (
    <>
      <PageHeader titre="Séjours" description="Calendrier d'occupation et séjours déclarés." actions={!lecteur && (
        <button onClick={() => setCreation(!creation)}>{creation ? "Fermer" : "+ Nouveau"}</button>
      )} />
      <div className="onglets" role="tablist">
        <button role="tab" aria-selected={vue === "calendrier"} className={vue === "calendrier" ? "" : "secondaire"} onClick={() => setVue("calendrier")}>Calendrier</button>
        <button role="tab" aria-selected={vue === "liste"} className={vue === "liste" ? "" : "secondaire"} onClick={() => setVue("liste")}>Liste</button>
      </div>
      {creation && <section className="carte"><NouvelleReservation onEnregistre={() => { setCreation(false); recharger(); notifier("Séjour enregistré"); }} /></section>}
      {vue === "calendrier" && <Calendrier />}
      {vue === "liste" && <Etat chargement={chargement} erreur={erreur} onReessayer={recharger} vide={donnees?.length === 0 && "Aucun séjour enregistré."}>
        <ul className="liste">
          {donnees?.map((r) => (
            <li key={r.id} className={`carte ${r.status === "annulee" ? "annulee" : ""}`}>
              <div className="ligne-titre">
                <strong>{formaterDate(r.check_in)} → {formaterDate(r.check_out)}</strong>
                <Montant valeur={r.revenu_net} devise={r.currency} />
              </div>
              <span className="discret">{r.nights} nuit(s) · {r.guest_label ?? "sans nom"} · </span>
              <Badge ton={r.source === "agence" ? "attention" : "neutre"}>{SOURCES[r.source]}</Badge>
              {r.status === "annulee" && <Badge ton="alerte">Annulé : {r.cancel_reason}</Badge>}
              {r.statement_id && <> <Link to={`/comptes-rendus/${r.statement_id}`}>Compte rendu</Link></>}
              {r.notes && <p className="discret">{r.notes}</p>}
            </li>
          ))}
        </ul>
      </Etat>}
    </>
  );
}
