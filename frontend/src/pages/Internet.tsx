import { useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Erreur, Etat, Montant } from "../components/ui";
import { api } from "../lib/api";
import { formaterDate } from "../lib/format";
import { useApi } from "../lib/useApi";

type Recharge = { id: number; jour: string; compte: string; montant: string; jusqu_au: string; paye_en_ligne: boolean };
type Coupure = { du: string; au: string | null; jours: number; en_cours: boolean };
type LigneCr = {
  numero: number;
  statement_id: number;
  debut: string;
  fin: string;
  declare: string;
  rechargements: string[];
  cumul_declare: string;
  cumul_recharge: string;
  ecart_cumule: string;
};
type Suivi = {
  recharges: Recharge[];
  coupures: Coupure[];
  comptes_rendus: LigneCr[];
  totaux: { declare: string; recharge_periode: string; nombre_periode: number };
  depassement: LigneCr | null;
  tolerance_jours: number;
  dernier_releve: { date: string; statut: string; message: string } | null;
};

export default function Internet() {
  const { donnees: s, erreur, chargement, recharger } = useApi<Suivi>("/api/internet");
  const [enCours, setEnCours] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [erreurReleve, setErreurReleve] = useState<string | null>(null);

  const relever = async () => {
    setEnCours(true);
    setMessage(null);
    setErreurReleve(null);
    try {
      const b = await api<{ nouveaux: number; total: number }>("/api/internet/releve", { methode: "POST" });
      setMessage(`${b.nouveaux} nouveau(x) rechargement(s), ${b.total} au total.`);
      recharger();
    } catch (e) {
      setErreurReleve((e as Error).message);
    } finally {
      setEnCours(false);
    }
  };

  return (
    <>
      <p><Link to="/parametres">← Plus</Link></p>
      <h1>Internet (Isocel)</h1>
      <p className="discret">
        Rechargements confirmés par Isocel dans votre messagerie, relevés chaque matin en lecture seule (aucun message
        n'est modifié). Un e-mail prouve qu'un rechargement a eu lieu, pas qui l'a payé.
      </p>
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger}>
        {s && (
          <>
            <section className="carte carte-forte" aria-label="Contrôle des comptes rendus">
              <h2>Déclaré et rechargé</h2>
              <dl className="details">
                <dt>Internet déclaré (comptes rendus)</dt><dd><Montant valeur={s.totaux.declare} /></dd>
                <dt>Rechargé sur les mêmes périodes</dt>
                <dd><Montant valeur={s.totaux.recharge_periode} /> ({s.totaux.nombre_periode} rechargements)</dd>
              </dl>
              {s.recharges.length === 0 ? <p className="discret">Aucun rechargement relevé pour l'instant.</p>
                : s.depassement
                  ? <p><Badge ton="attention">À vérifier</Badge> Jusqu'au compte rendu n°{s.depassement.numero},{" "}
                      <Montant valeur={s.depassement.ecart_cumule} /> déclarés de plus que les rechargements constatés.</p>
                  : <p><Badge ton="ok">Concordant</Badge> Le montant déclaré ne dépasse pas les rechargements constatés
                      (comparaison cumulée, tolérance de {s.tolerance_jours} jours).</p>}
              <p className="discret">
                Dernier relevé : {s.dernier_releve ? <>{formaterDate(s.dernier_releve.date)} — {s.dernier_releve.message}</> : "jamais"}
              </p>
              <button onClick={relever} disabled={enCours}>{enCours ? "Relevé en cours…" : "Relever maintenant"}</button>
              {message && <p role="status">{message}</p>}
              <Erreur message={erreurReleve} />
            </section>

            <h2>Par compte rendu</h2>
            <ul className="liste">
              {s.comptes_rendus.map((c) => (
                <li key={c.numero} className="carte">
                  <div className="ligne-titre">
                    <Link to={`/comptes-rendus/${c.statement_id}`}><strong>Compte rendu n°{c.numero}</strong></Link>
                    <span className="discret">{formaterDate(c.debut)} → {formaterDate(c.fin)}</span>
                  </div>
                  <dl className="details">
                    <dt>Déclaré</dt><dd><Montant valeur={c.declare} /></dd>
                    <dt>Rechargements dans la période</dt>
                    <dd>{c.rechargements.length ? c.rechargements.map(formaterDate).join(", ") : "aucun"}</dd>
                  </dl>
                </li>
              ))}
            </ul>

            <h2>Coupures</h2>
            {s.coupures.length === 0 ? <p className="discret">Aucune.</p> : (
              <ul className="lignes carte">
                {s.coupures.map((c) => (
                  <li key={c.du}>
                    <span>{c.en_cours ? `Depuis le ${formaterDate(c.du)}` : `${formaterDate(c.du)} → ${formaterDate(c.au)}`}</span>
                    <span>{c.en_cours ? <Badge ton="alerte">en cours</Badge> : `${c.jours} jour(s)`}</span>
                  </li>
                ))}
              </ul>
            )}

            <h2>Rechargements</h2>
            <ul className="lignes carte">
              {[...s.recharges].reverse().map((r) => (
                <li key={r.id}>
                  <span>{formaterDate(r.jour)} {r.paye_en_ligne && <Badge>payé en ligne</Badge>}</span>
                  <span><Montant valeur={r.montant} /> <span className="discret">jusqu'au {formaterDate(r.jusqu_au)}</span></span>
                </li>
              ))}
            </ul>
            <p><a href="/api/exports/internet/xlsx">Exporter (Excel)</a></p>
          </>
        )}
      </Etat>
    </>
  );
}
