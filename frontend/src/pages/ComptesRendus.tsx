import { Link } from "react-router-dom";

import { Badge, Etat, Montant, PageHeader } from "../components/ui";
import { formaterDate } from "../lib/format";
import type { CompteRendu } from "../lib/types";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";

export default function ComptesRendus() {
  const lecteur = useLectureSeule();
  const { donnees, erreur, chargement, recharger } = useApi<CompteRendu[]>("/api/comptes-rendus");

  return (
    <>
      <PageHeader titre="Comptes rendus" description="Montants déclarés par la conciergerie et recalculés par l'application."
        actions={!lecteur && <Link to="/comptes-rendus/nouveau" className="bouton">+ Saisir</Link>} />
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger} vide={donnees?.length === 0 && "Aucun compte rendu."}>
        <ul className="liste">
          {[...(donnees ?? [])].reverse().map((c) => (
            <li key={c.id}>
              <Link to={`/comptes-rendus/${c.id}`} className="carte lien-carte">
                <div className="ligne-titre">
                  <strong>N°{c.number}</strong>
                  <span className="discret">{formaterDate(c.period_start)} → {formaterDate(c.period_end)}</span>
                </div>
                <dl className="details">
                  <dt>Chiffre d'affaires</dt><dd><Montant valeur={c.chiffre_affaires} /></dd>
                  <dt>Part propriétaire annoncée</dt><dd><Montant valeur={c.declare.owner_amount ?? c.part_proprietaire_theorique} /></dd>
                  <dt>Séjours / nuits</dt><dd>{c.sejours} / {c.nuits}</dd>
                </dl>
                {c.ecarts.length > 0
                  ? <Badge ton="alerte">{c.ecarts.length} écart(s) à vérifier</Badge>
                  : <Badge ton="ok">Calculs cohérents</Badge>}
                {c.justificatifs_manquants > 0 && <Badge ton="attention">{c.justificatifs_manquants} sans justificatif</Badge>}
              </Link>
            </li>
          ))}
        </ul>
      </Etat>
    </>
  );
}
