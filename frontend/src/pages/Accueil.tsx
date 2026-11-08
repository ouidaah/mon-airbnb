import { Link } from "react-router-dom";

import { Etat, Fiabilite, Montant, Squelette } from "../components/ui";
import WidgetEcarts from "../components/WidgetEcarts";
import { formaterDate } from "../lib/format";
import type { CompteRendu, Solde } from "../lib/types";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";

// « Aujourd'hui » : d'abord ce qu'il y a à faire, chaque point avec son action ; ensuite la situation financière.

type Point = {
  id: number; regle: string; gravite: "important" | "a_verifier" | "info"; titre: string; message: string;
  statement_id: number | null; expense_id: number | null;
};
type Action = { cle: string; titre: string; detail: string; vers: string; bouton: string; gravite: Point["gravite"] };

const MAXIMUM = 3;
const ACTIONS: Record<string, { vers: string; bouton: string; boutonLecteur?: string }> = {
  retard: { vers: "/comptes-rendus/nouveau", bouton: "Saisir le compte rendu", boutonLecteur: "Voir les comptes rendus" },
  solde: { vers: "/versements", bouton: "Enregistrer un versement", boutonLecteur: "Voir les versements" },
  commission_loyer: { vers: "/regularisation", bouton: "Voir le calcul" },
  justificatifs: { vers: "/depenses?sans_justificatif=true", bouton: "Voir les dépenses" },
  airbnb: { vers: "/rapprochement", bouton: "Voir le contrôle Airbnb" },
  calendrier: { vers: "/reservations", bouton: "Voir le calendrier" },
  presence: { vers: "/presence", bouton: "Voir la présence" },
  internet: { vers: "/internet", bouton: "Voir les rechargements" },
};

/** Points ouverts → actions : un point par règle (les justificatifs de chaque compte rendu n'en font qu'un). */
export function actionsDuJour(points: Point[], lecteur: boolean): Action[] {
  const vues = new Map<string, Action>();
  for (const p of points) {
    if (p.gravite === "info") continue;
    const regroupe = p.regle === "justificatifs";
    const cle = regroupe ? p.regle : `${p.regle}:${p.id}`;
    const existante = vues.get(cle);
    if (existante) {
      const n = Number(existante.titre.match(/^\d+/)?.[0] ?? 1) + 1;
      existante.titre = `${n} comptes rendus sans factures jointes`;
      continue;
    }
    const regle = ACTIONS[p.regle];
    const vers = regle?.vers === "/comptes-rendus/nouveau" && lecteur ? "/comptes-rendus"
      : regle?.vers ?? (p.statement_id ? `/comptes-rendus/${p.statement_id}` : p.expense_id ? `/depenses/${p.expense_id}` : "/anomalies");
    vues.set(cle, {
      cle, titre: regroupe ? "1 compte rendu sans factures jointes" : p.titre, detail: p.message, vers, gravite: p.gravite,
      bouton: (lecteur && regle?.boutonLecteur) || regle?.bouton || "Voir le détail",
    });
  }
  return [...vues.values()];
}

function aujourdhuiEnToutesLettres(): string {
  const texte = new Date().toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
  return texte.charAt(0).toUpperCase() + texte.slice(1);
}

export default function Accueil() {
  const lecteur = useLectureSeule();
  const points = useApi<Point[]>("/api/anomalies");
  const solde = useApi<Solde>("/api/conciergerie/solde");
  const comptes = useApi<CompteRendu[]>("/api/comptes-rendus");
  const actions = actionsDuJour(points.donnees ?? [], lecteur);
  const rienCote = (points.donnees ?? []).every((p) => !["airbnb", "calendrier", "internet"].includes(p.regle));
  const s = solde.donnees;
  const dernier = comptes.donnees?.at(-1);

  return (
    <>
      <p className="discret surtitre">{aujourdhuiEnToutesLettres()} · Zogbo</p>
      <h1>Aujourd'hui</h1>

      <section aria-labelledby="a-traiter">
        <div className="ligne-titre">
          <h2 id="a-traiter">À traiter</h2>
          {actions.length > MAXIMUM && <Link to="/anomalies">Tout voir ({actions.length})</Link>}
        </div>
        {points.chargement ? <Squelette lignes={3} /> : points.erreur ? (
          <Etat chargement={false} erreur={points.erreur} onReessayer={points.recharger}>{null}</Etat>
        ) : actions.length === 0 ? (
          <p className="carte rien">Rien à traiter : tous les contrôles sont à jour.</p>
        ) : (
          <ol className="actions-du-jour">
            {actions.slice(0, MAXIMUM).map((a, i) => (
              <li key={a.cle} className={`carte action action-${a.gravite}`}>
                <span className="action-rang" aria-hidden="true">{i + 1}</span>
                <div>
                  <h3>{a.titre}</h3>
                  <p>{a.detail}</p>
                  <Link to={a.vers} className={`bouton ${i === 0 ? "" : "secondaire"}`}>{a.bouton}</Link>
                </div>
              </li>
            ))}
          </ol>
        )}
        {!points.chargement && !points.erreur && rienCote && (
          <p className="discret rien-a-signaler">
            <span aria-hidden="true">✓ </span>{lecteur ? "Airbnb et calendrier" : "Airbnb, calendrier et internet"} : rien à signaler.
          </p>
        )}
      </section>

      <section aria-labelledby="situation">
        <h2 id="situation">Situation</h2>
        <Etat chargement={solde.chargement} erreur={solde.erreur} onReessayer={solde.recharger}
          vide={s?.nombre_comptes_rendus === 0 && "Aucun compte rendu saisi. Commencez par saisir ou reprendre les comptes rendus de la conciergerie."}>
          {s && (
            <section className="carte carte-forte" aria-label="Solde dû par la conciergerie">
              <div className="ligne-titre">
                <h3>Solde dû par la conciergerie</h3>
                <Fiabilite type="declare" />
              </div>
              <p className="chiffre-cle"><Montant valeur={s.solde_du_regularise ?? s.solde_du_declare} /></p>
              <dl className="details">
                <dt>Parts annoncées ({s.nombre_comptes_rendus} comptes rendus)</dt>
                <dd><Montant valeur={s.parts_declarees} /></dd>
                <dt>Versements reçus</dt>
                <dd><Montant valeur={s.versements_recus} /></dd>
                {s.regularisation_commission && (
                  <>
                    <dt>Commission à régulariser (loyer déduit)</dt>
                    <dd>+ <Montant valeur={s.regularisation_commission} /></dd>
                  </>
                )}
                {s.plus_ancienne_part_non_versee && (
                  <>
                    <dt>Part non versée la plus ancienne</dt>
                    <dd>période close le {formaterDate(s.plus_ancienne_part_non_versee)}</dd>
                  </>
                )}
                {dernier && (
                  <>
                    <dt>Dernier compte rendu</dt>
                    <dd>n°{dernier.number}, période close le {formaterDate(dernier.period_end)}</dd>
                  </>
                )}
              </dl>
            </section>
          )}
        </Etat>
        {s && comptes.donnees && comptes.donnees.length > 0 && <WidgetEcarts comptes={comptes.donnees} solde={s} />}
        <Link to="/tableau" className="carte lien-carte lien-ligne">
          <span>Revenus, dépenses et résultat par mois</span>
          <span aria-hidden="true" className="chevron">›</span>
        </Link>
      </section>
    </>
  );
}
