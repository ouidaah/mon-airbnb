import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Champ, Erreur, Montant } from "../components/ui";
import { api } from "../lib/api";
import { SOURCES } from "../lib/format";
import { appliquerTaux, depuisCentimes, somme, versCentimes } from "../lib/montants";
import type { CompteRendu } from "../lib/types";
import { useApi } from "../lib/useApi";

type Sejour = { guest_label: string; source: string; check_in: string; check_out: string; amount: string };
type Charge = { label: string; amount: string };

const SEJOUR_VIDE: Sejour = { guest_label: "", source: "airbnb", check_in: "", check_out: "", amount: "" };
const DECLARES = [
  ["profit", "Bénéfice (« Total 1 »)"],
  ["commission", "Commission 20 %"],
  ["owner_amount", "Part propriétaire (« Total 2 »)"],
  ["cumulative_revenue", "Chiffre d'affaires cumulé"],
  ["cumulative_profit", "Bénéfice cumulé"],
  ["remaining", "Retour sur investissement (reste)"],
] as const;

function montantOuNull(saisie: string): string | null {
  const c = versCentimes(saisie);
  return c === null ? null : depuisCentimes(c);
}

export default function NouveauCompteRendu() {
  const naviguer = useNavigate();
  const existants = useApi<CompteRendu[]>("/api/comptes-rendus");
  const dernier = existants.donnees?.at(-1);
  const [numero, setNumero] = useState("");
  const [debut, setDebut] = useState("");
  const [fin, setFin] = useState("");
  const [sejours, setSejours] = useState<Sejour[]>([{ ...SEJOUR_VIDE }]);
  const [charges, setCharges] = useState<Charge[]>([{ label: "", amount: "" }]);
  const [declare, setDeclare] = useState<Record<string, string>>({});
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const ca = somme(sejours.map((s) => s.amount || "0"));
  const totalCharges = somme(charges.map((c) => c.amount || "0"));
  const benefice = ca - totalCharges;
  const commission = appliquerTaux(benefice, "0.20");

  const majSejour = (i: number, champ: keyof Sejour, valeur: string) =>
    setSejours(sejours.map((s, j) => (j === i ? { ...s, [champ]: valeur } : s)));
  const majCharge = (i: number, champ: keyof Charge, valeur: string) =>
    setCharges(charges.map((c, j) => (j === i ? { ...c, [champ]: valeur } : c)));

  const soumettre = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    const invalides = [...sejours.map((s) => s.amount), ...charges.filter((c) => c.label).map((c) => c.amount || "0")]
      .filter((m) => versCentimes(m) === null);
    if (invalides.length) return setErreur(`Montant illisible : « ${invalides[0]} ». Exemple : 125 000`);
    setEnvoi(true);
    try {
      const cree = await api<CompteRendu>("/api/comptes-rendus", {
        methode: "POST",
        corps: {
          number: Number(numero),
          period_start: debut,
          period_end: fin,
          sejours: sejours.map((s) => ({ ...s, amount: montantOuNull(s.amount) })),
          charges: charges.filter((c) => c.label.trim()).map((c) => ({ label: c.label.trim(), amount: c.amount ? montantOuNull(c.amount) : null })),
          declare: Object.fromEntries(Object.entries(declare).filter(([, v]) => v.trim()).map(([k, v]) => [k, montantOuNull(v)])),
        },
      });
      naviguer(`/comptes-rendus/${cree.id}`);
    } catch (err) {
      setErreur((err as Error).message);
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <>
      <p><Link to="/comptes-rendus">← Comptes rendus</Link></p>
      <h1>Saisir un compte rendu</h1>
      <p className="discret">Recopiez les chiffres <strong>tels qu'écrits</strong> par la conciergerie, même s'ils semblent faux : l'application signalera les écarts.</p>
      <form onSubmit={soumettre}>
        <section className="carte grille-champs">
          <Champ libelle="Numéro" aide={dernier ? `Dernier saisi : n°${dernier.number}` : undefined}>
            <input type="number" min={1} value={numero} onChange={(e) => setNumero(e.target.value)} required />
          </Champ>
          <Champ libelle="Début de période"><input type="date" value={debut} onChange={(e) => setDebut(e.target.value)} required /></Champ>
          <Champ libelle="Fin de période"><input type="date" value={fin} onChange={(e) => setFin(e.target.value)} required /></Champ>
        </section>

        <section className="carte">
          <h2>Séjours</h2>
          {sejours.map((s, i) => (
            <fieldset key={i} className="ligne-saisie">
              <legend>Séjour {i + 1}</legend>
              <Champ libelle="Client (prénom ou initiale)"><input value={s.guest_label} onChange={(e) => majSejour(i, "guest_label", e.target.value)} /></Champ>
              <Champ libelle="Canal">
                <select value={s.source} onChange={(e) => majSejour(i, "source", e.target.value)}>
                  {Object.entries(SOURCES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              </Champ>
              <Champ libelle="Arrivée"><input type="date" value={s.check_in} onChange={(e) => majSejour(i, "check_in", e.target.value)} required /></Champ>
              <Champ libelle="Départ"><input type="date" value={s.check_out} onChange={(e) => majSejour(i, "check_out", e.target.value)} required /></Champ>
              <Champ libelle="Montant (FCFA)"><input inputMode="numeric" value={s.amount} onChange={(e) => majSejour(i, "amount", e.target.value)} required /></Champ>
              {sejours.length > 1 && <button type="button" className="secondaire" onClick={() => setSejours(sejours.filter((_, j) => j !== i))}>Retirer</button>}
            </fieldset>
          ))}
          <button type="button" className="secondaire" onClick={() => setSejours([...sejours, { ...SEJOUR_VIDE }])}>+ Séjour</button>
        </section>

        <section className="carte">
          <h2>Dépenses</h2>
          <p className="discret">La catégorie est déduite du libellé (« Entretien » → Ménage, « Isocèl » → Internet…) ; modifiable ensuite. Laissez le montant vide s'il n'est pas indiqué.</p>
          {charges.map((c, i) => (
            <div key={i} className="ligne-charge">
              <input aria-label={`Libellé dépense ${i + 1}`} placeholder="Libellé" value={c.label} onChange={(e) => majCharge(i, "label", e.target.value)} />
              <input aria-label={`Montant dépense ${i + 1}`} placeholder="Montant" inputMode="numeric" value={c.amount} onChange={(e) => majCharge(i, "amount", e.target.value)} />
              {charges.length > 1 && <button type="button" className="secondaire" aria-label="Retirer" onClick={() => setCharges(charges.filter((_, j) => j !== i))}>✕</button>}
            </div>
          ))}
          <button type="button" className="secondaire" onClick={() => setCharges([...charges, { label: "", amount: "" }])}>+ Dépense</button>
        </section>

        <section className="carte">
          <h2>Totaux écrits par la conciergerie</h2>
          <div className="grille-champs">
            {DECLARES.map(([cle, libelle]) => (
              <Champ key={cle} libelle={libelle}>
                <input inputMode="numeric" value={declare[cle] ?? ""} onChange={(e) => setDeclare({ ...declare, [cle]: e.target.value })} />
              </Champ>
            ))}
          </div>
        </section>

        <section className="carte" aria-label="Aperçu du calcul">
          <h2>Aperçu</h2>
          <dl className="details">
            <dt>Séjours</dt><dd><Montant valeur={depuisCentimes(ca)} /></dd>
            <dt>Dépenses</dt><dd><Montant valeur={depuisCentimes(totalCharges)} /></dd>
            <dt>Bénéfice</dt><dd><Montant valeur={depuisCentimes(benefice)} /></dd>
            <dt>Commission 20 %</dt><dd><Montant valeur={depuisCentimes(commission)} /></dd>
            <dt>Part propriétaire</dt><dd><strong><Montant valeur={depuisCentimes(benefice - commission)} /></strong></dd>
          </dl>
          <p className="discret">Aperçu indicatif ; le calcul officiel est refait par le serveur à l'enregistrement.</p>
        </section>

        <Erreur message={erreur} />
        <button type="submit" disabled={envoi}>{envoi ? "Enregistrement…" : "Enregistrer le compte rendu"}</button>
      </form>
    </>
  );
}
