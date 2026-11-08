import { Link } from "react-router-dom";

import { Badge, Etat } from "../components/ui";
import { useApi } from "../lib/useApi";

type Tache = { cle: string; libelle: string; etat: string; derniere: string | null; message: string | null };
type Sante = {
  taches: Tache[];
  disque: { total: number; libre: number; pourcentage_libre: number } | null;
  taille_base: number;
};

const ETATS: Record<string, { texte: string; ton: "ok" | "alerte" | "attention" | "neutre" }> = {
  ok: { texte: "OK", ton: "ok" },
  erreur: { texte: "échec", ton: "alerte" },
  en_retard: { texte: "en retard", ton: "attention" },
  jamais: { texte: "pas encore exécutée", ton: "neutre" },
};

function dateHeure(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });
}

function taille(octets: number): string {
  return octets >= 1e9 ? `${(octets / 1e9).toFixed(1).replace(".", ",")} Go` : `${Math.round(octets / 1e6)} Mo`;
}

export default function PageSante() {
  const { donnees: s, erreur, chargement, recharger } = useApi<Sante>("/api/sante");
  return (
    <>
      <p><Link to="/parametres">← Plus</Link></p>
      <h1>Santé de l'application</h1>
      <p className="discret">Tâches automatiques du serveur. Un échec vous est signalé par e-mail (à vous seul).</p>
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger}>
        {s && (
          <>
            <ul className="liste">
              {s.taches.map((t) => (
                <li key={t.cle} className="carte">
                  <div className="ligne-titre">
                    <strong>{t.libelle}</strong>
                    <Badge ton={ETATS[t.etat]?.ton ?? "neutre"}>{ETATS[t.etat]?.texte ?? t.etat}</Badge>
                  </div>
                  <p className="discret">Dernière exécution : {dateHeure(t.derniere)}</p>
                  {t.message && <p>{t.message}</p>}
                </li>
              ))}
            </ul>
            <section className="carte">
              <h2>Stockage</h2>
              <dl className="details">
                {s.disque && <><dt>Espace libre sur le serveur</dt>
                  <dd>{taille(s.disque.libre)} sur {taille(s.disque.total)} ({String(s.disque.pourcentage_libre).replace(".", ",")} %)</dd></>}
                <dt>Taille de la base de données</dt><dd>{taille(s.taille_base)}</dd>
              </dl>
            </section>
          </>
        )}
      </Etat>
    </>
  );
}
