// Confirmation après une action (« Dépense enregistrée ») : un message bref en bas d'écran, lu par les lecteurs
// d'écran (aria-live), qui disparaît seul. Les erreurs restent affichées dans l'écran concerné, près de leur cause.

import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";

type Notification = { id: number; texte: string };

const Contexte = createContext<(texte: string) => void>(() => undefined);

/** notifier("Dépense enregistrée") depuis n'importe quel écran. */
export function useNotifier() {
  return useContext(Contexte);
}

const DUREE_MS = 4000;

export function Notifications({ children }: { children: ReactNode }) {
  const [liste, setListe] = useState<Notification[]>([]);
  const suivant = useRef(0);
  const minuteries = useRef<number[]>([]);

  const notifier = useCallback((texte: string) => {
    const id = ++suivant.current;
    setListe((l) => [...l.slice(-2), { id, texte }]); // trois messages au plus à l'écran
    minuteries.current.push(window.setTimeout(() => setListe((l) => l.filter((n) => n.id !== id)), DUREE_MS));
  }, []);

  useEffect(() => () => minuteries.current.forEach(window.clearTimeout), []);

  return (
    <Contexte.Provider value={notifier}>
      {children}
      <div className="notifications" role="status" aria-live="polite">
        {liste.map((n) => (
          <p key={n.id} className="notification">
            <span aria-hidden="true">✓</span> {n.texte}
          </p>
        ))}
      </div>
    </Contexte.Provider>
  );
}
