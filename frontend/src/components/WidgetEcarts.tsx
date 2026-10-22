import { Link } from "react-router-dom";

import { depuisCentimes, versCentimes } from "../lib/montants";
import type { CompteRendu, Solde } from "../lib/types";
import { Badge, Montant } from "./ui";

// Écarts portant sur des lignes récapitulatives : ils ne modifient pas les parts dues au propriétaire.
const LIGNES_RECAPITULATIVES = new Set(["Chiffre d'affaires cumulé", "Bénéfice cumulé", "Reste à amortir"]);

/**
 * Synthèse des écarts. On n'additionne pas des écarts de natures différentes (une erreur de cumul n'est pas
 * de l'argent) : seul l'impact sur les parts dues est totalisé.
 */
export default function WidgetEcarts({ comptes, solde }: { comptes: CompteRendu[]; solde: Solde }) {
  const impact = (versCentimes(solde.parts_declarees) ?? 0n) - (versCentimes(solde.parts_recalculees) ?? 0n);
  const ecarts = comptes.flatMap((c) => c.ecarts.map((e) => ({ ...e, cr: c })));
  const financiers = ecarts.filter((e) => !LIGNES_RECAPITULATIVES.has(e.libelle));
  const recapitulatifs = ecarts.filter((e) => LIGNES_RECAPITULATIVES.has(e.libelle));
  const nbComptes = new Set(ecarts.map((e) => e.cr.id)).size;
  const sens = impact > 0n ? "en votre faveur" : impact < 0n ? "en votre défaveur" : "";

  return (
    <section className="carte" aria-label="Écarts dans les comptes rendus">
      <h2>Écarts dans les comptes rendus</h2>
      <dl className="details">
        <dt>Impact sur ce qui vous est dû</dt>
        <dd><strong><Montant valeur={depuisCentimes(impact)} /></strong> {sens && <small className="discret">{sens}</small>}</dd>
        <dt>Erreurs de calcul relevées</dt>
        <dd>{ecarts.length === 0 ? "aucune" : `${ecarts.length} dans ${nbComptes} compte(s) rendu(s)`}</dd>
      </dl>
      <p className="discret">
        L'impact compare les parts annoncées par la conciergerie aux parts recalculées
        {impact !== 0n && impact > -100n * 100n && impact < 100n * 100n && " ; un écart de quelques francs vient de l'arrondi de la commission"}.
        {recapitulatifs.length > 0 && " Les erreurs dans les lignes cumulées ne changent pas vos parts, mais faussent la présentation : à faire corriger."}
      </p>
      {ecarts.length > 0 && (
        <ul className="lignes">
          {[...financiers, ...recapitulatifs].map((e) => (
            <li key={`${e.cr.id}-${e.libelle}`}>
              <Link to={`/comptes-rendus/${e.cr.id}`}>N°{e.cr.number} · {e.libelle}</Link>
              <span>
                <Montant valeur={e.ecart} />{" "}
                {LIGNES_RECAPITULATIVES.has(e.libelle) ? <Badge>présentation</Badge> : <Badge ton="alerte">montant dû</Badge>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
