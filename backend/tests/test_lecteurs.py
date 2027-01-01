"""Sprint 9 : comptes en lecture seule pour un cabinet d'audit ou comptable (D29 à D32, sans double
authentification depuis le 27/10/2026)."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import cli
from app.api.deps import ECRITURES_PERMISES_LECTEUR, LECTURES_PERMISES_LECTEUR
from app.main import ROUTES_PUBLIQUES, app
from tests.conftest import MOT_DE_PASSE, besoin_db


@pytest.fixture
def lecteur(db_vide):
    from app.core.security import hacher
    with db_vide.begin() as c:
        c.execute(text("INSERT INTO app_user (username, password_hash, role, expires_at, organisation) "
                       "VALUES ('cabinet', :h, 'lecteur', :fin, 'Cabinet Test')"),
                  {"h": hacher(MOT_DE_PASSE), "fin": datetime.now(UTC) + timedelta(days=90)})
    return "cabinet"


@pytest.fixture
def client_lecteur(client, lecteur):
    reponse = client.post("/api/auth/login", json={"username": lecteur, "password": MOT_DE_PASSE})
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
def test_connexion_par_mot_de_passe_seul(client, lecteur, db_vide):
    mauvais = client.post("/api/auth/login", json={"username": lecteur, "password": "mauvais"})
    assert mauvais.status_code == 401 and mauvais.json()["detail"] == "Identifiant ou mot de passe incorrect."
    reponse = client.post("/api/auth/login", json={"username": lecteur, "password": MOT_DE_PASSE})
    assert reponse.status_code == 200 and reponse.json()["role"] == "lecteur"
    with db_vide.connect() as c:
        colonnes = set(c.execute(text("SELECT column_name FROM information_schema.columns "
                                      "WHERE table_name = 'app_user'")).scalars())
    assert not {"totp_secret_chiffre", "totp_last_step"} & colonnes


@besoin_db
def test_acces_expire_ou_revoque(client_lecteur, db_vide, monkeypatch, capsys):
    assert client_lecteur.get("/api/tableau-de-bord").status_code == 200
    with db_vide.begin() as c:
        c.execute(text("UPDATE app_user SET expires_at = now() - interval '1 minute' WHERE role = 'lecteur'"))
    assert client_lecteur.get("/api/tableau-de-bord").status_code == 401  # session en cours coupée
    reponse = client_lecteur.post("/api/auth/login", json={"username": "cabinet", "password": MOT_DE_PASSE})
    assert reponse.status_code == 401 and "expiré" in reponse.json()["detail"]

    assert cli.main(["prolonger-lecteur", "--username", "cabinet",
                     "--expire", f"{datetime.now(UTC) + timedelta(days=30):%Y-%m-%d}"]) == 0
    assert client_lecteur.post("/api/auth/login", json={"username": "cabinet",
                                                        "password": MOT_DE_PASSE}).status_code == 200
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
    assert "créé, valable jusqu'au" in capsys.readouterr().out
    with db_vide.connect() as c:
        compte = c.execute(text("SELECT role, organisation FROM app_user WHERE username = 'cabinet-x'")).one()
    assert tuple(compte) == ("lecteur", "Cabinet X")

    from fastapi.testclient import TestClient
    client = TestClient(app)
    assert client.post("/api/auth/login", json={"username": "cabinet-x",
                                                "password": "Mot-de-passe-cabinet-2026"}).status_code == 200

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
def test_base_refuse_un_lecteur_sans_expiration(db_vide):
    with pytest.raises(IntegrityError), db_vide.begin() as c:
        c.execute(text("INSERT INTO app_user (username, password_hash, role) VALUES ('x', 'h', 'lecteur')"))


@besoin_db
@pytest.mark.parametrize("nature", ["capture_presence", "import"])
def test_capture_et_fichier_d_import_introuvables_pour_le_lecteur(client_lecteur, db_vide, nature):
    """D29 et audit F03 : ni les captures de la caméra, ni les CSV d'import d'origine (contacts de voyageurs)."""
    with db_vide.begin() as c:
        c.execute(text("INSERT INTO document (kind, storage_key, original_filename, mime_type, size_bytes, sha256) "
                       "VALUES (:nature, 'x', 'fichier.bin', 'application/octet-stream', 1, repeat('0', 64))"),
                  {"nature": nature})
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
    assert len(cree["mot_de_passe"]) == 23 and set(cree) == {"compte", "mot_de_passe"}
    assert notifications == ["Accès en lecture seule créé : cabinet-y"]
    # Affiché une seule fois : la liste ne renvoie pas le mot de passe
    liste = connecte.get("/api/comptes/lecteurs").json()
    assert [c["username"] for c in liste] == ["cabinet-y"] and "mot_de_passe" not in liste[0]

    cabinet = TestClient(app)
    connexion = cabinet.post("/api/auth/login", json={"username": "cabinet-y", "password": cree["mot_de_passe"]})
    assert connexion.status_code == 200 and connexion.json()["role"] == "lecteur"
    cabinet.headers["X-CSRF-Token"] = connexion.json()["csrf_token"]
    assert cabinet.get("/api/comptes-rendus").status_code == 200
    assert cabinet.get("/api/comptes/lecteurs").status_code == 403
    assert cabinet.post("/api/comptes/lecteurs", json={**demande, "username": "autre",
                                                       "mot_de_passe": cree["mot_de_passe"]}).status_code == 403

    # Refus motivés : doublon, date au-delà d'un an, identifiant invalide
    for refus in ({**demande, "mot_de_passe": MOT_DE_PASSE},
                  {**demande, "username": "z1", "mot_de_passe": MOT_DE_PASSE},
                  {**demande, "username": "ancien-lecteur-1-x", "mot_de_passe": MOT_DE_PASSE},  # préfixe réservé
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


@besoin_db
def test_reactivation_et_nouveau_mot_de_passe(connecte, db_vide, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import comptes as api_comptes
    notifications = []
    monkeypatch.setattr(api_comptes, "notifier", lambda sujet, corps: notifications.append(sujet) or "envoyée")
    dans_30_jours = f"{datetime.now(UTC) + timedelta(days=30):%Y-%m-%d}"
    cree = connecte.post("/api/comptes/lecteurs", json={"username": "amzath", "organisation": "Cabinet",
                                                        "dernier_jour": dans_30_jours, "mot_de_passe": MOT_DE_PASSE})
    identifiant = cree.json()["compte"]["id"]
    connecte.post(f"/api/comptes/lecteurs/{identifiant}/revoquer")
    # Recréer sous le même identifiant est refusé : il faut réactiver
    assert connecte.post("/api/comptes/lecteurs", json={"username": "amzath", "dernier_jour": dans_30_jours,
                                                        "mot_de_passe": MOT_DE_PASSE}).status_code == 422

    dans_60_jours = f"{datetime.now(UTC) + timedelta(days=60):%Y-%m-%d}"
    assert connecte.post(f"/api/comptes/lecteurs/{identifiant}/reactiver",
                         json={"dernier_jour": dans_60_jours, "mot_de_passe": "mauvais"}).status_code == 400
    reactive = connecte.post(f"/api/comptes/lecteurs/{identifiant}/reactiver",
                             json={"dernier_jour": dans_60_jours, "mot_de_passe": MOT_DE_PASSE}).json()
    assert reactive["compte"]["actif"] is True and reactive["compte"]["dernier_jour"] == dans_60_jours
    assert reactive["mot_de_passe"] != cree.json()["mot_de_passe"]

    cabinet = TestClient(app)
    ancien = {"username": "amzath", "password": cree.json()["mot_de_passe"]}
    assert cabinet.post("/api/auth/login", json=ancien).status_code == 401  # l'ancien mot de passe ne sert plus
    assert cabinet.post("/api/auth/login", json={**ancien, "password": reactive["mot_de_passe"]}).status_code == 200
    assert cabinet.get("/api/comptes-rendus").status_code == 200

    # Compte actif : nouveau mot de passe, la session en cours est fermée
    nouveau = connecte.post(f"/api/comptes/lecteurs/{identifiant}/reactiver",
                            json={"dernier_jour": dans_60_jours, "mot_de_passe": MOT_DE_PASSE}).json()
    assert cabinet.get("/api/comptes-rendus").status_code == 401
    assert notifications == ["Accès en lecture seule créé : amzath", "Accès en lecture seule réactivé : amzath",
                             "Nouveau mot de passe : amzath"]
    with db_vide.connect() as c:
        journal = c.execute(text("SELECT coalesce(string_agg(before::text || after::text, ''), '') FROM audit_log"))
        assert nouveau["mot_de_passe"] not in journal.scalar()
        actions = c.execute(text("SELECT action FROM audit_log WHERE action LIKE 'lecteur_%' ORDER BY id"))
        assert list(actions.scalars()) == ["lecteur_cree", "lecteur_revoque", "lecteur_reactive",
                                           "lecteur_nouveau_mot_de_passe"]


@besoin_db
def test_lecteur_en_liste_blanche(client_lecteur):
    """Toute route de lecture absente de la liste blanche est refusée : une route ajoutée plus tard reste fermée
    au cabinet tant qu'elle n'y est pas inscrite. Et chaque entrée de la liste correspond à une route existante."""
    utilisees = set()
    for chemin_modele, methodes in app.openapi()["paths"].items():
        if "get" not in methodes or chemin_modele in ROUTES_PUBLIQUES:
            continue
        chemin = re.sub(r"\{[^}]+\}", "1", chemin_modele)
        if chemin_modele == "/api/exports/{jeu}/{format_fichier}":
            chemin = "/api/exports/internet/csv"  # le seul export interdit ; les autres sont vérifiés ailleurs
        motifs = [m for m in LECTURES_PERMISES_LECTEUR if m.fullmatch(chemin)]
        utilisees.update(m.pattern for m in motifs)
        if not motifs:
            reponse = client_lecteur.get(chemin)
            assert reponse.status_code == 403, f"GET {chemin_modele} répond {reponse.status_code} au lecteur"
    exports = r"/api/exports/(depenses|sejours|comptes-rendus|mensuel|points)/(csv|xlsx)"
    assert {m.pattern for m in LECTURES_PERMISES_LECTEUR} - utilisees == {exports}
    assert client_lecteur.get("/api/imports").status_code == 403
    assert client_lecteur.get("/api/exports/sejours/csv").status_code == 200
