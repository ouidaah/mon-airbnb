"""Critères d'acceptation 1 à 4 du Sprint 1 : accès, CSRF, blocage, mots de passe."""

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.main import ROUTES_PUBLIQUES, app
from tests.conftest import MOT_DE_PASSE, besoin_db

pytestmark = besoin_db


def test_toutes_les_routes_sont_protegees(client):
    # Inventaire par le schéma OpenAPI (public et stable) : FastAPI n'expose plus les routes incluses dans app.routes
    verifiees = 0
    for chemin_modele, methodes in app.openapi()["paths"].items():
        if chemin_modele in ROUTES_PUBLIQUES:
            continue
        chemin = re.sub(r"\{[^}]+\}", "1", chemin_modele)
        for methode in methodes:
            reponse = client.request(methode.upper(), chemin)
            assert reponse.status_code == 401, f"{methode} {chemin_modele} répond {reponse.status_code} sans session"
            verifiees += 1
    assert verifiees >= 60


def test_modification_sans_jeton_csrf_refusee(connecte):
    jeton = connecte.headers.pop("X-CSRF-Token")
    assert connecte.post("/api/fournisseurs", json={"name": "Plombier"}).status_code == 403
    connecte.headers["X-CSRF-Token"] = "faux"
    assert connecte.post("/api/fournisseurs", json={"name": "Plombier"}).status_code == 403
    connecte.headers["X-CSRF-Token"] = jeton
    assert connecte.post("/api/fournisseurs", json={"name": "Plombier"}).status_code == 201


def test_blocage_apres_cinq_echecs_meme_avec_le_bon_mot_de_passe(client, admin, db_vide):
    for _ in range(5):
        assert client.post("/api/auth/login", json={"username": admin, "password": "mauvais"}).status_code == 401
    reponse = client.post("/api/auth/login", json={"username": admin, "password": MOT_DE_PASSE})
    assert reponse.status_code == 429
    assert "Réessayez" in reponse.json()["detail"]
    with db_vide.connect() as c:
        assert c.execute(text("SELECT count(*) FROM login_attempt WHERE NOT succeeded")).scalar() == 5
        assert c.execute(text("SELECT count(*) FROM audit_log WHERE action = 'connexion_bloquee'")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM audit_log WHERE action = 'connexion_echec'")).scalar() == 5
    # Une minute plus tard (premier palier), le bon mot de passe est de nouveau accepté
    with db_vide.begin() as c:
        c.execute(text("UPDATE login_attempt SET at = at - interval '2 minutes'"))
    assert client.post("/api/auth/login", json={"username": admin, "password": MOT_DE_PASSE}).status_code == 200


def test_identifiant_inconnu_meme_reponse(client, admin):
    reponse = client.post("/api/auth/login", json={"username": "inconnu", "password": "x"})
    assert (reponse.status_code, reponse.json()["detail"]) == (401, "Identifiant ou mot de passe incorrect.")


def test_mot_de_passe_jamais_en_clair(connecte, db_vide):
    with db_vide.connect() as c:
        stocke = c.execute(text("SELECT password_hash FROM app_user")).scalar()
        journal = c.execute(text("SELECT coalesce(string_agg(before::text || after::text, ''), '') FROM audit_log"))
        assert MOT_DE_PASSE not in journal.scalar()
    assert stocke.startswith("$argon2id$") and MOT_DE_PASSE not in stocke


def test_cookie_de_session_httponly_samesite_strict(client, admin):
    reponse = client.post("/api/auth/login", json={"username": admin, "password": MOT_DE_PASSE})
    cookie = reponse.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie


def test_session_expiree_apres_inactivite(connecte, db_vide):
    assert connecte.get("/api/auth/session").status_code == 200
    with db_vide.begin() as c:
        c.execute(text("UPDATE user_session SET last_seen_at = :t"), {"t": datetime.now(UTC) - timedelta(hours=1)})
    assert connecte.get("/api/auth/session").status_code == 401


def test_deconnexion_revoque_la_session(connecte):
    assert connecte.post("/api/auth/logout").status_code == 204
    assert connecte.get("/api/logement").status_code == 401


def test_changement_de_mot_de_passe(connecte):
    faible = connecte.post("/api/auth/mot-de-passe", json={"actuel": MOT_DE_PASSE, "nouveau": "court"})
    assert faible.status_code == 422
    assert connecte.post("/api/auth/mot-de-passe",
                         json={"actuel": "faux", "nouveau": "Nouveau-mot-de-passe-2026"}).status_code == 400
    assert connecte.post("/api/auth/mot-de-passe",
                         json={"actuel": MOT_DE_PASSE, "nouveau": "Nouveau-mot-de-passe-2026"}).status_code == 204
