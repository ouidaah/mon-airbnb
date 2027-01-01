import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "./api";

/** Chargement d'une ressource GET, avec état d'erreur et rechargement.
 * Si le chemin change (ou si l'écran se ferme) avant la réponse, la demande en cours est annulée :
 * une réponse tardive ne peut plus écraser les données de la demande suivante. */
export function useApi<T>(chemin: string | null) {
  const [donnees, setDonnees] = useState<T | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(true);
  const enCours = useRef<AbortController | null>(null);

  const recharger = useCallback(() => {
    if (!chemin) return;
    enCours.current?.abort();
    const controle = new AbortController();
    enCours.current = controle;
    setChargement(true);
    api<T>(chemin, { signal: controle.signal })
      .then((d) => {
        if (controle.signal.aborted) return;
        setDonnees(d);
        setErreur(null);
      })
      .catch((e: Error) => {
        if (!controle.signal.aborted) setErreur(e.message);
      })
      .finally(() => {
        if (!controle.signal.aborted) setChargement(false);
      });
  }, [chemin]);

  useEffect(() => {
    recharger();
    return () => enCours.current?.abort();
  }, [recharger]);
  return { donnees, erreur, chargement, recharger };
}
