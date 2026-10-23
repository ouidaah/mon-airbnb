"""Journal des tâches planifiées, notifications au propriétaire seul, page Santé (Sprint 6, D20)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cli
from app.models import TaskRun
from app.services import taches
from tests.conftest import besoin_db

pytestmark = besoin_db
PROPRIETAIRE = "proprietaire@example.org"


@pytest.fixture
def messagerie(monkeypatch, db_vide):
    from app.core import config
    for cle, valeur in {"SMTP_USER": PROPRIETAIRE, "SMTP_PASSWORD": "mot-de-passe-application",
                        "RELANCE_DESTINATAIRE": "Conciergerie <conciergerie@example.org>"}.items():
        monkeypatch.setenv(cle, valeur)
    config.get_settings.cache_clear()
    envoyes = []
    monkeypatch.setattr("app.services.relances._envoyer_smtp", envoyes.append)
    yield envoyes
    config.get_settings.cache_clear()


def test_echec_notifie_au_proprietaire_seul_une_fois_par_jour(db_vide, messagerie):
    with Session(db_vide) as db:
        taches.enregistrer(db, "sauvegarde", "erreur", "pg_dump : disque plein")
        taches.enregistrer(db, "sauvegarde", "erreur", "pg_dump : disque plein")
        db.commit()
    assert len(messagerie) == 1
    message = messagerie[0]
    assert message["To"] == PROPRIETAIRE and message["Cc"] is None
    assert "conciergerie" not in str(message).lower()
    assert "Échec : Sauvegarde" in message["Subject"] and "disque plein" in message.get_content()


def test_succes_non_notifie(db_vide, messagerie):
    with Session(db_vide) as db:
        taches.enregistrer(db, "internet", "ok", "13 rechargements")
        db.commit()
    assert messagerie == []


def test_nouveaux_points_importants_notifies(messagerie):
    taches.notifier_anomalies(["Doublon probable : Ménage"])
    assert len(messagerie) == 1 and "Doublon probable" in messagerie[0].get_content()
    assert "Rien n'a été envoyé à la conciergerie" in messagerie[0].get_content()
    assert taches.notifier_anomalies([]) is None and len(messagerie) == 1


def test_sauvegarde_signalee_par_le_script(db_vide, messagerie, capsys):
    assert cli.main(["signaler-tache", "sauvegarde", "erreur", "échec de pg_dump (code 1)"]) == 0
    with Session(db_vide) as db:
        run = db.scalar(select(TaskRun))
    assert (run.task, run.status) == ("sauvegarde", "erreur")
    assert run.details["notification"] == "notification envoyée" and len(messagerie) == 1


def test_tache_en_echec_journalisee_et_signalee_a_cron(db_vide, messagerie, monkeypatch):
    def plantage(db, **_):
        raise RuntimeError("base injoignable")
    monkeypatch.setattr("app.services.anomalies.detecter", plantage)
    assert cli.main(["detecter-anomalies"]) == 1
    with Session(db_vide) as db:
        run = db.scalar(select(TaskRun))
    assert run.status == "erreur" and "base injoignable" in run.message and len(messagerie) == 1


def test_synchronisation_calendrier_journalisee(db_vide, messagerie, monkeypatch):
    """Régression : le résultat de la synchronisation était lu après fermeture de la session (DetachedInstanceError)."""
    from app.models import CalendarSync
    from app.services.comptes_rendus import logement

    def synchroniser(db, origine):
        synchro = CalendarSync(property_id=logement(db).id, status="ok", message="1 événement(s) lus", origin=origine)
        db.add(synchro)
        db.flush()
        return synchro
    monkeypatch.setattr("app.services.calendrier.synchroniser", synchroniser)
    assert cli.main(["synchroniser-calendrier"]) == 0
    with Session(db_vide) as db:
        run = db.scalar(select(TaskRun))
    assert (run.task, run.status, run.message) == ("calendrier", "ok", "1 événement(s) lus")
    assert messagerie == []


def test_sauvegarde_en_retard_signalee_par_le_controle_quotidien(db_vide, messagerie):
    """Si la sauvegarde n'a pas pu se signaler (serveur arrêté…), le contrôle de 6 h 30 le remarque."""
    with Session(db_vide) as db:
        db.add(TaskRun(task="sauvegarde", status="ok", message="ok",
                       started_at=datetime.now(UTC) - timedelta(hours=30)))
        db.commit()
        assert taches.verifier_retards(db) == "notification envoyée"
    assert "Sauvegarde de la base" in messagerie[0].get_content()


def test_page_sante(connecte, db_vide):
    maintenant = datetime.now(UTC)
    with Session(db_vide) as db:
        db.add_all([TaskRun(task="sauvegarde", status="ok", message="ok", started_at=maintenant - timedelta(hours=3)),
                    TaskRun(task="calendrier", status="ok", message="ok", started_at=maintenant - timedelta(days=3)),
                    TaskRun(task="internet", status="erreur", message="relevé impossible",
                            started_at=maintenant - timedelta(hours=1))])
        db.commit()
    etats = {t["cle"]: t["etat"] for t in connecte.get("/api/sante").json()["taches"]}
    assert etats == {"sauvegarde": "ok", "calendrier": "en_retard", "internet": "erreur", "anomalies": "jamais",
                     "relance": "jamais", "rapport": "jamais", "rappel_presence": "jamais"}
