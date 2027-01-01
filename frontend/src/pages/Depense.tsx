import { type ChangeEvent, useState } from "react";
import { Link, useParams } from "react-router-dom";

import FormulaireDepense from "../components/FormulaireDepense";
import { Badge, Erreur, Etat, Montant } from "../components/ui";
import { api } from "../lib/api";
import { formaterDate, MOYENS_PAIEMENT, STATUTS_DEPENSE } from "../lib/format";
import type { Depense as D, DocumentJustificatif } from "../lib/types";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";
import { useNotifier } from "../components/Notifications";
import { useEnvoi } from "../lib/useEnvoi";

type Historique = { at: string; action: string; avant: Record<string, unknown> | null; apres: Record<string, unknown> | null };

export default function Depense() {
  const lecteur = useLectureSeule();
  const { id } = useParams();
  const { donnees: d, erreur, chargement, recharger } = useApi<D>(`/api/depenses/${id}`);
  const historique = useApi<Historique[]>(`/api/depenses/${id}/historique`);
  const [edition, setEdition] = useState(false);
  const [motif, setMotif] = useState("");
  const notifier = useNotifier();
  const [erreurAction, setErreurAction] = useState<string | null>(null);

  const actualiser = () => {
    recharger();
    historique.recharger();
  };

  const deposer = async (e: ChangeEvent<HTMLInputElement>) => {
    const fichier = e.target.files?.[0];
    if (!fichier || !d) return;
    setErreurAction(null);
    const formulaire = new FormData();
    formulaire.append("fichier", fichier);
    try {
      const r = await api<{ document: DocumentJustificatif; deja_present: boolean }>("/api/justificatifs", { methode: "POST", formulaire });
      await api(`/api/depenses/${d.id}/justificatifs/${r.document.id}`, { methode: "POST" });
      notifier(r.deja_present ? "Fichier déjà enregistré : il a été rattaché" : "Justificatif ajouté");
      actualiser();
    } catch (err) {
      setErreurAction((err as Error).message);
    }
    e.target.value = "";
  };

  const { envoi, garder } = useEnvoi();
  const annuler = async () => {
    if (!d) return;
    const liberer = garder();
    if (!liberer) return;
    try {
      await api(`/api/depenses/${d.id}/annuler`, { methode: "POST", corps: { motif } });
      setMotif("");
      actualiser();
      notifier("Dépense annulée");
    } catch (err) {
      setErreurAction((err as Error).message);
    } finally {
      liberer();
    }
  };

  return (
    <Etat chargement={chargement} erreur={erreur} onReessayer={recharger}>
      {d && (
        <>
          <p><Link to="/depenses">← Dépenses</Link></p>
          <div className="ligne-titre">
            <h1>{d.label}</h1>
            <Badge ton={d.status === "annule" ? "neutre" : "ok"}>{STATUTS_DEPENSE[d.status]}</Badge>
          </div>
          {d.status === "annule" && <p className="alerte">Annulée : {d.cancel_reason}</p>}

          {edition ? (
            <section className="carte">
              <FormulaireDepense depense={d} onEnregistre={() => { setEdition(false); actualiser(); }} />
              <button className="secondaire" onClick={() => setEdition(false)}>Abandonner</button>
            </section>
          ) : (
            <section className="carte">
              <p className="chiffre-cle"><Montant valeur={d.amount_total} devise={d.currency} /></p>
              <dl className="details">
                <dt>Date</dt><dd>{formaterDate(d.expense_date)}</dd>
                <dt>Paiement</dt><dd>{formaterDate(d.payment_date)} {d.payment_method && `· ${MOYENS_PAIEMENT[d.payment_method]}`}</dd>
                {d.service_period_start && <><dt>Période couverte</dt><dd>{formaterDate(d.service_period_start)} → {formaterDate(d.service_period_end)}</dd></>}
                {d.invoice_number && <><dt>N° de facture</dt><dd>{d.invoice_number}</dd></>}
                {d.statement_id && <><dt>Origine</dt><dd><Link to={`/comptes-rendus/${d.statement_id}`}>Compte rendu de la conciergerie</Link></dd></>}
              </dl>
              {d.comments && <p className="discret">{d.comments}</p>}
              {d.status !== "annule" && !lecteur && <button onClick={() => setEdition(true)}>Modifier</button>}
            </section>
          )}

          <section className="carte">
            <h2>Justificatifs</h2>
            {d.documents.length === 0 && <p className="attention">Aucun justificatif.</p>}
            <ul className="lignes">
              {d.documents.map((doc) => (
                <li key={doc.id}>
                  <a href={`/api/justificatifs/${doc.id}/fichier`} target="_blank" rel="noreferrer">{doc.original_filename}</a>
                  <span className="discret">{Math.ceil(doc.size_bytes / 1024)} Ko</span>
                </li>
              ))}
            </ul>
            {!lecteur && (
              <label className="bouton secondaire">
                Ajouter une photo ou un PDF
                <input type="file" accept="application/pdf,image/jpeg,image/png" onChange={deposer} hidden />
              </label>
            )}
            <Erreur message={erreurAction} />
          </section>

          {d.status !== "annule" && !lecteur && (
            <section className="carte">
              <h2>Annuler cette dépense</h2>
              <p className="discret">Elle restera visible, avec son motif, mais ne comptera plus dans les totaux.</p>
              <input aria-label="Motif d'annulation" placeholder="Motif (obligatoire)" value={motif} onChange={(e) => setMotif(e.target.value)} />
              <button className="danger" disabled={envoi || motif.trim().length < 3} onClick={annuler}>{envoi ? "Annulation…" : "Annuler la dépense"}</button>
            </section>
          )}

          <section className="carte">
            <h2>Historique</h2>
            <ul className="lignes">
              {historique.donnees?.map((h, i) => (
                <li key={i}>
                  <span>{formaterDate(h.at)} · {h.action.replace(/_/g, " ")}</span>
                  {h.apres && h.action !== "depense_creee" && (
                    <small className="discret">{Object.keys(h.apres).map((k) => `${k} : ${String(h.avant?.[k] ?? "—")} → ${String(h.apres?.[k] ?? "—")}`).join(" ; ")}</small>
                  )}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </Etat>
  );
}
