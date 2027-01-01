import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { equivalentEuros, formaterMontant } from "../lib/montants";
import { useEuros } from "../lib/preferences";

/**
 * En-tête commun aux écrans : un titre explicite, un contexte court et, si besoin,
 * une action principale alignée à droite. Les pages peuvent ainsi garder le même
 * rythme vertical sans dupliquer les styles de leurs `h1`.
 */
export function PageHeader({ titre, description, surTitre, actions, retour }: {
  titre: string;
  description?: ReactNode;
  surTitre?: ReactNode;
  actions?: ReactNode;
  retour?: { vers: string; libelle: string };
}) {
  return (
    <header className="page-entete">
      {retour && <Link className="lien-retour" to={retour.vers}>← {retour.libelle}</Link>}
      <div className="page-entete-ligne">
        <div className="page-entete-texte">
          {surTitre && <p className="surtitre">{surTitre}</p>}
          <h1>{titre}</h1>
          {description && <p className="page-description">{description}</p>}
        </div>
        {actions && <div className="page-actions">{actions}</div>}
      </div>
    </header>
  );
}

/** Montant en FCFA, suivi de son équivalent en euros (parité fixe) sauf si l'option est désactivée. */
export function Montant({ valeur, devise = "XOF" }: { valeur: string | null | undefined; devise?: string }) {
  const euros = useEuros();
  const equivalent = euros && devise === "XOF" ? equivalentEuros(valeur) : null;
  return (
    <>
      <span className="montant">{formaterMontant(valeur, devise)}</span>
      {equivalent && <span className="equivalent"> {equivalent}</span>}
    </>
  );
}

export function Erreur({ message }: { message: string | null }) {
  return message ? (
    <p className="alerte" role="alert">
      {message}
    </p>
  ) : null;
}

/** Silhouette grise à la place du contenu attendu : l'écran ne « saute » pas quand les données arrivent. */
export function Squelette({ lignes = 3 }: { lignes?: number }) {
  return (
    <div className="squelette" role="status" aria-busy="true" aria-label="Chargement">
      {Array.from({ length: lignes }, (_, i) => <span key={i} className="squelette-ligne" />)}
    </div>
  );
}

export function Etat({ chargement, erreur, vide, onReessayer, children }: {
  chargement: boolean;
  erreur: string | null;
  vide?: string | false;
  /** Relance le chargement ; à défaut, « Réessayer » recharge la page */
  onReessayer?: () => void;
  children: ReactNode;
}) {
  if (erreur) {
    return (
      <div className="erreur-reprise">
        <Erreur message={erreur} />
        <button className="secondaire" onClick={onReessayer ?? (() => window.location.reload())}>Réessayer</button>
      </div>
    );
  }
  if (chargement) return <Squelette />;
  if (vide) return <p className="vide">{vide}</p>;
  return <>{children}</>;
}

export function Champ({ libelle, aide, children }: { libelle: string; aide?: string; children: ReactNode }) {
  return (
    <label className="champ">
      <span>{libelle}</span>
      {children}
      {aide && <small className="discret">{aide}</small>}
    </label>
  );
}

export function Badge({ ton = "neutre", children }: { ton?: "neutre" | "alerte" | "ok" | "attention"; children: ReactNode }) {
  return <span className={`badge badge-${ton}`}>{children}</span>;
}

export function Fiabilite({ type }: { type: "declare" | "verifie" | "estime" }) {
  const textes = { declare: "Déclaré par la conciergerie", verifie: "Vérifié", estime: "Estimé" };
  return (
    <Badge ton={type === "verifie" ? "ok" : "attention"}>
      {textes[type]}
    </Badge>
  );
}

export type LienListe = { vers: string; libelle: string; aide?: string; masque?: boolean };

/** Groupe de liens en liste (pages Argent, Contrôle, Réglages) : un titre, puis une ligne par destination. */
export function ListeLiens({ titre, liens }: { titre: string; liens: LienListe[] }) {
  const visibles = liens.filter((l) => !l.masque);
  if (!visibles.length) return null;
  return (
    <section className="liste-liens" aria-label={titre}>
      <h2>{titre}</h2>
      <ul>
        {visibles.map((l) => (
          <li key={l.vers}>
            <Link to={l.vers}>
              <span>
                <span className="liste-liens-libelle">{l.libelle}</span>
                {l.aide && <small className="discret">{l.aide}</small>}
              </span>
              <span aria-hidden="true" className="chevron">›</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
