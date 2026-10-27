// Session et rôle (Sprint 9). L'écran masque les actions d'un lecteur par confort : le refus est fait par l'API.

import { createContext, useContext } from "react";

export type Session = {
  username: string;
  csrf_token: string;
  role: "proprietaire" | "lecteur";
  organisation: string | null;
  expire_le: string | null;
};

export const LectureSeule = createContext(false);

export function useLectureSeule(): boolean {
  return useContext(LectureSeule);
}

// Pages réservées au propriétaire : saisie, import, données privées (D29) et administration
export const PAGES_PROPRIETAIRE = ["/comptes-rendus/nouveau", "/imports", "/presence", "/internet", "/sante", "/acces"];
