import type { ReactNode } from "react";

import { equivalentEuros, formaterMontant } from "../lib/montants";
import { useEuros } from "../lib/preferences";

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

export function Etat({ chargement, erreur, vide, children }: {
  chargement: boolean;
  erreur: string | null;
  vide?: string | false;
  children: ReactNode;
}) {
  if (erreur) return <Erreur message={erreur} />;
  if (chargement) return <p className="discret">Chargement…</p>;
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
