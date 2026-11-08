import { useState } from "react";

import { useNotifier } from "./Notifications";

/** Télécharger un PDF, ou l'envoyer directement (WhatsApp, e-mail…) par le partage du téléphone quand il existe. */
export default function BoutonsPdf({ url, nom, libelle }: { url: string; nom: string; libelle: string }) {
  const notifier = useNotifier();
  const [envoi, setEnvoi] = useState(false);
  const partagePossible = typeof navigator !== "undefined" && typeof navigator.canShare === "function";

  const envoyer = async () => {
    setEnvoi(true);
    try {
      const reponse = await fetch(url, { credentials: "same-origin" });
      if (!reponse.ok) throw new Error((await reponse.json().catch(() => null))?.detail ?? `Erreur ${reponse.status}`);
      const fichier = new File([await reponse.blob()], nom, { type: "application/pdf" });
      if (navigator.canShare({ files: [fichier] })) await navigator.share({ files: [fichier], title: nom });
      else window.location.href = url;
    } catch (err) {
      if ((err as Error).name !== "AbortError") notifier(`PDF non envoyé : ${(err as Error).message}`);
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <p className="boutons-pdf">
      <a className="bouton" href={url} download={nom}>{libelle}</a>
      {partagePossible && (
        <button type="button" className="secondaire" onClick={envoyer} disabled={envoi}>
          {envoi ? "Préparation…" : "Envoyer…"}
        </button>
      )}
    </p>
  );
}
