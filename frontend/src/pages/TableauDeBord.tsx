import { useState } from "react";

import { BarresHorizontales, BarresMensuelles, type PointMensuel } from "../components/Graphiques";
import { Badge, Etat, Montant, PageHeader } from "../components/ui";
import { formaterDate } from "../lib/format";
import { formaterMontant, versCentimes } from "../lib/montants";
import { useApi } from "../lib/useApi";

type Indicateur = {
  cle: string;
  libelle: string;
  valeur: string | null;
  unite: "XOF" | "%" | "nuits" | "nombre";
  fiabilite: "verifie" | "declare" | "estime" | "indisponible";
  definition: string;
};
type Tableau = {
  debut: string;
  fin: string;
  indicateurs: Indicateur[];
  mois: PointMensuel[];
  categories: { cle: string; nom: string; nature: string; montant: string }[];
  avertissements: string[];
  investissement: {
    mise_de_depart: string;
    dont_caution: string;
    avant_le: string;
    parts_annoncees: string;
    versements_recus: string;
    pct_annonce: string | null;
    pct_recu: string | null;
    definition: string;
  } | null;
};

const FIABILITE: Record<Indicateur["fiabilite"], { texte: string; ton: "ok" | "attention" | "neutre" }> = {
  verifie: { texte: "Vérifié", ton: "ok" },
  declare: { texte: "Déclaré", ton: "attention" },
  estime: { texte: "Estimé", ton: "neutre" },
  indisponible: { texte: "Non disponible", ton: "neutre" },
};

// Ordre de lecture : d'abord l'argent, puis l'activité, puis les points de contrôle
const PRINCIPAUX = ["revenu_net", "commission", "depenses", "loyer", "resultat", "resultat_avant_loyer",
  "versements_recus", "tresorerie"];
const ACTIVITE = ["taux_occupation", "nuits_occupees", "duree_moyenne_sejour", "nuits_bloquees", "revenu_par_nuit",
  "cout_menage_par_sejour", "couts_gestion", "investissements", "revenu_brut"];
const CONTROLES = ["sans_justificatif", "a_verifier"];

function formater(i: Indicateur): string {
  if (i.valeur == null) return "—";
  if (i.unite === "XOF") return formaterMontant(i.valeur);
  if (i.unite === "%") return `${i.valeur.replace(".", ",")} %`;
  return i.unite === "nuits" ? `${i.valeur} nuits` : i.valeur;
}

function Tuile({ i }: { i: Indicateur }) {
  const f = FIABILITE[i.fiabilite];
  return (
    <div className="tuile">
      <span className="tuile-libelle">{i.libelle}</span>
      <strong className="tuile-valeur">{i.unite === "XOF" && i.valeur != null ? <Montant valeur={i.valeur} /> : formater(i)}</strong>
      <Badge ton={f.ton}>{f.texte}</Badge>
      <details>
        <summary>Définition</summary>
        <p>{i.definition}</p>
      </details>
    </div>
  );
}

function Investissement({ i }: { i: NonNullable<Tableau["investissement"]> }) {
  const pct = (v: string | null) => (v == null ? "—" : `${v.replace(".", ",")} %`);
  return (
    <section className="carte" aria-label="Votre investissement">
      <h2>Votre investissement</h2>
      <dl className="details details-empilees">
        <dt>Mise de départ (avant le {formaterDate(i.avant_le)})</dt>
        <dd><strong><Montant valeur={i.mise_de_depart} /></strong></dd>
        <dt>dont caution (récupérable en fin de bail)</dt>
        <dd><Montant valeur={i.dont_caution} /></dd>
        <dt>Récupéré selon les comptes rendus</dt>
        <dd><Montant valeur={i.parts_annoncees} /> · {pct(i.pct_annonce)} <Badge ton="attention">Déclaré</Badge></dd>
        <dt>Réellement récupéré (versements reçus)</dt>
        <dd><strong><Montant valeur={i.versements_recus} /> · {pct(i.pct_recu)}</strong> <Badge ton="ok">Vérifié</Badge></dd>
      </dl>
      <details><summary>Définition</summary><p className="discret">{i.definition}</p></details>
    </section>
  );
}

function moisCourant(decalage = 0): string {
  const d = new Date();
  d.setMonth(d.getMonth() + decalage);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

const PERIODES: Record<string, () => { debut?: string; fin?: string }> = {
  tout: () => ({}),
  douze: () => ({ debut: moisCourant(-11), fin: moisCourant() }),
  "2025": () => ({ debut: "2025-01", fin: "2025-12" }),
  "2026": () => ({ debut: "2026-01", fin: "2026-12" }),
};

export default function TableauDeBord() {
  const [choix, setChoix] = useState("tout");
  const [libre, setLibre] = useState({ debut: "2025-10", fin: moisCourant() });
  const periode = choix === "libre" ? libre : PERIODES[choix]();
  const requete = new URLSearchParams(Object.entries(periode).filter(([, v]) => v) as [string, string][]).toString();
  const { donnees: t, erreur, chargement, recharger } = useApi<Tableau>(`/api/tableau-de-bord${requete ? `?${requete}` : ""}`);
  const parCle = new Map(t?.indicateurs.map((i) => [i.cle, i]));
  const tuiles = (cles: string[]) => cles.map((c) => parCle.get(c)).filter((i): i is Indicateur => !!i)
    .map((i) => <Tuile key={i.cle} i={i} />);
  const vide = !!t && t.mois.every((m) => m.couverture === "non_couvert" && versCentimes(String(m.revenu_net)) === 0n);

  return (
    <>
      <PageHeader titre="Tableau de bord" description="Vos revenus, charges et contrôles, mois par mois." />
      <div className="filtres">
        <select aria-label="Période" value={choix} onChange={(e) => setChoix(e.target.value)}>
          <option value="tout">Depuis la mise en location</option>
          <option value="douze">12 derniers mois</option>
          <option value="2025">Année 2025</option>
          <option value="2026">Année 2026</option>
          <option value="libre">Période personnalisée</option>
        </select>
        {choix === "libre" && (
          <>
            <input type="month" aria-label="Premier mois" value={libre.debut} onChange={(e) => setLibre({ ...libre, debut: e.target.value })} />
            <input type="month" aria-label="Dernier mois" value={libre.fin} onChange={(e) => setLibre({ ...libre, fin: e.target.value })} />
          </>
        )}
      </div>

      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger} vide={vide && "Aucune donnée sur cette période : aucun compte rendu ni séjour enregistré."}>
        {t && (
          <>
            {t.avertissements.map((a) => <p key={a} className="attention">⚠ {a}</p>)}
            <p className="discret">
              Les revenus proviennent des comptes rendus de la conciergerie (« Déclaré ») : ils ne sont pas recoupés
              avec Airbnb. Le résultat est une estimation de gestion, pas un résultat fiscal.
            </p>

            <section className="grille-tuiles" aria-label="Indicateurs financiers">{tuiles(PRINCIPAUX)}</section>

            <BarresMensuelles
              titre="Revenu net et charges par mois (FCFA)"
              series={[
                { cle: "revenu_net", libelle: "Revenu net", classe: "serie-1" },
                { cle: "charges_totales", libelle: "Charges (loyer et commission compris)", classe: "serie-2" },
              ]}
              donnees={t.mois}
            />
            <BarresMensuelles titre="Résultat d'exploitation estimé par mois (FCFA)"
              series={[{ cle: "resultat", libelle: "Résultat", classe: "serie-1" }]} donnees={t.mois} />
            <BarresMensuelles titre="Taux d'occupation par mois (%)" unite="%"
              series={[{ cle: "taux_occupation", libelle: "Occupation", classe: "serie-1" }]} donnees={t.mois} />
            <p className="discret">* mois sans compte rendu complet : chiffres partiels ou insuffisants.</p>

            <section className="grille-tuiles" aria-label="Activité">{tuiles(ACTIVITE)}</section>
            <BarresHorizontales titre="Répartition des dépenses (commission comprise)" donnees={t.categories} />
            <section className="grille-tuiles" aria-label="Contrôles">{tuiles(CONTROLES)}</section>
            {t.investissement && <Investissement i={t.investissement} />}
          </>
        )}
      </Etat>
    </>
  );
}
