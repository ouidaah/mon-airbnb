import { type FormEvent, useState } from "react";

import { Champ, Erreur, Etat, Montant, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { aujourdhui, formaterDate } from "../lib/format";
import { depuisCentimes, versCentimes } from "../lib/montants";
import type { Versement } from "../lib/types";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";
import { useNotifier } from "../components/Notifications";
import { useEnvoi } from "../lib/useEnvoi";

const MOYENS: Record<string, string> = { virement: "Virement", especes: "Espèces", mobile_money: "Mobile Money", cheque: "Chèque", autre: "Autre" };

export default function Versements() {
  const lecteur = useLectureSeule();
  const notifier = useNotifier();
  const { donnees, erreur, chargement, recharger } = useApi<Versement[]>("/api/versements");
  const [date, setDate] = useState(aujourdhui());
  const [montant, setMontant] = useState("");
  const [moyen, setMoyen] = useState("virement");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");
  const [erreurSaisie, setErreurSaisie] = useState<string | null>(null);

  const { envoi, garder } = useEnvoi();
  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setErreurSaisie(null);
    const c = versCentimes(montant);
    if (c === null || c <= 0n) return setErreurSaisie("Montant invalide.");
    const liberer = garder();
    if (!liberer) return;
    try {
      await api("/api/versements", {
        methode: "POST",
        corps: { payer: "conciergerie", payout_date: date, amount: depuisCentimes(c), payment_method: moyen,
          reference: reference || null, notes: notes || null },
      });
      setMontant("");
      setReference("");
      setNotes("");
      recharger();
      notifier("Versement enregistré");
    } catch (err) {
      setErreurSaisie((err as Error).message);
    } finally {
      liberer();
    }
  };

  return (
    <>
      <PageHeader titre="Versements reçus de la conciergerie" description={lecteur
        ? "Les sommes effectivement reçues de la conciergerie."
        : "Enregistrez chaque somme reçue (à vérifier sur votre relevé). Le solde dû se met à jour."} />
      {!lecteur && <form onSubmit={soumettre} className="carte grille-champs">
        <Champ libelle="Date de réception"><input type="date" value={date} onChange={(e) => setDate(e.target.value)} required /></Champ>
        <Champ libelle="Montant (FCFA)"><input inputMode="numeric" value={montant} onChange={(e) => setMontant(e.target.value)} required /></Champ>
        <Champ libelle="Moyen">
          <select value={moyen} onChange={(e) => setMoyen(e.target.value)}>
            {Object.entries(MOYENS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Champ>
        <Champ libelle="Référence (facultatif)"><input value={reference} onChange={(e) => setReference(e.target.value)} maxLength={80} /></Champ>
        <Champ libelle="Notes"><input value={notes} onChange={(e) => setNotes(e.target.value)} /></Champ>
        <Erreur message={erreurSaisie} />
        <button type="submit" disabled={envoi}>{envoi ? "Enregistrement…" : "Enregistrer le versement"}</button>
      </form>}
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger} vide={donnees?.length === 0 && "Aucun versement reçu à ce jour."}>
        <ul className="lignes carte">
          {donnees?.map((v) => (
            <li key={v.id}>
              <span>{formaterDate(v.payout_date)} · {MOYENS[v.payment_method ?? ""] ?? "—"} {v.reference && `· ${v.reference}`}</span>
              <Montant valeur={v.amount} devise={v.currency} />
            </li>
          ))}
        </ul>
      </Etat>
    </>
  );
}
