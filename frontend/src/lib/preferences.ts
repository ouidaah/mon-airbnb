// Préférences d'affichage propres à cet appareil (stockage local ; la page fonctionne sans).
import { useSyncExternalStore } from "react";

const CLE_EUROS = "monairbnb.euros";
const abonnes = new Set<() => void>();

function lire(): boolean {
  try {
    return window.localStorage.getItem(CLE_EUROS) !== "non";
  } catch {
    return true; // par défaut, l'équivalent en euros est affiché
  }
}

export function definirEuros(afficher: boolean) {
  try {
    window.localStorage.setItem(CLE_EUROS, afficher ? "oui" : "non");
  } catch {
    /* stockage indisponible : la préférence ne vaut que pour cette visite */
  }
  abonnes.forEach((f) => f());
}

export function useEuros(): boolean {
  return useSyncExternalStore(
    (f) => {
      abonnes.add(f);
      return () => abonnes.delete(f);
    },
    lire,
    () => true,
  );
}
