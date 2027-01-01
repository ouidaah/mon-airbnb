"""Relevé Isocel dans la messagerie (lecture seule) et rapprochement avec les comptes rendus (Sprint 6, D17-D18).

Les messages sont synthétiques mais reproduisent le format réel (HTML us-ascii avec apostrophes Windows, en-têtes
d'authentification de Gmail) ; les dates et expirations sont celles du document 11.
"""

import imaplib
from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest
from sqlalchemy.orm import Session

from app.services import anomalies, internet
from tests.conftest import besoin_db
from tests.test_api_metier import _importer

pytestmark = besoin_db
AUJOURD_HUI = date(2026, 10, 23)
# (date de l'e-mail en UTC, « illimité jusqu'au » tel qu'écrit par Isocel)
RECHARGES = [
    ("2025-09-15 08:25", "Sep 30 2025  5:22PM"), ("2025-10-10 09:30", "Nov 10 2025  9:57AM"),
    ("2025-11-20 13:59", "Dec 20 2025  2:57PM"), ("2025-12-28 16:12", "Jan 24 2026  3:19PM"),
    ("2026-01-25 11:26", "Feb 25 2026 12:23PM"), ("2026-02-25 12:22", "Mar 25 2026  1:21PM"),
    ("2026-03-25 16:13", "Apr 25 2026  5:12PM"), ("2026-04-25 20:59", "May 25 2026  9:57PM"),
    ("2026-05-18 15:30", "Jun 25 2026  9:57PM"), ("2026-07-06 17:07", "Aug  6 2026  6:04PM"),
    ("2026-08-07 18:34", "Sep  7 2026  7:33PM"), ("2026-08-29 18:35", "Oct  7 2026  7:33PM"),
    ("2026-10-16 21:31", "Nov 16 2026 10:29PM"),
]
PAIEMENTS_EN_LIGNE = ["2025-12-24 14:19", "2026-01-25 11:23"]
# Les 8 fichiers .eml transmis au départ : 5 rechargements y manquaient
FICHIERS_EML = {"2025-09-15", "2025-10-10", "2025-12-28", "2026-03-25", "2026-04-25", "2026-07-06", "2026-08-07",
                "2026-08-29"}


def _date_rfc(le: str) -> str:
    return datetime.strptime(le, "%Y-%m-%d %H:%M").strftime("%a, %d %b %Y %H:%M:%S -0000")


def _message(expediteur: str, sujet: str, le: str, corps: bytes, ident: str, authentifie=True) -> bytes:
    domaine = expediteur.rpartition("@")[2]
    auth = (f"Authentication-Results: mx.google.com;\r\n       dkim=pass header.i=@{domaine} header.s=dkim;\r\n"
            f"       spf=pass smtp.mailfrom={expediteur};\r\n       dmarc=pass header.from={domaine}\r\n"
            ) if authentifie else \
        f"Authentication-Results: mx.google.com;\r\n dkim=none;\r\n spf=softfail smtp.mailfrom=x@{domaine}\r\n"
    return (auth + f"From: {expediteur}\r\nTo: proprietaire@example.org\r\nSubject: {sujet}\r\n"
            f"Date: {_date_rfc(le)}\r\nMessage-ID: <{ident}@mx.example>\r\nMIME-Version: 1.0\r\n"
            "Content-Type: multipart/alternative; boundary=\"b\"\r\n\r\n--b\r\nContent-Type: text/plain\r\n\r\n\r\n"
            "--b\r\nContent-Type: text/html; charset=\"us-ascii\"\r\nContent-Transfer-Encoding: 8bit\r\n\r\n"
            ).encode() + corps + b"\r\n--b--\r\n"


def confirmation(le: str, jusqu: str, *, authentifie=True, expediteur=internet.ISOCEL, ident=None) -> bytes:
    corps = (b"<html><body>\r\nCher client,\r\n<br><br>\r\nVotre compte 7000014198 vient d\x92&eacute;tre "
             b"recharg&eacute; de 15000.0000 FCFA.\r\nProfitez de l'Internet Haut D&eacute;bit en illimit&eacute; "
             b"jusqu'au " + jusqu.encode() + b".\r\n<br>\r\nBesoin d\x92aide?  Appelez-nous au 72 27.\r\n"
             b"</body></html>")
    return _message(expediteur, "Confirmation de rechargement du compte", le, corps,
                    ident or "r" + le.replace(" ", "").replace(":", "").replace("-", ""), authentifie)


def paiement(le: str) -> bytes:
    corps = b"<p>Bonjour!</p><p>Vous avez effectu&eacute; un paiement sur ISOCEL SA. Voici votre re&ccedil;u.</p>"
    return _message(internet.FEDAPAY, "Confirmation de paiement", le, corps, "p" + le.replace(" ", "").replace(":", ""))


def alerte_expiration() -> bytes:
    corps = b"<html><body>ISOCEL vous informe que votre abonnement expire le 2026-10-07 19:33:52.</body></html>"
    return _message(internet.ISOCEL, "Expiration Alert", "2026-09-30 05:11", corps, "alerte")


def boite(selection=None, extra=()) -> list[bytes]:
    retenues = [r for r in RECHARGES if selection is None or r[0][:10] in selection]
    return [confirmation(le, jusqu) for le, jusqu in retenues] + [paiement(p) for p in PAIEMENTS_EN_LIGNE] \
        + [alerte_expiration(), *extra]


def _relever(db_vide, bruts):
    with Session(db_vide) as db:
        bilan = internet.relever(db, source=lambda: bruts)
        db.commit()
    return bilan


def _rapprochement(db_vide):
    with Session(db_vide) as db:
        return internet.rapprochement(db, AUJOURD_HUI)


# --- Lecture des messages -------------------------------------------------------------------------------------

def test_lecture_d_une_confirmation_au_format_reel():
    r = internet.lire_rechargement(confirmation("2026-08-29 18:35", "Oct  7 2026  7:33PM"))
    assert (r.compte, r.montant) == ("7000014198", D("15000.00"))
    assert r.le == datetime(2026, 8, 29, 18, 35, tzinfo=UTC)
    assert r.jusqu_au.isoformat() == "2026-10-07T19:33:00+01:00"


def test_messages_non_authentifies_ou_d_un_autre_expediteur_ignores():
    assert internet.lire_rechargement(confirmation("2026-08-29 18:35", "Oct  7 2026  7:33PM",
                                                   authentifie=False)) is None
    # adresse proche de celle d'Isocel, mais d'un autre domaine
    assert internet.lire_rechargement(confirmation("2026-08-29 18:35", "Oct  7 2026  7:33PM",
                                                   expediteur="sys-ara@isoceltelecom.net.example.com")) is None
    assert internet.lire_rechargement(alerte_expiration()) is None


def test_un_resultat_d_authentification_forge_par_l_expediteur_ne_compte_pas():
    brut = confirmation("2026-08-29 18:35", "Oct  7 2026  7:33PM", authentifie=False)
    forge = b"Authentication-Results: autre.example; dkim=pass header.i=@isoceltelecom.net\r\n" + brut
    assert internet.lire_rechargement(forge) is None


def test_un_faux_resultat_mx_google_com_place_apres_celui_de_gmail_ne_compte_pas():
    """Audit F02 : un faux « mx.google.com; dkim=pass » recopié par l'expéditeur, alors que Gmail a écrit dkim=none."""
    brut = confirmation("2026-08-29 18:35", "Oct  7 2026  7:33PM", authentifie=False)
    entetes, _, corps = brut.partition(b"\r\n\r\n")
    faux = b"Authentication-Results: mx.google.com; dkim=pass header.i=@isoceltelecom.net header.s=dkim"
    assert internet.lire_rechargement(entetes + b"\r\n" + faux + b"\r\n\r\n" + corps) is None


# --- Relevé ---------------------------------------------------------------------------------------------------

def test_releve_complet_rejouable_sans_doublon(db_vide):
    _importer(db_vide)
    bilan = _relever(db_vide, boite())
    assert (bilan["nouveaux"], bilan["total"], bilan["paiements_en_ligne"]) == (13, 13, 2)
    assert _relever(db_vide, boite())["nouveaux"] == 0
    r = _rapprochement(db_vide)
    assert len(r["recharges"]) == 13
    assert [x["jour"] for x in r["recharges"] if x["paye_en_ligne"]] == ["2025-12-24", "2026-01-25"]


def test_rapprochement_reproduit_le_document_11(db_vide):
    _importer(db_vide)
    _relever(db_vide, boite())
    r = _rapprochement(db_vide)
    assert (D(r["totaux"]["declare"]), D(r["totaux"]["recharge_periode"]), r["totaux"]["nombre_periode"]) == (
        D(135000), D(150000), 10)
    assert r["depassement"] is None
    lignes = {x["numero"]: x for x in r["comptes_rendus"]}
    assert lignes[1]["rechargements"] == ["2025-10-10"] and D(lignes[1]["declare"]) == 0
    assert lignes[9]["rechargements"] == [] and D(lignes[9]["declare"]) == 15000
    assert D(lignes[10]["declare"]) == 30000
    coupures = [(c["du"], c["au"], c["jours"]) for c in r["coupures"]]
    assert ("2025-12-20", "2025-12-24", 4) in coupures  # paiement en ligne du 24/12, confirmation reçue le 28/12
    assert ("2026-06-25", "2026-07-06", 11) in coupures and ("2026-10-07", "2026-10-16", 9) in coupures
    assert not any(c["en_cours"] for c in r["coupures"])  # rechargé jusqu'au 16/11/2026
    with Session(db_vide) as db:
        anomalies.detecter(db, AUJOURD_HUI)
        db.commit()
        assert not [a for a in anomalies.candidats(db, AUJOURD_HUI) if a.rule_key == "internet"]


def test_releve_incomplet_signale_un_point_a_verifier(db_vide):
    """Avec les seuls 8 fichiers .eml du départ, le contrôle cumulé relève l'écart (sans parler de fraude)."""
    _importer(db_vide)
    _relever(db_vide, boite(FICHIERS_EML))
    with Session(db_vide) as db:
        point = [a for a in anomalies.candidats(db, AUJOURD_HUI) if a.rule_key == "internet"]
    assert len(point) == 1 and point[0].severity == "a_verifier"
    assert "fraude" not in point[0].message.lower()
    assert point[0].amount == D(30000)  # écart cumulé maximal (n°8 à 10 : 4 mois déclarés, 2 rechargés)


def test_sans_releve_aucun_point_internet(db_vide):
    _importer(db_vide)
    with Session(db_vide) as db:
        assert not [a for a in anomalies.candidats(db, AUJOURD_HUI) if a.rule_key == "internet"]


# --- Messagerie : lecture seule, erreurs ----------------------------------------------------------------------

class FausseMessagerie:
    """Simule imaplib.IMAP4_SSL et refuse toute commande susceptible de modifier la boîte."""

    def __init__(self, messages, refuser_connexion=False):
        self.messages, self.refuser, self.commandes = messages, refuser_connexion, []

    def __call__(self, hote, port, ssl_context=None, timeout=None):
        self.commandes.append(("connexion", hote, port))
        return self

    def login(self, utilisateur, mot_de_passe):
        if self.refuser:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        return "OK", [b""]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"']

    def select(self, dossier, readonly=False):
        assert readonly is True, "le dossier doit être ouvert en lecture seule (EXAMINE)"
        self.commandes.append(("select", dossier))
        return "OK", [b"1"]

    def uid(self, commande, *args):
        self.commandes.append((commande, *args))
        if commande == "SEARCH":
            expediteur = args[-1].strip('"')
            uids = [str(i).encode() for i, (exp, _) in enumerate(self.messages, 1) if exp == expediteur]
            return "OK", [b" ".join(uids)]
        if commande == "FETCH":
            assert args[1] == "(BODY.PEEK[])", "lecture sans marquer le message comme lu"
            return "OK", [(b"1 (BODY[] {1}", self.messages[int(args[0]) - 1][1]), b")"]
        raise AssertionError(f"commande interdite : {commande}")

    def store(self, *args):
        raise AssertionError("STORE interdit")

    def expunge(self):
        raise AssertionError("EXPUNGE interdit")

    def logout(self):
        self.commandes.append(("logout",))


@pytest.fixture
def messagerie(monkeypatch):
    from app.core import config
    monkeypatch.setenv("SMTP_USER", "proprietaire@example.org")
    monkeypatch.setenv("SMTP_PASSWORD", "mot-de-passe-application")
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()


def test_messagerie_ouverte_en_lecture_seule_et_limitee_aux_deux_expediteurs(messagerie):
    fausse = FausseMessagerie([(internet.ISOCEL, confirmation("2026-08-29 18:35", "Oct  7 2026  7:33PM")),
                               ("ami@example.org", b"From: ami@example.org\r\n\r\nprive"),
                               (internet.FEDAPAY, paiement("2026-01-25 11:23"))])
    bruts = internet.messages_imap(fabrique=fausse)
    assert len(bruts) == 2 and all(b"prive" not in b for b in bruts)
    assert ("select", '"[Gmail]/Tous les messages"') in fausse.commandes
    recherches = [c for c in fausse.commandes if c[0] == "SEARCH"]
    assert [c[-1] for c in recherches] == [f'"{internet.ISOCEL}"', f'"{internet.FEDAPAY}"']
    assert fausse.commandes[-1] == ("logout",)


def test_mot_de_passe_refuse_message_clair_sans_effacer(db_vide, messagerie):
    _importer(db_vide)
    _relever(db_vide, boite())
    fausse = FausseMessagerie([], refuser_connexion=True)
    with Session(db_vide) as db, pytest.raises(internet.ReleveImpossible, match="mot de passe d'application"):
        internet.relever(db, source=lambda: internet.messages_imap(fabrique=fausse))
    assert len(_rapprochement(db_vide)["recharges"]) == 13


def test_messagerie_non_configuree(db_vide, monkeypatch):
    from app.core import config
    monkeypatch.setenv("SMTP_USER", "")
    config.get_settings.cache_clear()
    with Session(db_vide) as db, pytest.raises(internet.ReleveImpossible, match="non configurée"):
        internet.relever(db)
    config.get_settings.cache_clear()


def test_api_internet(connecte, db_vide):
    _importer(db_vide)
    _relever(db_vide, boite())
    r = connecte.get("/api/internet").json()
    assert len(r["recharges"]) == 13 and r["dernier_releve"] is None
