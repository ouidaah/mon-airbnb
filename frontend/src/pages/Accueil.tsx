import { Link } from "react-router-dom";

import { Badge, Etat, Fiabilite, Montant } from "../components/ui";
import WidgetEcarts from "../components/WidgetEcarts";
import { A_VERIFIER } from "./Rapprochement";
import { formaterDate } from "../lib/format";
import type { CompteRendu, Solde } from "../lib/types";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";

export default function Accueil() {
  const lecteur = useLectureSeule();
  const solde = useApi<Solde>("/api/conciergerie/solde");
  const comptes = useApi<CompteRendu[]>("/api/comptes-rendus");
  const sansPiece = useApi<{ nombre: number }>("/api/depenses?sans_justificatif=true&limite=1");
  const controle = useApi<{ imports: number; synthese: Record<string, { libelle: string; nombre: number }> }>(
    "/api/rapprochement/airbnb");
  const points = useApi<{ gravite: string }[]>("/api/anomalies");
  const importants = points.donnees?.filter((a) => a.gravite === "important").length ?? 0;
  const aVerifier = Object.entries(controle.donnees?.synthese ?? {}).filter(([cle]) => A_VERIFIER.includes(cle));
  const s = solde.donnees;
  const dernier = comptes.donnees?.at(-1);
  const avecEcarts = comptes.donnees?.filter((c) => c.ecarts.length > 0).length ?? 0;

  return (
    <>
      <h1>Accueil</h1>
      <Etat chargement={solde.chargement} erreur={solde.erreur} onReessayer={solde.recharger}
        vide={s?.nombre_comptes_rendus === 0 && "Aucun compte rendu saisi. Commencez par saisir ou reprendre les comptes rendus de la conciergerie."}>
        {s && (
          <section className="carte carte-forte" aria-label="Solde dû par la conciergerie">
            <div className="ligne-titre">
              <h2>Solde dû par la conciergerie</h2>
              <Fiabilite type="declare" />
            </div>
            <p className="chiffre-cle"><Montant valeur={s.solde_du_declare} /></p>
            <dl className="details">
              <dt>Parts annoncées ({s.nombre_comptes_rendus} comptes rendus)</dt>
              <dd><Montant valeur={s.parts_declarees} /></dd>
              <dt>Versements reçus</dt>
              <dd><Montant valeur={s.versements_recus} /></dd>
              {s.regularisation_commission && (
                <>
                  <dt>Commission à régulariser (loyer déduit)</dt>
                  <dd>+ <Montant valeur={s.regularisation_commission} /></dd>
                  <dt><strong>Solde dû après régularisation</strong></dt>
                  <dd><strong><Montant valeur={s.solde_du_regularise} /></strong></dd>
                </>
              )}
              {s.plus_ancienne_part_non_versee && (
                <>
                  <dt>Part non versée la plus ancienne</dt>
                  <dd>période close le {formaterDate(s.plus_ancienne_part_non_versee)}</dd>
                </>
              )}
            </dl>
            <p className="discret">
              Calculé à partir des parts annoncées dans chaque compte rendu, moins les versements enregistrés.{" "}
              <Link to="/versements">{lecteur ? "Versements reçus" : "Enregistrer un versement reçu"}</Link>
              {s.regularisation_commission && <> · <Link to="/regularisation">Détail de la régularisation</Link></>}
            </p>
          </section>
        )}
      </Etat>

      {s && comptes.donnees && comptes.donnees.length > 0 && <WidgetEcarts comptes={comptes.donnees} solde={s} />}

      <Link to="/anomalies" className="carte lien-carte carte-alerte" aria-label="Points à vérifier">
        <div className="ligne-titre">
          <h2>Points à vérifier</h2>
          <span className="chiffre-cle">{points.donnees?.length ?? "…"}</span>
        </div>
        {importants > 0 && <Badge ton="alerte">{importants} important(s)</Badge>}
        <p className="discret">Comptes rendus, Airbnb, calendrier, justificatifs, retards : tout au même endroit, avec un message prêt pour la conciergerie.</p>
      </Link>

      <section className="grille">
        <Link to="/comptes-rendus" className="carte lien-carte">
          <h2>Comptes rendus</h2>
          {dernier ? (
            <p>Dernier : n°{dernier.number}, période close le {formaterDate(dernier.period_end)}</p>
          ) : <p className="discret">Aucun</p>}
          {avecEcarts > 0 && <Badge ton="alerte">{avecEcarts} avec écarts à vérifier</Badge>}
        </Link>
        <Link to="/rapprochement" className="carte lien-carte">
          <h2>Contrôle Airbnb</h2>
          {controle.donnees?.imports === 0 && <p className="discret">Aucun export Airbnb importé.</p>}
          {controle.donnees && controle.donnees.imports > 0 && aVerifier.length === 0 && <Badge ton="ok">Tout concorde</Badge>}
          {aVerifier.map(([cle, s]) => <Badge key={cle} ton="alerte">{s.nombre} · {s.libelle}</Badge>)}
        </Link>
        <Link to="/depenses?sans_justificatif=true" className="carte lien-carte">
          <h2>Justificatifs</h2>
          <p>{sansPiece.donnees?.nombre ?? "…"} dépense(s) sans justificatif</p>
        </Link>
      </section>
    </>
  );
}
