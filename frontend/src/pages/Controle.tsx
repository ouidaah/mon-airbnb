import { ListeLiens, PageHeader } from "../components/ui";
import { useLectureSeule } from "../lib/session";

/** Onglet « Contrôle » : vérifier ce que déclare la conciergerie, par tous les recoupements disponibles. */
export default function Controle() {
  const lecteur = useLectureSeule();
  return (
    <>
      <PageHeader titre="Contrôle" description="Vérifiez ce qui est déclaré et comparez les sources disponibles." />
      <ListeLiens titre="À vérifier" liens={[
        { vers: "/anomalies", libelle: "Points à vérifier", aide: "Tous les contrôles réunis, message prêt pour la conciergerie" },
        { vers: "/contrat", libelle: "Contrat de conciergerie", aide: "Commission, délais, avenants" },
      ]} />
      <ListeLiens titre="Recoupements" liens={[
        { vers: "/rapprochement", libelle: "Airbnb ↔ comptes rendus", aide: "Séjours déclarés comparés à l'export Airbnb" },
        { vers: "/imports", libelle: "Importer un export Airbnb", aide: "Fichier CSV", masque: lecteur },
        { vers: "/presence", libelle: "Présence (caméra)", aide: "Occupation réelle observée", masque: lecteur },
        { vers: "/internet", libelle: "Internet (Isocel)", aide: "Rechargements comparés aux déclarations", masque: lecteur },
      ]} />
    </>
  );
}
