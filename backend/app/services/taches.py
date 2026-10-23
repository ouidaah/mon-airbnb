"""Journal des tâches planifiées, page Santé et notifications au propriétaire (Sprint 6, D20).

Les notifications partent uniquement vers l'adresse du propriétaire (celle de la messagerie configurée), jamais vers
la conciergerie. Un échec n'est notifié qu'une fois par jour et par tâche, pour ne pas inonder la boîte.
"""

import shutil
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import TaskRun

# Tâche → (libellé, délai maximal en heures entre deux exécutions réussies avant d'être signalée « en retard »)
TACHES = {
    "sauvegarde": ("Sauvegarde de la base et des justificatifs", 26),
    "calendrier": ("Synchronisation du calendrier Airbnb", 26),
    "internet": ("Relevé des rechargements Isocel", 26),
    "anomalies": ("Détection des points à vérifier", 26),
    "relance": ("Contrôle du retard de compte rendu", 26),
    "rapport": ("Rapport mensuel", 24 * 32),
    "rappel_presence": ("Rappel des captures de la caméra", 24 * 17),
}


def notifier(sujet: str, corps: str, envoyeur=None) -> str:
    """E-mail au propriétaire seul. Ne lève jamais : renvoie le résultat."""
    settings = get_settings()
    if not (settings.smtp_user and settings.smtp_password):
        return "notification non envoyée (messagerie non configurée)"
    message = EmailMessage()
    message["From"] = formataddr(("Mon Airbnb", settings.smtp_user))
    message["To"] = settings.smtp_user
    message["Subject"] = f"[Mon Airbnb] {sujet}"
    message.set_content(f"{corps}\n\n—\nMessage automatique de votre application (https://monairbnb-zogbo.duckdns.org)."
                        "\nIl n'est adressé qu'à vous.\n")
    from app.services.relances import _envoyer_smtp

    try:
        (envoyeur or _envoyer_smtp)(message)
        return "notification envoyée"
    except Exception as erreur:  # noqa: BLE001
        return f"notification impossible ({type(erreur).__name__})"


def enregistrer(db: Session, tache: str, statut: str, message: str, *, details: dict | None = None,
                debut: datetime | None = None, envoyeur=None) -> TaskRun:
    maintenant = datetime.now(UTC)
    if statut == "erreur":
        deja = db.scalar(select(func.count()).select_from(TaskRun).where(
            TaskRun.task == tache, TaskRun.status == "erreur", TaskRun.started_at >= maintenant - timedelta(hours=20)))
        if not deja:
            libelle = TACHES.get(tache, (tache, 0))[0]
            resultat = notifier(f"Échec : {libelle}",
                                f"La tâche « {libelle} » a échoué le {maintenant:%d/%m/%Y à %H:%M} (UTC).\n\n"
                                f"Détail : {message}\n\nLa page Santé de l'application indique l'état de chaque "
                                "tâche.", envoyeur)
            details = {**(details or {}), "notification": resultat}
    run = TaskRun(task=tache, started_at=debut or maintenant, finished_at=maintenant, status=statut,
                  message=message[:2000], details=details or {})
    db.add(run)
    db.flush()
    return run


def notifier_anomalies(titres: list[str], envoyeur=None) -> str | None:
    if not titres:
        return None
    lignes = "\n".join(f"- {t}" for t in titres)
    return notifier(f"{len(titres)} nouveau(x) point(s) important(s) à vérifier",
                    f"La détection de ce matin a relevé :\n\n{lignes}\n\nDétail et calcul dans l'écran "
                    "« Points à vérifier ». Rien n'a été envoyé à la conciergerie.", envoyeur)


def verifier_retards(db: Session, envoyeur=None) -> str | None:
    """Tâches quotidiennes sans exécution réussie depuis plus de 26 h (ex. sauvegarde qui n'a pas pu se signaler)."""
    retards = [t for t in sante(db)["taches"] if t["etat"] == "en_retard"]
    if not retards:
        return None
    lignes = "\n".join(f"- {t['libelle']} : dernière réussite le {t['derniere_reussite'][:16].replace('T', ' à ')} UTC"
                       for t in retards)
    return notifier(f"{len(retards)} tâche(s) automatique(s) en retard",
                    f"Ces tâches ne se sont pas exécutées normalement :\n\n{lignes}\n\nVoir la page Santé.", envoyeur)


def sante(db: Session, maintenant: datetime | None = None) -> dict:
    maintenant = maintenant or datetime.now(UTC)
    taches = []
    for cle, (libelle, delai) in TACHES.items():
        derniere = db.scalar(select(TaskRun).where(TaskRun.task == cle).order_by(TaskRun.started_at.desc()))
        reussie = db.scalar(select(func.max(TaskRun.started_at)).where(TaskRun.task == cle, TaskRun.status == "ok"))
        if derniere is None:
            etat = "jamais"
        elif derniere.status == "erreur":
            etat = "erreur"
        elif reussie and maintenant - reussie > timedelta(hours=delai):
            etat = "en_retard"
        else:
            etat = "ok"
        taches.append({"cle": cle, "libelle": libelle, "etat": etat,
                       "derniere": derniere.started_at.isoformat() if derniere else None,
                       "message": derniere.message if derniere else None,
                       "derniere_reussite": reussie.isoformat() if reussie else None})
    settings = get_settings()
    try:
        disque = shutil.disk_usage(settings.documents_dir)
        espace = {"total": disque.total, "libre": disque.free,
                  "pourcentage_libre": round(100 * disque.free / disque.total, 1)}
    except OSError:
        espace = None
    taille_base = db.scalar(text("SELECT pg_database_size(current_database())"))
    return {"taches": taches, "disque": espace, "taille_base": taille_base,
            "verifie_le": maintenant.isoformat(), "aujourd_hui": date.today().isoformat()}
