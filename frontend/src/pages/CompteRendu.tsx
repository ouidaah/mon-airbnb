import { Link, useParams } from "react-router-dom";

import BoutonsPdf from "../components/BoutonsPdf";
import { Etat, Fiabilite, Montant, PageHeader } from "../components/ui";
import { formaterDate } from "../lib/format";
import type { CompteRendu as CR } from "../lib/types";
import { useApi } from "../lib/useApi";

export default function CompteRendu() {
  const { id } = useParams();
  const { donnees: c, erreur, chargement, recharger } = useApi<CR>(`/api/comptes-rendus/${id}`);

  return (
    <Etat chargement={chargement} erreur={erreur} onReessayer={recharger}>
      {c && (
        <>
          <PageHeader titre={`Compte rendu n°${c.number}`} retour={{ vers: "/comptes-rendus", libelle: "Comptes rendus" }}
            description={`Période du ${formaterDate(c.period_start)} au ${formaterDate(c.period_end)}`} />
          <section className="carte" aria-label="Correction à adresser à la conciergerie">
            <h2>Pour la conciergerie</h2>
            <p className="discret">
              Un PDF qui reprend ce compte rendu tel que déclaré, puis la correction proposée : loyer et charges locatives
              de la période ajoutés aux charges, commission recalculée, part du propriétaire avant et après.
            </p>
            <BoutonsPdf url={`/api/comptes-rendus/${c.id}/correction.pdf`} nom={`compte-rendu-${c.number}-correction.pdf`}
              libelle="PDF déclaré / corrigé" />
          </section>

          {c.ecarts.length > 0 && (
            <section className="carte carte-alerte">
              <h2>Écarts à vérifier</h2>
              <p className="discret">Différences entre les chiffres écrits par la conciergerie et le recalcul. Ce sont des points à éclaircir, pas des conclusions.</p>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Ligne</th><th>Déclaré</th><th>Recalculé</th><th>Écart</th></tr></thead>
                  <tbody>
                    {c.ecarts.map((e) => (
                      <tr key={e.libelle}>
                        <td>{e.libelle}</td><td><Montant valeur={e.declare} /></td>
                        <td><Montant valeur={e.recalcule} /></td><td><strong><Montant valeur={e.ecart} /></strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section className="carte">
            <div className="ligne-titre"><h2>Calcul</h2><Fiabilite type="declare" /></div>
            <div className="table-wrap">
              <table>
                <thead><tr><th></th><th>Recalculé</th><th>Écrit</th></tr></thead>
                <tbody>
                  <tr><td>Séjours</td><td><Montant valeur={c.chiffre_affaires} /></td><td><Montant valeur={c.declare.revenue} /></td></tr>
                  <tr><td>Dépenses</td><td><Montant valeur={c.charges} /></td><td><Montant valeur={c.declare.expenses} /></td></tr>
                  <tr><td>Bénéfice</td><td><Montant valeur={c.benefice} /></td><td><Montant valeur={c.declare.profit} /></td></tr>
                  <tr><td>Commission ({Number(c.commission_rate) * 100} %)</td><td><Montant valeur={c.commission_theorique} /></td><td><Montant valeur={c.declare.commission} /></td></tr>
                  <tr className="total"><td>Part propriétaire</td><td><Montant valeur={c.part_proprietaire_theorique} /></td><td><Montant valeur={c.declare.owner_amount} /></td></tr>
                </tbody>
              </table>
            </div>
          </section>

          <section className="carte">
            <h2>Séjours ({c.sejours}, {c.nuits} nuits)</h2>
            <ul className="lignes">
              {c.lignes.filter((l) => l.kind === "sejour").map((l) => (
                <li key={l.id}>
                  <span>{l.label_as_written}{l.note && <small className="discret"> — {l.note}</small>}</span>
                  <Montant valeur={l.amount_as_written} />
                </li>
              ))}
            </ul>
          </section>

          <section className="carte">
            <h2>Dépenses</h2>
            <ul className="lignes">
              {c.lignes.filter((l) => l.kind === "charge").map((l) => (
                <li key={l.id}>
                  <span>
                    {l.expense_id ? <Link to={`/depenses/${l.expense_id}`}>{l.label_as_written}</Link> : l.label_as_written}
                    {l.note && <small className="alerte"> — {l.note}</small>}
                  </span>
                  <Montant valeur={l.amount_as_written} />
                </li>
              ))}
            </ul>
            {c.justificatifs_manquants > 0 && (
              <p className="attention">{c.justificatifs_manquants} dépense(s) sans justificatif (article 3 du contrat).</p>
            )}
          </section>
          {c.notes && <p className="discret">Notes : {c.notes}</p>}
        </>
      )}
    </Etat>
  );
}
