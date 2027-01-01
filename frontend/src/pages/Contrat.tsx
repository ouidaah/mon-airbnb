import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { Champ, Erreur, Etat, Montant, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { formaterDate } from "../lib/format";
import { depuisCentimes, versCentimes } from "../lib/montants";
import { useApi } from "../lib/useApi";
import { useLectureSeule } from "../lib/session";
import { useNotifier } from "../components/Notifications";
import { useEnvoi } from "../lib/useEnvoi";

type Version = {
  effective_from: string;
  effective_to: string | null;
  commission_rate: string;
  commission_base: string;
  investment_value: string | null;
  report_delay_days: number;
  approval_threshold: string | null;
  cleaning_fee_per_stay: string | null;
  rent_deducted: boolean;
  rent_counted_from: string | null;
  change_reason: string;
};
type Contrat = { titre: string; signe_le: string | null; notes: string | null; versions: Version[] } | null;
const BASES: Record<string, string> = { benefice_periode: "bénéfice de la période", brut: "revenu brut", net_airbnb: "revenu net Airbnb" };

/** "0.2000" → "20" ; "0.1250" → "12,5" (calcul en entiers, jamais en flottants). */
export function pourcent(taux: string): string {
  const [entier, decimales = ""] = taux.split(".");
  const dixMilliemes = BigInt(entier) * 10000n + BigInt(decimales.padEnd(4, "0").slice(0, 4));
  const reste = (dixMilliemes % 100n).toString().padStart(2, "0").replace(/0+$/, "");
  return `${dixMilliemes / 100n}${reste ? "," + reste : ""}`;
}

/** "20" ou "12,5" (pour cent) → "0.2000" ; null si invalide ou hors de 0 à 100. */
export function tauxDepuisPourcent(saisie: string): string | null {
  const centiemes = versCentimes(saisie); // 12,5 → 1250
  if (centiemes === null || centiemes < 0n || centiemes > 10000n) return null;
  return `${centiemes / 10000n}.${(centiemes % 10000n).toString().padStart(4, "0")}`;
}

function montantOuNull(v: string): string | null {
  if (!v.trim()) return null;
  const c = versCentimes(v);
  if (c === null) throw new Error(`Montant illisible : « ${v} »`);
  return depuisCentimes(c);
}

export default function Contrat() {
  const lecteur = useLectureSeule();
  const notifier = useNotifier();
  const { donnees: c, erreur, chargement, recharger } = useApi<Contrat>("/api/contrat");
  const actuelle = c?.versions[0];
  const [ouvert, setOuvert] = useState(false);
  const [f, setF] = useState({ effective_from: "", taux: "", delai: "", investissement: "", seuil: "", menage: "", loyerDepuis: "", motif: "" });
  const [loyerDeduit, setLoyerDeduit] = useState(true);
  const [erreurForm, setErreurForm] = useState<string | null>(null);
  const maj = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  const { envoi, garder } = useEnvoi();
  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setErreurForm(null);
    const liberer = garder();
    if (!liberer) return;
    try {
      const taux = tauxDepuisPourcent(f.taux);
      if (taux === null) throw new Error("Taux de commission entre 0 et 100 %.");
      await api("/api/contrat/conditions", {
        methode: "POST",
        corps: {
          effective_from: f.effective_from, commission_rate: taux,
          commission_base: actuelle?.commission_base ?? "benefice_periode", report_delay_days: Number(f.delai),
          investment_value: montantOuNull(f.investissement), approval_threshold: montantOuNull(f.seuil),
          cleaning_fee_per_stay: montantOuNull(f.menage), rent_deducted: loyerDeduit,
          rent_counted_from: loyerDeduit && f.loyerDepuis ? f.loyerDepuis : null, change_reason: f.motif,
        },
      });
      setOuvert(false);
      recharger();
      notifier("Avenant enregistré");
    } catch (err) {
      setErreurForm((err as Error).message);
    } finally {
      liberer();
    }
  };

  const ouvrir = () => {
    if (actuelle) {
      setF({ effective_from: "", taux: pourcent(actuelle.commission_rate), delai: String(actuelle.report_delay_days),
        investissement: actuelle.investment_value ?? "", seuil: actuelle.approval_threshold ?? "", menage: actuelle.cleaning_fee_per_stay ?? "",
        loyerDepuis: actuelle.rent_counted_from ?? "", motif: "" });
      setLoyerDeduit(actuelle.rent_deducted);
    }
    setOuvert(true);
  };

  return (
    <>
      <PageHeader titre="Contrat de conciergerie" retour={{ vers: "/parametres", libelle: "Plus" }}
        description="Conditions en vigueur, commission, délais et avenants." />
      <Etat chargement={chargement} erreur={erreur} onReessayer={recharger} vide={c === null && "Aucun contrat enregistré."}>
        {c && actuelle && (
          <>
            <section className="carte" aria-label="Conditions en vigueur">
              <h2>{c.titre}</h2>
              <p className="discret">Signé le {formaterDate(c.signe_le)}{c.notes && ` — ${c.notes}`}</p>
              <dl className="details details-empilees">
                <dt>Commission</dt><dd>{pourcent(actuelle.commission_rate)} % du {BASES[actuelle.commission_base]}</dd>
                <dt>Délai du compte rendu</dt><dd>{actuelle.report_delay_days} jours après la fin de la période</dd>
                <dt>Loyer déduit du bénéfice</dt><dd>{actuelle.rent_deducted ? <>oui{actuelle.rent_counted_from && <>, à partir du {formaterDate(actuelle.rent_counted_from)} (avant : dans l'investissement)</>} — <Link to="/regularisation">voir la régularisation</Link></> : "non"}</dd>
                <dt>Valeur de l'investissement</dt><dd><Montant valeur={actuelle.investment_value} /></dd>
                <dt>Seuil d'accord préalable</dt><dd>{actuelle.approval_threshold ? <Montant valeur={actuelle.approval_threshold} /> : "non convenu"}</dd>
                <dt>Tarif du ménage par séjour</dt><dd>{actuelle.cleaning_fee_per_stay ? <Montant valeur={actuelle.cleaning_fee_per_stay} /> : "non convenu"}</dd>
                <dt>En vigueur depuis</dt><dd>{formaterDate(actuelle.effective_from)}</dd>
              </dl>
              {!ouvert && !lecteur && <button onClick={ouvrir}>Enregistrer un avenant</button>}
            </section>
            {ouvert && (
              <form className="carte grille-champs" onSubmit={soumettre} aria-label="Nouvel avenant">
                <h2 className="pleine-largeur">Nouvel avenant</h2>
                <p className="discret pleine-largeur">Les nouvelles conditions s'appliquent à partir de leur date d'effet ; le passé n'est jamais recalculé.</p>
                <Champ libelle="Date d'effet"><input type="date" value={f.effective_from} onChange={maj("effective_from")} required /></Champ>
                <Champ libelle="Commission (%)"><input inputMode="decimal" value={f.taux} onChange={maj("taux")} required /></Champ>
                <Champ libelle="Délai du compte rendu (jours)"><input type="number" min={1} max={365} value={f.delai} onChange={maj("delai")} required /></Champ>
                <Champ libelle="Valeur de l'investissement (FCFA)"><input inputMode="numeric" value={f.investissement} onChange={maj("investissement")} /></Champ>
                <Champ libelle="Seuil d'accord préalable (FCFA)" aide="Vide si non convenu"><input inputMode="numeric" value={f.seuil} onChange={maj("seuil")} /></Champ>
                <Champ libelle="Tarif du ménage par séjour (FCFA)" aide="Vide si non convenu"><input inputMode="numeric" value={f.menage} onChange={maj("menage")} /></Champ>
                <label className="case pleine-largeur"><input type="checkbox" checked={loyerDeduit} onChange={(e) => setLoyerDeduit(e.target.checked)} /> Loyer et charges locatives déduits du bénéfice</label>
                {loyerDeduit && <Champ libelle="Loyer déduit à partir du" aide="Vide : dès le début ; avant cette date, le loyer fait partie de l'investissement"><input type="date" value={f.loyerDepuis} onChange={maj("loyerDepuis")} /></Champ>}
                <Champ libelle="Motif (ex. avenant du …)"><input value={f.motif} onChange={maj("motif")} required minLength={3} /></Champ>
                <Erreur message={erreurForm} />
                <button type="submit" disabled={envoi}>{envoi ? "Enregistrement…" : "Enregistrer l'avenant"}</button>
                <button type="button" className="secondaire" onClick={() => setOuvert(false)}>Abandonner</button>
              </form>
            )}
            <section className="carte">
              <h2>Historique</h2>
              <ul className="lignes">
                {c.versions.map((v) => (
                  <li key={v.effective_from}>
                    <span>{formaterDate(v.effective_from)} → {v.effective_to ? formaterDate(v.effective_to) : "aujourd'hui"} · {pourcent(v.commission_rate)} %, {v.report_delay_days} j<br /><small className="discret">{v.change_reason}</small></span>
                  </li>
                ))}
              </ul>
            </section>
          </>
        )}
      </Etat>
    </>
  );
}
