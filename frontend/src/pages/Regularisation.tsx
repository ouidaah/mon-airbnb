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
  reste_avant: string;
  loyer_du: string;
  a_payer: string;
  loyer: string;
  reste: string;
  apres_loyer: string;
  commission_prise: string;
  commission_recalculee: string;
  ecart: string;
};
type Regularisation = {
  applicable: boolean;
  lignes: Ligne[];
  totaux: Record<string, string>;
  reste_a_reporter: string;
  loyer_hors_periodes: string;
  methode: string;
};

/** Part du loyer à rembourser déjà couverte (0 à 100). */
const pourcentage = (paye: string, du: string) => (Number(du) > 0 ? Math.min(100, Math.round((Number(paye) / Number(du)) * 100)) : 100);

function Avancement({ paye, du, libelle }: { paye: string; du: string; libelle: string }) {
  const p = pourcentage(paye, du);
  return (
    <div className="avancement" role="img" aria-label={`${libelle} : ${p} %`}>
      <span className={`avancement-barre${p < 100 ? " partiel" : ""}`} style={{ width: `${p}%` }} />
      <span className="avancement-texte" aria-hidden="true">{p} % remboursé</span>
    </div>
  );
}

export default function Regularisation() {
  const { donnees: r, erreur, chargement, recharger } = useApi<Regularisation>("/api/conciergerie/regularisation");
  return (
    <>
      <p><Link to="/argent">← Argent</Link></p>
      <h1>Régularisation de la commission</h1>
      <p className="discret">
        Le loyer et les charges locatives sont des charges de l'appartement (article 5 du contrat). Ils se comptent en
        mois entiers, dus le 5 de chaque mois, sans prorata : les entrées les remboursent en premier, le manque est
        reporté au compte rendu suivant, et la commission de 20 % ne porte que sur ce qui reste. Ce calcul sert de base
        de discussion : ce n'est pas un avis juridique.
      </p>
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger}
        vide={r?.applicable === false && "Le contrat ne prévoit pas la déduction du loyer (voir Contrat de conciergerie)."}>
        {r && (
          <>
            <section className="carte carte-forte" aria-label="Montant à régulariser">
              <h2>Commission prise en trop</h2>
              <p className="chiffre-cle"><Montant valeur={r.totaux.ecart} /></p>
              <Avancement paye={r.totaux.loyer} du={r.totaux.loyer_du} libelle="Loyer remboursé depuis le début" />
              <dl className="details">
                <dt>Commission prise (comptes rendus)</dt><dd><Montant valeur={r.totaux.commission_prise} /></dd>
                <dt>Commission après remboursement du loyer</dt><dd><Montant valeur={r.totaux.commission_recalculee} /></dd>
                <dt>Loyer et charges échus</dt><dd><Montant valeur={r.totaux.loyer_du} /></dd>
                <dt>Loyer remboursé par les entrées</dt><dd><Montant valeur={r.totaux.loyer} /></dd>
                <dt>Loyer resté à rembourser (reporté au compte rendu suivant)</dt>
                <dd><strong><Montant valeur={r.reste_a_reporter} /></strong></dd>
              </dl>
              <p className="discret">{r.methode}</p>
              <BoutonsPdf url="/api/conciergerie/corrections.pdf" nom="comptes-rendus-corrections.pdf"
                libelle="PDF de tous les comptes rendus" />
              <p className="discret">
                Loyer échu mais pas encore rattaché à un compte rendu : <Montant valeur={r.loyer_hors_periodes} />.
              </p>
            </section>
            <ul className="liste">
              {r.lignes.map((l) => (
                <li key={l.numero} className="carte">
                  <div className="ligne-titre">
                    <Link to={`/comptes-rendus/${l.statement_id}`}><strong>Compte rendu n°{l.numero}</strong></Link>
                    <span className="discret">{formaterDate(l.periode_debut)} → {formaterDate(l.periode_fin)}</span>
                  </div>
                  <Avancement paye={l.loyer} du={l.a_payer} libelle={`Loyer remboursé au compte rendu n°${l.numero}`} />
                  <dl className="details">
                    <dt>Reste du compte rendu précédent</dt><dd><Montant valeur={l.reste_avant} /></dd>
                    <dt>+ Loyer et charges échus</dt><dd><Montant valeur={l.loyer_du} /></dd>
                    <dt>= Loyer à rembourser</dt><dd><strong><Montant valeur={l.a_payer} /></strong></dd>
                    <dt>Argent disponible (bénéfice déclaré)</dt><dd><Montant valeur={l.benefice} /></dd>
                    <dt>Loyer remboursé par les entrées</dt><dd>− <Montant valeur={l.loyer} /></dd>
                    <dt>Reste à reporter au compte rendu suivant</dt><dd><strong><Montant valeur={l.reste} /></strong></dd>
                    <dt>Bénéfice après loyer</dt><dd><strong><Montant valeur={l.apres_loyer} /></strong></dd>
                    <dt>Commission prise → recalculée</dt><dd><Montant valeur={l.commission_prise} /> → <Montant valeur={l.commission_recalculee} /></dd>
                  </dl>
                  {Number(l.reste) > 0 && <Badge ton="attention">Loyer non remboursé en totalité : reporté</Badge>}
                  {l.apres_loyer.startsWith("-") && <Badge ton="attention">Bénéfice négatif sur la période</Badge>}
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
