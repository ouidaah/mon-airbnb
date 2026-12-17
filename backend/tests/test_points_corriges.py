"""PDF « déclaré / corrigé » par compte rendu, à adresser à la conciergerie (loyer intégré, commission recalculée)."""

import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import AuditLog, ConciergeStatement, Expense
from app.services import points_corriges
from app.services.comptes_rendus import importer_historique
from tests.conftest import besoin_db
from tests.test_regularisation import _preparer

pytestmark = besoin_db


def test_chiffres_identiques_a_la_regularisation(connecte, db_vide):
    _preparer(db_vide)
    regularisation = connecte.get("/api/conciergerie/regularisation").json()["lignes"]
    with Session(db_vide) as db:
        points = [points_corriges.point(db, ligne["statement_id"]) for ligne in regularisation]
    for p, ligne in zip(points, regularisation, strict=True):
        assert (p["loyer"], p["commission"], p["commission_corrigee"], p["ecart"]) == (
            D(ligne["loyer"]), D(ligne["commission_prise"]), D(ligne["commission_recalculee"]), D(ligne["ecart"]))
        assert p["benefice_corrige"] == p["benefice"] - p["loyer"]
        # Le loyer, payé par le propriétaire, n'est pas retenu sur sa part : seule la commission change
        assert p["part_corrigee"] == p["part"] + p["ecart"]
        assert sum(m for _, m in p["echeances"]) == p["loyer_du"]  # mois entiers, sans prorata
        assert (p["a_payer"], p["reste"]) == (p["reste_avant"] + p["loyer_du"], p["a_payer"] - p["loyer"])
    assert sum(p["ecart"] for p in points) == D(742498)
    assert sum(p["part_corrigee"] for p in points) == D(3963656)  # solde après régularisation, avant versements
    # Aucune commission tant que le loyer n'est pas payé : seul le n°10 en comporte une
    assert {p["numero"] for p in points if p["commission_corrigee"] == 0} == set(range(1, 10))


def test_loyer_d_octobre_dans_l_investissement(connecte, db_vide):
    """Accord du 11/11/2026 : loyer compté à partir du 05/11/2025, le loyer d'octobre rejoint l'investissement."""
    _preparer(db_vide)
    with db_vide.begin() as c:
        c.execute(text("UPDATE contract_terms SET rent_counted_from = DATE '2025-11-05', investment_value = 10944630"))
    r = connecte.get("/api/conciergerie/regularisation").json()
    lignes = {ligne["numero"]: ligne for ligne in r["lignes"]}
    assert [D(lignes[n]["loyer_du"]) for n in (1, 2, 3)] == [D(337500)] * 3  # un mois entier par point
    assert [D(lignes[n]["loyer"]) for n in (1, 2, 3)] == [D(337500), D(253755), D(421245)]
    assert D(lignes[1]["ecart"]) == D(67500) and D(r["totaux"]["ecart"]) == D(674999)
    # Le loyer d'octobre 2025 n'est pas « hors périodes » : il est investi ; seul reste l'échéance du 05/09/2026
    assert D(r["loyer_hors_periodes"]) == D(337500)
    with Session(db_vide) as db:
        p = points_corriges.point(db, lignes[1]["statement_id"])
    assert p["loyer_a_partir_du"] == date(2025, 11, 5) and p["echeances"] == [(date(2025, 11, 5), D(337500))]
    assert (p["commission"], p["commission_corrigee"]) == (D(90451), D(22951))
    assert p["amortissement"]["valeur"] == D(10944630)
    assert connecte.get(f"/api/comptes-rendus/{lignes[1]['statement_id']}/correction.pdf").status_code == 200


def test_pdf_par_compte_rendu_et_recapitulatif(connecte, db_vide):
    _preparer(db_vide)
    premier = connecte.get("/api/comptes-rendus").json()[0]
    reponse = connecte.get(f"/api/comptes-rendus/{premier['id']}/correction.pdf")
    assert reponse.status_code == 200 and reponse.content.startswith(b"%PDF")
    nom = f"compte-rendu-{premier['number']}-correction.pdf"
    assert reponse.headers["content-disposition"] == f'attachment; filename="{nom}"'
    tous = connecte.get("/api/conciergerie/corrections.pdf")
    assert tous.status_code == 200 and tous.content.startswith(b"%PDF") and len(tous.content) > len(reponse.content)
    assert connecte.get("/api/comptes-rendus/999999/correction.pdf").status_code == 404


def test_sans_deduction_du_loyer_au_contrat(connecte, db_vide):
    _preparer(db_vide, loyer_deduit=False)
    premier = connecte.get("/api/comptes-rendus").json()[0]
    reponse = connecte.get(f"/api/comptes-rendus/{premier['id']}/correction.pdf")
    assert reponse.status_code == 404 and "ne prévoit pas" in reponse.json()["detail"]
    assert connecte.get("/api/conciergerie/corrections.pdf").status_code == 404


VERSIONS = (Path(__file__).parent / "data" / "comptes_rendus_versions_2026-10.json").read_text("utf-8")


def test_nouvelles_versions_puis_correction_des_onze_comptes_rendus(connecte, db_vide):
    _preparer(db_vide)
    with Session(db_vide) as db:
        messages = importer_historique(db, VERSIONS, mettre_a_jour=True)
        db.commit()
    assert messages[0].startswith("Compte rendu n°1 : mis à jour (declared_remaining 10269164.00 → 10245324")
    assert messages[1].startswith("Compte rendu n°9 : mis à jour (period_end 2026-07-05 → 2026-07-13")
    assert messages[3] == "Compte rendu n°11 : repris (3 séjours, 4 charges)"
    with Session(db_vide) as db:
        assert importer_historique(db, VERSIONS, mettre_a_jour=True)[1] == "Compte rendu n°9 : déjà présent, inchangé"
        neuf = db.scalar(select(ConciergeStatement).where(ConciergeStatement.number == 9))
        depenses = db.scalars(select(Expense).where(Expense.statement_id == neuf.id))
        dates = {(e.expense_date, e.service_period_end) for e in depenses}
        assert dates == {(date(2026, 7, 13), date(2026, 7, 12))}  # les dépenses du compte rendu suivent la période
        journal = db.scalar(select(func.count()).select_from(AuditLog)
                            .where(AuditLog.action == "compte_rendu_nouvelle_version"))
        assert journal == 3

    comptes = connecte.get("/api/comptes-rendus").json()
    onze = next(c for c in comptes if c["number"] == 11)
    assert onze["chiffre_affaires"] == "480595.00" and onze["sejours"] == 3
    regularisation = connecte.get("/api/conciergerie/regularisation").json()
    assert [ligne["numero"] for ligne in regularisation["lignes"]] == list(range(1, 12))
    assert connecte.get(f"/api/comptes-rendus/{onze['id']}/correction.pdf").status_code == 200

    # Amortissement à la fin du n°11 : cumuls déclarés, puis recalculés avec les commissions corrigées
    with Session(db_vide) as db:
        p = points_corriges.point(db, onze["id"])
    a = p["amortissement"]
    ecarts = sum(D(ligne["ecart"]) for ligne in regularisation["lignes"])
    assert (a["ca_declare"], a["ca"]) == (D(5240234), D(5159984))  # le séjour de F. compté deux fois dans le cumul
    assert a["parts_declarees"] == D(3563381) and a["valeur"] == D(10607130) and a["recu"] == 0
    loyers = sum(D(ligne["loyer"]) for ligne in regularisation["lignes"])
    # parts recalculées (arrondi du n°1) + commissions corrigées, loyer déduit : il n'amortit pas l'investissement
    assert a["parts_corrigees"] == D(3563382) + ecarts - loyers
    assert a["reste_corrige"] == a["valeur"] - a["parts_corrigees"]
    with db_vide.begin() as c:  # accord du 11/11/2026 : loyer compté dès le 05/11/2025, investissement 10 944 630
        c.execute(text("UPDATE contract_terms SET rent_counted_from = DATE '2025-11-05', investment_value = 10944630"))
    with Session(db_vide) as db:  # n°1 corrigé par la conciergerie : 10 944 630 − 91 807 (part déclarée arrondie)
        premier = db.scalar(select(ConciergeStatement.id).where(ConciergeStatement.number == 1))
        assert points_corriges.point(db, premier)["amortissement"]["reste_corrige"] == D(10852824)


def test_nouvelle_version_refusee_si_les_totaux_changent(db_vide):
    _preparer(db_vide)
    modifie = json.loads(VERSIONS)
    modifie["comptes_rendus"][1]["declare"]["commission"] = 1
    with Session(db_vide) as db, pytest.raises(ValueError, match="une nouvelle saisie est nécessaire"):
        importer_historique(db, json.dumps(modifie), mettre_a_jour=True)
