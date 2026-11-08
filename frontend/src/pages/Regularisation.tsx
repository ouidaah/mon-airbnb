import { Link } from "react-router-dom";

import BoutonsPdf from "../components/BoutonsPdf";
import { Badge, Etat, Montant } from "../components/ui";
import { formaterDate } from "../lib/format";
import { useApi } from "../lib/useApi";

type Ligne = {
  numero: number;
  statement_id: number;
  periode_debut: string;
  periode_fin: string;
  benefice: string;
  loyer: string;
  apres_loyer: string;
  commission_prise: string;
  commission_recalculee: string;
  ecart: string;
};
type Regularisation = {
  applicable: boolean;
  lignes: Ligne[];
  totaux: Record<string, string>;
  loyer_hors_periodes: string;
  methode: string;
};

export default function Regularisation() {
  const { donnees: r, erreur, chargement, recharger } = useApi<Regularisation>("/api/conciergerie/regularisation");
  return (
    <>
      <p><Link to="/argent">← Argent</Link></p>
      <h1>Régularisation de la commission</h1>
      <p className="discret">
        Le loyer et les charges locatives sont des charges de l'appartement (article 5 du contrat). Déduits du bénéfice
        de chaque compte rendu, ils réduisent la commission de 20 %. Ce calcul sert de base de discussion : ce n'est pas
        un avis juridique.
      </p>
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger}
        vide={r?.applicable === false && "Le contrat ne prévoit pas la déduction du loyer (voir Contrat de conciergerie)."}>
        {r && (
          <>
            <section className="carte carte-forte" aria-label="Montant à régulariser">
              <h2>Commission prise en trop</h2>
              <p className="chiffre-cle"><Montant valeur={r.totaux.ecart} /></p>
              <dl className="details">
                <dt>Commission prise (comptes rendus)</dt><dd><Montant valeur={r.totaux.commission_prise} /></dd>
                <dt>Commission loyer déduit</dt><dd><Montant valeur={r.totaux.commission_recalculee} /></dd>
                <dt>Loyer et charges imputés</dt><dd><Montant valeur={r.totaux.loyer} /></dd>
              </dl>
              <p className="discret">{r.methode}</p>
              <BoutonsPdf url="/api/conciergerie/corrections.pdf" nom="comptes-rendus-corrections.pdf"
                libelle="PDF de tous les comptes rendus" />
              <p className="discret">
                Variante avec report des déficits (non prévue au contrat) : <Montant valeur={r.totaux.ecart_avec_report} />.
                Loyer tombant hors des périodes des comptes rendus, non imputé : <Montant valeur={r.loyer_hors_periodes} />.
              </p>
            </section>
            <ul className="liste">
              {r.lignes.map((l) => (
                <li key={l.numero} className="carte">
                  <div className="ligne-titre">
                    <Link to={`/comptes-rendus/${l.statement_id}`}><strong>Compte rendu n°{l.numero}</strong></Link>
                    <span className="discret">{formaterDate(l.periode_debut)} → {formaterDate(l.periode_fin)}</span>
                  </div>
                  <dl className="details">
                    <dt>Bénéfice déclaré</dt><dd><Montant valeur={l.benefice} /></dd>
                    <dt>Loyer et charges de la période</dt><dd>− <Montant valeur={l.loyer} /></dd>
                    <dt>Bénéfice après loyer</dt><dd><strong><Montant valeur={l.apres_loyer} /></strong></dd>
                    <dt>Commission prise → recalculée</dt><dd><Montant valeur={l.commission_prise} /> → <Montant valeur={l.commission_recalculee} /></dd>
                  </dl>
                  {l.apres_loyer.startsWith("-") && <Badge ton="attention">Période déficitaire après loyer</Badge>}
                  <p>Écart : <strong><Montant valeur={l.ecart} /></strong></p>
                  <BoutonsPdf url={`/api/comptes-rendus/${l.statement_id}/correction.pdf`}
                    nom={`compte-rendu-${l.numero}-correction.pdf`} libelle={`PDF du n°${l.numero}`} />
                </li>
              ))}
            </ul>
            <p><Link to="/anomalies">Inclure ce point dans un message à la conciergerie →</Link></p>
          </>
        )}
      </Etat>
    </>
  );
}
