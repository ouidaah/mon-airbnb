import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import FormulaireDepense from "../components/FormulaireDepense";
import { Badge, Etat, Montant } from "../components/ui";
import { formaterDate, STATUTS_DEPENSE } from "../lib/format";
import type { Categorie, Depense } from "../lib/types";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";

type Liste = { depenses: Depense[]; total_par_devise: Record<string, string>; nombre: number };
const PAGE = 100; // dépenses par page ; le nombre et les totaux portent sur toutes les dépenses filtrées

export default function Depenses() {
  const lecteur = useLectureSeule();
  const [parametres, setParametres] = useSearchParams();
  // Arrivée par le bouton « + » (?nouvelle=1) : formulaire ouvert d'emblée (sauf en lecture seule)
  const [creation, setCreation] = useState(() => parametres.get("nouvelle") === "1" && !lecteur);
  useEffect(() => {
    if (parametres.has("nouvelle")) {
      if (!lecteur) setCreation(true); // aussi quand on est déjà sur cet écran
      const p = new URLSearchParams(parametres);
      p.delete("nouvelle");
      setParametres(p, { replace: true });
    }
  }, [parametres, setParametres, lecteur]);
  const { donnees, erreur, chargement, recharger } = useApi<Liste>(`/api/depenses?${parametres.toString()}&limite=${PAGE}`);
  const [suite, setSuite] = useState<Depense[]>([]);
  const [chargeSuite, setChargeSuite] = useState(false);
  useEffect(() => setSuite([]), [donnees]); // nouveau filtre ou rechargement : on repart de la première page
  const affichees = [...(donnees?.depenses ?? []), ...suite];
  const afficherPlus = async () => {
    setChargeSuite(true);
    try {
      const page = await api<Liste>(`/api/depenses?${parametres.toString()}&limite=${PAGE}&decalage=${affichees.length}`);
      setSuite((s) => [...s, ...page.depenses]);
    } finally {
      setChargeSuite(false);
    }
  };
  const categories = useApi<Categorie[]>("/api/categories");
  const nomCategorie = (id: number) => categories.donnees?.find((c) => c.id === id)?.name ?? "";

  const filtrer = (cle: string, valeur: string) => {
    const p = new URLSearchParams(parametres);
    if (valeur) p.set(cle, valeur);
    else p.delete(cle);
    setParametres(p);
  };

  return (
    <>
      <div className="ligne-titre">
        <h1>Dépenses</h1>
        {!lecteur && <button onClick={() => setCreation(!creation)}>{creation ? "Fermer" : "+ Nouvelle"}</button>}
      </div>
      {creation && (
        <section className="carte">
          <FormulaireDepense onEnregistre={() => { setCreation(false); recharger(); }} />
        </section>
      )}

      <div className="filtres">
        <select aria-label="Statut" value={parametres.get("statut") ?? ""} onChange={(e) => filtrer("statut", e.target.value)}>
          <option value="">Tous les statuts</option>
          {Object.entries(STATUTS_DEPENSE).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select aria-label="Catégorie" value={parametres.get("categorie_id") ?? ""} onChange={(e) => filtrer("categorie_id", e.target.value)}>
          <option value="">Toutes les catégories</option>
          {categories.donnees?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <label className="case">
          <input type="checkbox" checked={parametres.get("sans_justificatif") === "true"}
            onChange={(e) => filtrer("sans_justificatif", e.target.checked ? "true" : "")} />
          Sans justificatif
        </label>
      </div>

      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger} vide={donnees?.nombre === 0 && "Aucune dépense pour ces critères."}>
        {donnees && (
          <>
            <p>
              {donnees.nombre} dépense(s) — total hors annulées :{" "}
              {Object.entries(donnees.total_par_devise).map(([d, m]) => <strong key={d}><Montant valeur={m} devise={d} /> </strong>)}
            </p>
            <ul className="liste">
              {affichees.map((d) => (
                <li key={d.id}>
                  <Link to={`/depenses/${d.id}`} className={`carte lien-carte ${d.status === "annule" ? "annulee" : ""}`}>
                    <div className="ligne-titre">
                      <strong>{d.label}</strong>
                      <Montant valeur={d.is_credit_note ? `-${d.amount_total}` : d.amount_total} devise={d.currency} />
                    </div>
                    <span className="discret">{formaterDate(d.expense_date)} · {nomCategorie(d.category_id)}</span>{" "}
                    <Badge ton={d.status === "annule" ? "neutre" : d.status === "a_verifier" ? "attention" : "ok"}>{STATUTS_DEPENSE[d.status]}</Badge>
                    {d.documents.length === 0 && d.status !== "annule" && <Badge ton="attention">Sans justificatif</Badge>}
                    {d.statement_id && <Badge>Compte rendu</Badge>}
                  </Link>
                </li>
              ))}
            </ul>
            {affichees.length < donnees.nombre && (
              <p>
                <button className="secondaire" onClick={afficherPlus} disabled={chargeSuite}>
                  {chargeSuite ? "Chargement…" : `Afficher plus (${affichees.length} sur ${donnees.nombre})`}
                </button>
              </p>
            )}
          </>
        )}
      </Etat>
    </>
  );
}
