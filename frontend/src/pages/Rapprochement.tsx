import { useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Etat, Montant, PageHeader } from "../components/ui";
import { formaterDate } from "../lib/format";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";

type Ligne = {
  statut: string;
  libelle: string;
  code: string | null;
  voyageur: string | null;
  source_declaree: string;
  declare_du: string;
  declare_au: string;
  airbnb_du: string | null;
  airbnb_au: string | null;
  airbnb_revenu: string | null;
  airbnb_devise: string | null;
  airbnb_equivalent_xof: string | null;
  declare_xof: string | null;
  ecart_xof: string | null;
  taux_implicite: string | null;
};
type Synthese = { libelle: string; nombre: number; ecart_xof: string; airbnb_equivalent_xof: string };
type Rapprochement = { parite: string; imports: number; synthese: Record<string, Synthese>; lignes: Ligne[] };

export const A_VERIFIER = ["ecart_montant", "dates_differentes", "non_declare", "absent_airbnb"];
const TON: Record<string, "ok" | "attention" | "alerte" | "neutre"> = {
  concordant: "ok", ecart_change: "ok", ecart_montant: "alerte", dates_differentes: "alerte",
  non_declare: "attention", absent_airbnb: "alerte",
};

export default function Rapprochement() {
  const lecteur = useLectureSeule();
  const { donnees: r, erreur, chargement, recharger } = useApi<Rapprochement>("/api/rapprochement/airbnb");
  const [tout, setTout] = useState(false);
  const lignes = r?.lignes.filter((l) => tout || A_VERIFIER.includes(l.statut)) ?? [];

  return (
    <>
      <PageHeader titre="Contrôle Airbnb" description={
        `Séjour par séjour : ce que dit Airbnb (export importé) et ce que déclare la conciergerie. Conversion de contrôle à la parité fixe (${r?.parite ?? "1 € = 655,957 FCFA"}). Ce sont des points à vérifier, pas des conclusions.`
      } />
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger}
        vide={r?.imports === 0 && "Aucun export Airbnb importé pour l'instant."}>
        {r && (
          <>
            <section className="grille-tuiles" aria-label="Synthèse du contrôle">
              {Object.entries(r.synthese).map(([cle, s]) => (
                <div key={cle} className="tuile">
                  <span className="tuile-libelle">{s.libelle}</span>
                  <strong className="tuile-valeur">{s.nombre} séjour(s)</strong>
                  {cle === "non_declare"
                    ? <span>≈ <Montant valeur={s.airbnb_equivalent_xof} /> selon Airbnb</span>
                    : s.ecart_xof !== "0" && <span>écart <Montant valeur={s.ecart_xof} /></span>}
                  <Badge ton={TON[cle]}>{A_VERIFIER.includes(cle) ? "À vérifier" : "OK"}</Badge>
                </div>
              ))}
            </section>
            <label className="case"><input type="checkbox" checked={tout} onChange={(e) => setTout(e.target.checked)} /> Afficher aussi les séjours concordants</label>
            {lignes.length === 0 && <p className="vide">Rien à vérifier.</p>}
            <ul className="liste">
              {lignes.map((l) => (
                <li key={`${l.code}-${l.declare_du}`} className="carte">
                  <div className="ligne-titre">
                    <strong>{l.voyageur ?? "Séjour"} {l.code && <small className="discret">{l.code}</small>}</strong>
                    <Badge ton={TON[l.statut]}>{l.libelle}</Badge>
                  </div>
                  <dl className="details details-empilees">
                    {l.airbnb_du && <><dt>Airbnb</dt><dd>{formaterDate(l.airbnb_du)} → {formaterDate(l.airbnb_au)} · <Montant valeur={l.airbnb_revenu} devise={l.airbnb_devise ?? "EUR"} /> ≈ <Montant valeur={l.airbnb_equivalent_xof} /></dd></>}
                    <dt>Déclaré par la conciergerie</dt>
                    <dd>{l.declare_xof ? <>{formaterDate(l.declare_du)} → {formaterDate(l.declare_au)} · <Montant valeur={l.declare_xof} /></> : "pas encore déclaré"}</dd>
                    {l.ecart_xof && <><dt>Écart</dt><dd><strong><Montant valeur={l.ecart_xof} /></strong>{l.taux_implicite && <small className="discret"> · {l.taux_implicite.replace(".", ",")} FCFA/€</small>}</dd></>}
                  </dl>
                </li>
              ))}
            </ul>
          </>
        )}
      </Etat>
      {!lecteur && <p><Link to="/imports">Importer un nouvel export Airbnb →</Link></p>}
    </>
  );
}
