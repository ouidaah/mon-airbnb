import { Link } from "react-router-dom";

import { useLectureSeule } from "../lib/session";

const JEUX = [
  { cle: "mensuel", titre: "Historique mensuel", aide: "Revenus, dépenses, loyer, commission, résultat et occupation, mois par mois" },
  { cle: "depenses", titre: "Dépenses", aide: "Toutes les dépenses, avec catégorie, statut et présence du justificatif" },
  { cle: "sejours", titre: "Séjours", aide: "Réservations Airbnb et directes, nuits et revenu net" },
  { cle: "comptes-rendus", titre: "Comptes rendus", aide: "Totaux déclarés et recalculés de chaque compte rendu" },
  { cle: "points", titre: "Points à vérifier", aide: "Registre complet, y compris les points justifiés ou clos" },
  { cle: "internet", titre: "Rechargements internet", aide: "Rechargements Isocel relevés dans la messagerie", prive: true },
];

export default function Exports() {
  const lecteur = useLectureSeule();
  return (
    <>
      <p><Link to="/parametres">← Plus</Link></p>
      <h1>Exports</h1>
      <p className="discret">
        CSV : s'ouvre directement dans Excel en français (point-virgule, virgule décimale). Excel : vrais nombres et
        vraies dates, prêts pour vos propres calculs. Les totaux sont ceux du tableau de bord.
      </p>
      <ul className="liste">
        {JEUX.filter((j) => !(lecteur && "prive" in j)).map((j) => (
          <li key={j.cle} className="carte">
            <strong>{j.titre}</strong>
            <p className="discret">{j.aide}</p>
            <p>
              <a className="bouton" href={`/api/exports/${j.cle}/xlsx`}>Excel</a>{" "}
              <a className="bouton secondaire" href={`/api/exports/${j.cle}/csv`}>CSV</a>
            </p>
          </li>
        ))}
      </ul>
    </>
  );
}
