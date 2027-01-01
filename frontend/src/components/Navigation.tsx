import { type KeyboardEvent as EvenementClavier, type ReactNode, useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";

// Navigation en 5 espaces nommés en clair. Chaque onglet reste allumé sur tous les écrans qu'il regroupe.

const trait = { fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round" } as const;
const Icone = ({ children }: { children: ReactNode }) => (
  <svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" {...trait}>{children}</svg>
);

export const ONGLETS = [
  { vers: "/", libelle: "Aujourd'hui", regroupe: [] as string[],
    icone: <Icone><path d="M4 11l8-6 8 6v8a1 1 0 0 1-1 1h-4v-6h-6v6H5a1 1 0 0 1-1-1z" /></Icone> },
  { vers: "/argent", libelle: "Argent",
    regroupe: ["/comptes-rendus", "/depenses", "/versements", "/regularisation", "/tableau", "/rapport", "/exports"],
    icone: <Icone><rect x="3" y="6" width="18" height="13" rx="2" /><path d="M3 10h18M7 15h3" /></Icone> },
  { vers: "/reservations", libelle: "Séjours", regroupe: [],
    icone: <Icone><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></Icone> },
  { vers: "/controle", libelle: "Contrôle",
    regroupe: ["/anomalies", "/contrat", "/rapprochement", "/imports", "/presence", "/internet"],
    icone: <Icone><path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z" /><path d="M9 12l2 2 4-4" /></Icone> },
  { vers: "/parametres", libelle: "Réglages", regroupe: ["/acces", "/sante"],
    icone: <Icone><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" /></Icone> },
];

export function NavigationPrincipale() {
  const { pathname } = useLocation();
  return (
    <nav className="navigation" aria-label="Navigation principale">
      {ONGLETS.map((o) => {
        const regroupe = o.regroupe.some((p) => pathname === p || pathname.startsWith(`${p}/`));
        return (
          <NavLink key={o.vers} to={o.vers} end={o.vers === "/"}
            className={({ isActive }) => (isActive || regroupe ? "active" : undefined)}
            aria-current={regroupe ? "page" : undefined}>
            {o.icone}
            {o.libelle}
          </NavLink>
        );
      })}
    </nav>
  );
}

/** Bouton « + » : les trois ajouts les plus fréquents, depuis n'importe quel écran. */
export function BoutonAjout() {
  const [ouvert, setOuvert] = useState(false);
  const { pathname } = useLocation();
  const conteneur = useRef<HTMLDivElement>(null);
  const bouton = useRef<HTMLButtonElement>(null);
  useEffect(() => setOuvert(false), [pathname]);
  // À l'ouverture, le premier choix prend le focus ; les flèches parcourent le menu, Échap le ferme et rend le focus au « + »
  useEffect(() => {
    if (ouvert) conteneur.current?.querySelector<HTMLAnchorElement>("#menu-ajout a")?.focus();
  }, [ouvert]);
  const naviguer = (e: EvenementClavier<HTMLUListElement>) => {
    const liens = Array.from(e.currentTarget.querySelectorAll<HTMLAnchorElement>("a"));
    const i = liens.indexOf(document.activeElement as HTMLAnchorElement);
    const cible = e.key === "ArrowDown" ? liens[(i + 1) % liens.length]
      : e.key === "ArrowUp" ? liens[(i - 1 + liens.length) % liens.length]
      : e.key === "Home" ? liens[0] : e.key === "End" ? liens[liens.length - 1] : null;
    if (cible) { e.preventDefault(); cible.focus(); }
    if (e.key === "Escape") { setOuvert(false); bouton.current?.focus(); }
  };
  useEffect(() => {
    if (!ouvert) return;
    const fermer = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !conteneur.current?.contains(e.target as Node)) setOuvert(false);
    };
    document.addEventListener("mousedown", fermer);
    document.addEventListener("keydown", fermer);
    return () => {
      document.removeEventListener("mousedown", fermer);
      document.removeEventListener("keydown", fermer);
    };
  }, [ouvert]);

  return (
    <div className="ajout" ref={conteneur}>
      {ouvert && (
        <ul className="ajout-menu" id="menu-ajout" onKeyDown={naviguer}>
          <li><Link to="/depenses?nouvelle=1">Nouvelle dépense</Link></li>
          <li><Link to="/versements">Versement reçu</Link></li>
          <li><Link to="/comptes-rendus/nouveau">Compte rendu de la conciergerie</Link></li>
        </ul>
      )}
      <button ref={bouton} className="ajout-bouton" aria-label="Ajouter" aria-expanded={ouvert} aria-controls="menu-ajout"
        onClick={() => setOuvert(!ouvert)}>
        <svg aria-hidden="true" width="26" height="26" viewBox="0 0 24 24" {...trait} strokeWidth={2.4}>
          <path d={ouvert ? "M6 6l12 12M18 6L6 18" : "M12 5v14M5 12h14"} />
        </svg>
      </button>
    </div>
  );
}
