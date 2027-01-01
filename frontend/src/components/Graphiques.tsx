// Graphiques SVG du tableau de bord (méthode « dataviz » : marques fines, une seule échelle, légende pour
// ≥ 2 séries, couleurs de la palette validée daltonisme, texte en couleurs de texte, tableau équivalent).
import { versCentimes, formaterMontant } from "../lib/montants";

const LARGEUR = 640;
const HAUTEUR = 240;
const MARGE = { haut: 16, bas: 40, gauche: 8, droite: 8 };
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const MOIS_AXE = ["jan", "fév", "mar", "avr", "mai", "jun", "jul", "aoû", "sep", "oct", "nov", "déc"];

export function libelleMois(cle: string, avecAnnee = false): string {
  const [a, m] = cle.split("-");
  return `${MOIS_COURTS[Number(m) - 1]}${avecAnnee ? ` ${a}` : ""}`;
}

/** Montant API → nombre de francs, pour le seul calcul des hauteurs de barres (jamais pour un total). */
function francs(valeur: string): number {
  return Number((versCentimes(valeur) ?? 0n) / 100n);
}

function echelle(valeurs: number[]) {
  const max = Math.max(0, ...valeurs);
  const min = Math.min(0, ...valeurs);
  const zone = HAUTEUR - MARGE.haut - MARGE.bas;
  const amplitude = max - min || 1;
  return { y: (v: number) => MARGE.haut + ((max - v) / amplitude) * zone, zero: MARGE.haut + (max / amplitude) * zone };
}

/** Barre à extrémité arrondie (4 px côté données), ancrée sur la ligne de base. */
function barre(x: number, largeur: number, y0: number, y1: number): string {
  const haut = Math.min(y0, y1);
  const h = Math.abs(y1 - y0);
  const r = Math.min(4, h, largeur / 2);
  if (h < 0.5) return "";
  if (y1 <= y0) {
    return `M${x},${y0} V${haut + r} Q${x},${haut} ${x + r},${haut} H${x + largeur - r} Q${x + largeur},${haut} ${x + largeur},${haut + r} V${y0} Z`;
  }
  return `M${x},${y0} V${y1 - r} Q${x},${y1} ${x + r},${y1} H${x + largeur - r} Q${x + largeur},${y1} ${x + largeur},${y1 - r} V${y0} Z`;
}

export type Serie = { cle: string; libelle: string; classe: string };
export type PointMensuel = { mois: string; couverture: string; [cle: string]: string | number | null };

export function BarresMensuelles({ titre, series, donnees, unite = "XOF" }: {
  titre: string;
  series: Serie[];
  donnees: PointMensuel[];
  unite?: "XOF" | "%";
}) {
  const valeur = (p: PointMensuel, s: Serie) => {
    const v = p[s.cle];
    if (v == null) return 0;
    return unite === "%" ? Number(v) : francs(String(v));
  };
  const toutes = donnees.flatMap((p) => series.map((s) => valeur(p, s)));
  const { y, zero } = echelle(unite === "%" ? [...toutes, 100] : toutes);
  const pas = (LARGEUR - MARGE.gauche - MARGE.droite) / Math.max(1, donnees.length);
  const ecart = 2; // 2 px de surface entre barres adjacentes
  const largeurBarre = Math.max(2, (pas * 0.7 - ecart * (series.length - 1)) / series.length);
  const pasEtiquettes = donnees.length > 13 ? 2 : 1; // au-delà, une étiquette sur deux (pas de chevauchement)
  const afficher = (v: string | number | null) =>
    v == null ? "n.d." : unite === "%" ? `${String(v).replace(".", ",")} %` : formaterMontant(String(v));

  return (
    <figure className="graphique" aria-label={titre}>
      <figcaption>
        <strong>{titre}</strong>
        {series.length > 1 && (
          <span className="legende">
            {series.map((s) => <span key={s.cle}><i className={`pastille-graphique ${s.classe}`} aria-hidden="true" />{s.libelle}</span>)}
          </span>
        )}
      </figcaption>
      <svg viewBox={`0 0 ${LARGEUR} ${HAUTEUR}`} role="img" aria-label={`${titre} : voir le tableau ci-dessous`}>
        <line x1={MARGE.gauche} x2={LARGEUR - MARGE.droite} y1={zero} y2={zero} className="axe" />
        {donnees.map((p, i) => {
          const x0 = MARGE.gauche + i * pas + pas * 0.15;
          const incomplet = p.couverture !== "complet";
          return (
            <g key={p.mois} className={incomplet ? "incomplet" : undefined}>
              {series.map((s, j) => {
                const v = valeur(p, s);
                const x = x0 + j * (largeurBarre + ecart);
                return (
                  <path key={s.cle} d={barre(x, largeurBarre, zero, y(v))} className={`${s.classe} ${v < 0 ? "negatif" : ""}`}>
                    <title>{`${libelleMois(p.mois, true)} — ${s.libelle} : ${afficher(p[s.cle])}${incomplet ? " (mois incomplet)" : ""}`}</title>
                  </path>
                );
              })}
              <text x={x0 + (pas * 0.7) / 2} y={HAUTEUR - 10} className="etiquette" textAnchor="middle">
                {i % pasEtiquettes === 0 ? `${MOIS_AXE[Number(p.mois.slice(5)) - 1]}${incomplet ? "*" : ""}` : ""}
              </text>
            </g>
          );
        })}
      </svg>
      <details>
        <summary>Voir le tableau</summary>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Mois</th>{series.map((s) => <th key={s.cle}>{s.libelle}</th>)}</tr></thead>
            <tbody>
              {donnees.map((p) => (
                <tr key={p.mois}>
                  <td>{libelleMois(p.mois, true)}{p.couverture !== "complet" ? " *" : ""}</td>
                  {series.map((s) => <td key={s.cle}>{afficher(p[s.cle])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

export function BarresHorizontales({ titre, donnees }: { titre: string; donnees: { nom: string; montant: string; nature: string }[] }) {
  const max = Math.max(1, ...donnees.map((d) => francs(d.montant)));
  return (
    <figure className="graphique" aria-label={titre}>
      <figcaption><strong>{titre}</strong></figcaption>
      <ul className="barres-h">
        {donnees.map((d) => (
          <li key={d.nom}>
            <span className="barres-h-libelle">{d.nom}{d.nature === "investissement" && <small className="discret"> (investissement)</small>}</span>
            <span className="barres-h-piste">
              <svg viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
                <rect x="0" y="1" height="8" rx="1.5" width={Math.max(0.5, (francs(d.montant) / max) * 100)} className="serie-1" />
              </svg>
            </span>
            <span className="montant">{formaterMontant(d.montant)}</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}
