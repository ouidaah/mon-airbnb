import { useCallback, useRef, useState } from "react";

/** Envoi d'un formulaire ou d'une action : un seul à la fois. Un deuxième appui pendant l'envoi est ignoré
 * (un double appui ne doit jamais enregistrer deux versements) et `envoi` permet de désactiver le bouton.
 * Usage : `const liberer = garder(); if (!liberer) return; try { … } finally { liberer(); }` */
export function useEnvoi() {
  const [envoi, setEnvoi] = useState(false);
  const verrou = useRef(false);
  const garder = useCallback((): (() => void) | null => {
    if (verrou.current) return null;
    verrou.current = true;
    setEnvoi(true);
    return () => {
      verrou.current = false;
      setEnvoi(false);
    };
  }, []);
  return { envoi, garder };
}
