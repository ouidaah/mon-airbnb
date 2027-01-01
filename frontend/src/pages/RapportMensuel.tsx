import { useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Etat, Montant, PageHeader } from "../components/ui";
import { formaterMontant } from "../lib/montants";
import { useApi } from "../lib/useApi";

type Indicateur = { cle: string; libelle: string; valeur: string | null; unite: string; fiabilite: string };
type Rapport = {
  mois: string;
  libelle: string;
  couverture: string;
  comptes_rendus: number[];
  indicateurs: Indicateur[];
  categories: { cle: string; nom: string; montant: string }[];
  solde_du: string;
  anomalies: { titre: string; message: string; gravite: string }[];
  mention: string;
  avertissements: string[];
};
const FIABILITE: Record<string, string> = { verifie: "Vérifié", declare: "Déclaré", estime: "Estimé", indisponible: "Non disponible" };
const COUVERTURE: Record<string, string> = { complet: "mois complet", partiel: "mois partiel", non_couvert: "mois non couvert" };

function moisPrecedent(): string {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function valeur(i: Indicateur): string {
  if (i.valeur == null) return "—";
  if (i.unite === "XOF") return formaterMontant(i.valeur);
  if (i.unite === "%") return `${i.valeur.replace(".", ",")} %`;
  return `${i.valeur.replace(".", ",")}${i.unite === "nuits" ? " nuits" : ""}`;
}

export default function RapportMensuel() {
  const [mois, setMois] = useState(moisPrecedent());
  const { donnees: r, erreur, chargement, recharger } = useApi<Rapport>(`/api/rapports/mensuel?mois=${mois}`);

  return (
    <>
      <PageHeader titre="Rapport mensuel" retour={{ vers: "/parametres", libelle: "Plus" }}
        description="Le rapport du mois écoulé vous est aussi envoyé par e-mail le 15 de chaque mois." />
      <div className="filtres">
        <input type="month" aria-label="Mois du rapport" value={mois} onChange={(e) => e.target.value && setMois(e.target.value)} />
        <a className="bouton" href={`/api/rapports/mensuel.pdf?mois=${mois}`}>Télécharger le PDF</a>
      </div>
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger}>
        {r && (
          <>
            <p><strong>{r.libelle}</strong> · {COUVERTURE[r.couverture]} · comptes rendus {r.comptes_rendus.map((n) => `n°${n}`).join(", ") || "aucun"}</p>
            <p className="discret">{r.mention}</p>
            <section className="carte" aria-label="Indicateurs du mois">
              <ul className="lignes">
                {r.indicateurs.map((i) => (
                  <li key={i.cle}>
                    <span>{i.libelle}</span>
                    <span><strong>{i.unite === "XOF" && i.valeur != null ? <Montant valeur={i.valeur} /> : valeur(i)}</strong> <Badge ton={i.fiabilite === "verifie" ? "ok" : i.fiabilite === "declare" ? "attention" : "neutre"}>{FIABILITE[i.fiabilite]}</Badge></span>
                  </li>
                ))}
              </ul>
            </section>
            {r.categories.length > 0 && (
              <section className="carte">
                <h2>Dépenses par catégorie</h2>
                <ul className="lignes">{r.categories.map((c) => <li key={c.cle}><span>{c.nom}</span><Montant valeur={c.montant} /></li>)}</ul>
              </section>
            )}
            <section className="carte">
              <h2>Solde dû par la conciergerie</h2>
              <p className="chiffre-cle"><Montant valeur={r.solde_du} /></p>
            </section>
            {r.anomalies.length > 0 && (
              <section className="carte">
                <h2>Points à vérifier ({r.anomalies.length})</h2>
                <ul className="lignes">{r.anomalies.map((a) => <li key={a.titre}><span><strong>{a.titre}</strong><br /><small className="discret">{a.message}</small></span></li>)}</ul>
                <Link to="/anomalies">Traiter ces points →</Link>
              </section>
            )}
            {r.avertissements.map((a) => <p key={a} className="attention">⚠ {a}</p>)}
          </>
        )}
      </Etat>
    </>
  );
}
