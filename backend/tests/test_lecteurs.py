"""Sprint 9 : comptes en lecture seule pour un cabinet d'audit ou comptable (D29 à D32)."""

import base64
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import cli
from app.api.deps import ECRITURES_PERMISES_LECTEUR
from app.core import totp
from app.main import ROUTES_PUBLIQUES, app
from tests.conftest import MOT_DE_PASSE, besoin_db

SECRET = base64.b32encode(b"cle-totp-des-tests-1").decode()  # clé TOTP de test, dérivée d'un texte connu


def test_totp_vecteur_de_la_rfc_6238():
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp.code(secret, totp.pas_courant(59)) == "287082"  # 94287082 sur 8 chiffres
    assert totp.code(secret, totp.pas_courant(1111111109)) == "081804"
    assert totp.verifier(secret, "287 082", None, instant=59 + 30) == 1  # un pas de retard toléré
    assert totp.verifier(secret, "287082", 1, instant=59) is None  # code déjà utilisé
    assert totp.verifier(secret, "287082", None, instant=59 + 90) is None  # trop ancien
    assert totp.lien_application(secret, "cabinet-x").startswith("otpauth://totp/Mon%20Airbnb:cabinet-x?secret=")


def _code(decalage_pas: int = 0) -> str:
    return totp.code(SECRET, totp.pas_courant() + decalage_pas)


@pytest.fixture
def lecteur(db_vide):
    from app.core.security import hacher
    with db_vide.begin() as c:
        c.execute(text("INSERT INTO app_user (username, password_hash, role, expires_at, totp_secret_chiffre, "
                       "organisation) VALUES ('cabinet', :h, 'lecteur', :fin, :s, 'Cabinet Test')"),
                  {"h": hacher(MOT_DE_PASSE), "fin": datetime.now(UTC) + timedelta(days=90),
                   "s": totp.chiffrer(SECRET)})
    return "cabinet"


@pytest.fixture
def client_lecteur(client, lecteur):
    reponse = client.post("/api/auth/login", json={"username": lecteur, "password": MOT_DE_PASSE, "code": _code()})
    assert reponse.status_code == 200, reponse.text
    assert (reponse.json()["role"], reponse.json()["organisation"]) == ("lecteur", "Cabinet Test")
    client.headers["X-CSRF-Token"] = reponse.json()["csrf_token"]
    return client


@besoin_db
def test_toute_modification_refusee_au_lecteur(client_lecteur, db_vide):
    refusees = 0
    for chemin_modele, methodes in app.openapi()["paths"].items():
        if chemin_modele in ROUTES_PUBLIQUES or chemin_modele in ECRITURES_PERMISES_LECTEUR:
            continue
        chemin = re.sub(r"\{[^}]+\}", "1", chemin_modele)
        for methode in methodes:
            if methode.upper() == "GET":
                continue
            reponse = client_lecteur.request(methode.upper(), chemin, json={})
            assert reponse.status_code == 403, f"{methode} {chemin_modele} répond {reponse.status_code} au lecteur"
            assert "lecture seule" in reponse.json()["detail"]
            refusees += 1
    assert refusees >= 30
    with db_vide.connect() as c:
        assert c.execute(text("SELECT count(*) FROM audit_log WHERE action = 'lecteur_refus'")).scalar() == refusees
        # Rien n'a été créé : aucune action métier au journal, seulement la connexion et les refus
        actions = set(c.execute(text("SELECT DISTINCT action FROM audit_log")).scalars())
        assert actions == {"connexion", "lecteur_refus"}


@besoin_db
def test_lectures_permises_et_donnees_privees_masquees(client_lecteur):
    for chemin in ("/api/tableau-de-bord", "/api/comptes-rendus", "/api/depenses", "/api/reservations",
                   "/api/conciergerie/solde", "/api/conciergerie/regularisation", "/api/contrat", "/api/anomalies",
                   "/api/calendrier/mois?mois=2026-09", "/api/exports/depenses/csv", "/api/exports/points/xlsx",
                   "/api/rapports/mensuel?mois=2026-09", "/api/auth/session"):
        assert client_lecteur.get(chemin).status_code == 200, chemin
    for chemin in ("/api/presence/synthese", "/api/presence/mois?mois=2026-09", "/api/internet", "/api/sante",
                   "/api/exports/internet/csv", "/api/calendrier/synchronisation", "/api/comptes/lecteurs"):
        assert client_lecteur.get(chemin).status_code == 403, chemin


@besoin_db
def test_anomalies_de_presence_et_internet_masquees(client_lecteur, connecte_proprietaire, db_vide):
    with db_vide.begin() as c:
        for regle in ("presence", "internet", "solde"):
            c.execute(text("INSERT INTO anomaly (property_id, rule_key, fingerprint, severity, title, message, "
                           "data_hash) SELECT id, :r, :r, 'important', :r, 'm', 'h' FROM property LIMIT 1"),
                      {"r": regle})
    assert [a["regle"] for a in client_lecteur.get("/api/anomalies").json()] == ["solde"]
    export = client_lecteur.get("/api/exports/points/csv?euros=false").content.decode("utf-8-sig")
    assert export.count("\r\n") == 2  # en-tête + la seule anomalie visible
    assert {a["regle"] for a in connecte_proprietaire.get("/api/anomalies").json()} == {"presence", "internet", "solde"}


@pytest.fixture
def connecte_proprietaire(admin, lecteur):
    """Second client, connecté avec le compte du propriétaire (indépendant du client du lecteur)."""
    from fastapi.testclient import TestClient
    client = TestClient(app)
    reponse = client.post("/api/auth/login", json={"username": admin, "password": MOT_DE_PASSE})
    client.headers["X-CSRF-Token"] = reponse.json()["csrf_token"]
    return client


@besoin_db
def test_calendrier_sans_presence_pour_le_lecteur(client_lecteur):
    jours = client_lecteur.get("/api/calendrier/mois?mois=2026-09").json()["jours"]
    assert all(j["presence"] is None for j in jours)


@besoin_db
def test_proprietaire_inchange(connecte_proprietaire):
    assert connecte_proprietaire.get("/api/presence/synthese").status_code == 200
    assert connecte_proprietaire.post("/api/fournisseurs", json={"name": "Plombier"}).status_code == 201
    assert connecte_proprietaire.get("/api/auth/session").json()["role"] == "proprietaire"


@besoin_db
def test_double_authentification_exigee(client, lecteur, db_vide):
    sans_code = client.post("/api/auth/login", json={"username": lecteur, "password": MOT_DE_PASSE})
    assert sans_code.status_code == 401 and sans_code.json()["detail"]["code_requis"] is True
    faux = client.post("/api/auth/login", json={"username": lecteur, "password": MOT_DE_PASSE, "code": "000000"})
    assert faux.status_code == 401 and faux.json()["detail"]["message"] == "Code incorrect ou expiré."
    code = _code()
    assert client.post("/api/auth/login", json={"username": lecteur, "password": MOT_DE_PASSE,
                                                "code": code}).status_code == 200
    # Le même code ne sert pas deux fois (rejeu)
    assert client.post("/api/auth/login", json={"username": lecteur, "password": MOT_DE_PASSE,
                                                "code": code}).status_code == 401
    # Un mauvais mot de passe reste un échec ordinaire, sans révéler l'existence d'un code
    mauvais = client.post("/api/auth/login", json={"username": lecteur, "password": "mauvais", "code": _code(1)})
    assert mauvais.json()["detail"] == "Identifiant ou mot de passe incorrect."
    with db_vide.connect() as c:
        assert c.execute(text("SELECT totp_secret_chiffre <> :s FROM app_user WHERE username = 'cabinet'"),
                         {"s": SECRET}).scalar()
        journal = c.execute(text("SELECT coalesce(string_agg(before::text || after::text, ''), '') FROM audit_log"))
        assert SECRET not in journal.scalar()


@besoin_db
def test_acces_expire_ou_revoque(client_lecteur, db_vide, monkeypatch, capsys):
    assert client_lecteur.get("/api/tableau-de-bord").status_code == 200
    with db_vide.begin() as c:
        c.execute(text("UPDATE app_user SET expires_at = now() - interval '1 minute' WHERE role = 'lecteur'"))
    assert client_lecteur.get("/api/tableau-de-bord").status_code == 401  # session en cours coupée
    reponse = client_lecteur.post("/api/auth/login", json={"username": "cabinet", "password": MOT_DE_PASSE,
                                                           "code": _code()})
    assert reponse.status_code == 401 and "expiré" in reponse.json()["detail"]

    assert cli.main(["prolonger-lecteur", "--username", "cabinet",
                     "--expire", f"{datetime.now(UTC) + timedelta(days=30):%Y-%m-%d}"]) == 0
    assert client_lecteur.post("/api/auth/login", json={"username": "cabinet", "password": MOT_DE_PASSE,
                                                        "code": _code(1)}).status_code == 200
    assert cli.main(["revoquer-lecteur", "--username", "cabinet"]) == 0
    assert client_lecteur.get("/api/tableau-de-bord").status_code == 401
    assert "révoqué" in capsys.readouterr().out
    with db_vide.connect() as c:
        actions = c.execute(text("SELECT action FROM audit_log WHERE action LIKE 'lecteur_%' ORDER BY id")).scalars()
        assert list(actions) == ["lecteur_prolonge", "lecteur_revoque"]


@besoin_db
def test_creation_en_ligne_de_commande(db_vide, admin, monkeypatch, capsys):
    file = ["Mot-de-passe-cabinet-2026", "Mot-de-passe-cabinet-2026"]
    monkeypatch.setattr(cli.getpass, "getpass", lambda invite="": file.pop(0))
    fin = f"{datetime.now(UTC) + timedelta(days=60):%Y-%m-%d}"
    assert cli.main(["creer-lecteur", "--username", "Cabinet-X", "--expire", fin, "--organisation", "Cabinet X"]) == 0
    sortie = capsys.readouterr().out
    secret = re.search(r"clé \(saisie manuelle\) : ([A-Z2-7]+)", sortie).group(1)
    assert "otpauth://totp/" in sortie
    with db_vide.connect() as c:
        compte = c.execute(text("SELECT role, organisation FROM app_user WHERE username = 'cabinet-x'")).one()
    assert tuple(compte) == ("lecteur", "Cabinet X")

    from fastapi.testclient import TestClient
    client = TestClient(app)
    code = totp.code(secret, totp.pas_courant())
    assert client.post("/api/auth/login", json={"username": "cabinet-x", "password": "Mot-de-passe-cabinet-2026",
                                                "code": code}).status_code == 200

    # Le compte propriétaire existe déjà : create-admin reste refusé ; un lecteur ne le bloque pas
    assert cli.main(["create-admin", "--username", "autre"]) == 1
    # Dates refusées : passée, illisible, au-delà d'un an
    for expire in ("2020-01-01", "31/01/2027", f"{datetime.now(UTC) + timedelta(days=400):%Y-%m-%d}"):
        assert cli.main(["creer-lecteur", "--username", "autre", "--expire", expire]) == 1
    # create-admin --reset-password ne s'applique pas à un lecteur (il le réactiverait)
    assert cli.main(["create-admin", "--username", "cabinet-x", "--reset-password"]) == 1
    cli.main(["lister-comptes"])
    assert "cabinet-x — lecteur (Cabinet X), actif" in capsys.readouterr().out


@besoin_db
def test_base_refuse_un_lecteur_sans_expiration_ni_code(db_vide):
    with pytest.raises(IntegrityError), db_vide.begin() as c:
        c.execute(text("INSERT INTO app_user (username, password_hash, role) VALUES ('x', 'h', 'lecteur')"))


@besoin_db
def test_capture_de_presence_introuvable_pour_le_lecteur(client_lecteur, db_vide):
    with db_vide.begin() as c:
        c.execute(text("INSERT INTO document (kind, storage_key, original_filename, mime_type, size_bytes, sha256) "
                       "VALUES ('capture_presence', 'x', 'capture.png', 'image/png', 1, repeat('0', 64))"))
        identifiant = c.execute(text("SELECT id FROM document")).scalar()
    assert client_lecteur.get(f"/api/justificatifs/{identifiant}/fichier").status_code == 404


@besoin_db
def test_gestion_des_acces_depuis_l_interface(connecte, db_vide, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import comptes as api_comptes
    notifications = []
    monkeypatch.setattr(api_comptes, "notifier", lambda sujet, corps: notifications.append(sujet) or "envoyée")
    dans_90_jours = f"{datetime.now(UTC) + timedelta(days=90):%Y-%m-%d}"
    demande = {"username": "Cabinet-Y", "organisation": "Cabinet Y", "dernier_jour": dans_90_jours,
               "mot_de_passe": "mauvais"}

    # Le mot de passe du propriétaire est redemandé : une session ouverte ne suffit pas
    assert connecte.post("/api/comptes/lecteurs", json=demande).status_code == 400
    assert connecte.get("/api/comptes/lecteurs").json() == []

    reponse = connecte.post("/api/comptes/lecteurs", json={**demande, "mot_de_passe": MOT_DE_PASSE})
    assert reponse.status_code == 201, reponse.text
    cree = reponse.json()
    assert cree["compte"]["username"] == "cabinet-y" and cree["compte"]["dernier_jour"] == dans_90_jours
    assert len(cree["mot_de_passe"]) == 23 and cree["lien_totp"].startswith("otpauth://totp/")
    assert notifications == ["Accès en lecture seule créé : cabinet-y"]
    # Affichés une seule fois : la liste ne renvoie ni mot de passe ni clé
    liste = connecte.get("/api/comptes/lecteurs").json()
    assert [c["username"] for c in liste] == ["cabinet-y"] and "cle_totp" not in liste[0]

    cabinet = TestClient(app)
    connexion = cabinet.post("/api/auth/login", json={"username": "cabinet-y", "password": cree["mot_de_passe"],
                                                      "code": totp.code(cree["cle_totp"], totp.pas_courant())})
    assert connexion.status_code == 200 and connexion.json()["role"] == "lecteur"
    cabinet.headers["X-CSRF-Token"] = connexion.json()["csrf_token"]
    assert cabinet.get("/api/comptes-rendus").status_code == 200
    assert cabinet.get("/api/comptes/lecteurs").status_code == 403
    assert cabinet.post("/api/comptes/lecteurs", json={**demande, "username": "autre",
                                                       "mot_de_passe": cree["mot_de_passe"]}).status_code == 403

    # Refus motivés : doublon, date au-delà d'un an, identifiant invalide
    for refus in ({**demande, "mot_de_passe": MOT_DE_PASSE},
                  {**demande, "username": "z1", "mot_de_passe": MOT_DE_PASSE},
                  {**demande, "username": "loin", "mot_de_passe": MOT_DE_PASSE,
                   "dernier_jour": f"{datetime.now(UTC) + timedelta(days=400):%Y-%m-%d}"}):
        assert connecte.post("/api/comptes/lecteurs", json=refus).status_code == 422

    identifiant = cree["compte"]["id"]
    dans_200_jours = f"{datetime.now(UTC) + timedelta(days=200):%Y-%m-%d}"
    assert connecte.post(f"/api/comptes/lecteurs/{identifiant}/prolonger",
                         json={"dernier_jour": dans_200_jours, "mot_de_passe": "mauvais"}).status_code == 400
    prolonge = connecte.post(f"/api/comptes/lecteurs/{identifiant}/prolonger",
                             json={"dernier_jour": dans_200_jours, "mot_de_passe": MOT_DE_PASSE})
    assert prolonge.json()["dernier_jour"] == dans_200_jours

    revoque = connecte.post(f"/api/comptes/lecteurs/{identifiant}/revoquer")
    assert revoque.json()["actif"] is False and revoque.json()["revoque"] is True
    assert cabinet.get("/api/comptes-rendus").status_code == 401  # session du cabinet coupée
    assert connecte.post(f"/api/comptes/lecteurs/{identifiant}/prolonger",
                         json={"dernier_jour": dans_200_jours, "mot_de_passe": MOT_DE_PASSE}).status_code == 409
    with db_vide.connect() as c:
        actions = list(c.execute(text("SELECT action FROM audit_log WHERE action LIKE 'lecteur_%' "
                                      "OR action = 'confirmation_echec' ORDER BY id")).scalars())
        journal = c.execute(text("SELECT coalesce(string_agg(before::text || after::text, ''), '') FROM audit_log"))
        assert cree["mot_de_passe"] not in journal.scalar()
    assert actions == ["confirmation_echec", "lecteur_cree", "lecteur_refus", "lecteur_refus", "confirmation_echec",
                       "lecteur_prolonge", "lecteur_revoque"]
