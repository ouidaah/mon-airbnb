import { useCallback, useEffect, useState } from "react";

import { api } from "./api";

/** Chargement d'une ressource GET, avec état d'erreur et rechargement. */
export function useApi<T>(chemin: string | null) {
  const [donnees, setDonnees] = useState<T | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(true);

  const recharger = useCallback(() => {
    if (!chemin) return;
    setChargement(true);
    api<T>(chemin)
      .then((d) => {
        setDonnees(d);
        setErreur(null);
      })
      .catch((e: Error) => setErreur(e.message))
      .finally(() => setChargement(false));
  }, [chemin]);

  useEffect(recharger, [recharger]);
  return { donnees, erreur, chargement, recharger };
}
