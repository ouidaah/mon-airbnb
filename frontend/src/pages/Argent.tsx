import { ListeLiens, PageHeader } from "../components/ui";
import { useLectureSeule } from "../lib/session";

/** Onglet « Argent » : tout ce qui concerne les sommes, entrées et sorties. */
export default function Argent() {
  const lecteur = useLectureSeule();
  return (
    <>
      <PageHeader titre="Argent" description="Les comptes rendus, les dépenses et les résultats au même endroit." />
      <ListeLiens titre="Conciergerie" liens={[
        { vers: "/comptes-rendus", libelle: "Comptes rendus", aide: "Déclarés par la conciergerie, recalculés" },
        { vers: "/versements", libelle: "Versements reçus", aide: lecteur ? "Sommes effectivement reçues" : "Enregistrer une somme reçue" },
        { vers: "/regularisation", libelle: "Régularisation de la commission", aide: "Loyer déduit du bénéfice" },
      ]} />
      <ListeLiens titre="Dépenses et résultats" liens={[
        { vers: "/depenses", libelle: "Dépenses", aide: "Saisie, justificatifs, annulations" },
        { vers: "/tableau", libelle: "Revenus, dépenses et résultat", aide: "Mois par mois, occupation" },
        { vers: "/rapport", libelle: "Rapport mensuel", aide: "PDF prêt à partager" },
        { vers: "/exports", libelle: "Exports Excel et CSV" },
      ]} />
    </>
  );
}
