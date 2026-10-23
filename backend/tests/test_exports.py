"""Exports CSV (Excel en français) et XLSX : mêmes totaux que le tableau de bord, au franc près (Sprint 6)."""

import csv
import io
from datetime import date
from decimal import Decimal as D

import pytest
from openpyxl import load_workbook

from app.services.exports import JEUX
from tests.conftest import besoin_db
from tests.test_api_metier import _importer

pytestmark = besoin_db


def _csv(reponse) -> list[list[str]]:
    assert reponse.status_code == 200, reponse.text
    assert reponse.content.startswith("﻿".encode())  # BOM : Excel reconnaît l'UTF-8
    return list(csv.reader(io.StringIO(reponse.content.decode("utf-8-sig")), delimiter=";"))


def _nombre(texte: str) -> D:
    return D(texte.replace(",", ".")) if texte else D(0)


def test_historique_mensuel_csv_egal_au_tableau_de_bord(connecte, db_vide):
    _importer(db_vide)
    lignes = _csv(connecte.get("/api/exports/mensuel/csv"))
    entete, corps = lignes[0], lignes[1:]
    tableau = {i["cle"]: D(i["valeur"]) for i in connecte.get("/api/tableau-de-bord").json()["indicateurs"]
               if i["valeur"] is not None}
    for colonne, indicateur in (("Revenu net", "revenu_net"), ("Commission", "commission"),
                                ("Résultat estimé", "resultat"), ("Investissements", "investissements")):
        i = entete.index(colonne)
        assert sum(_nombre(ligne[i]) for ligne in corps) == tableau[indicateur], colonne
    assert D(4679389) == tableau["revenu_net"]
    assert "," in corps[1][entete.index("Revenu net")]  # virgule décimale
    # Contre-valeur en euros juste après chaque montant, au centime (parité fixe)
    i = entete.index("Revenu net (€)")
    assert entete[i - 1] == "Revenu net"
    total_euros = sum(_nombre(ligne[i]) for ligne in corps)
    assert abs(total_euros - D(4679389) / D("655.957")) <= D("0.005") * len(corps)
    sans = _csv(connecte.get("/api/exports/mensuel/csv", params={"euros": "false"}))[0]
    assert "Revenu net (€)" not in sans


def test_depenses_xlsx_vrais_nombres_et_dates(connecte, db_vide):
    _importer(db_vide)
    reponse = connecte.get("/api/exports/depenses/xlsx")
    assert reponse.status_code == 200
    assert 'filename="mon-airbnb-depenses-' in reponse.headers["content-disposition"]
    feuille = load_workbook(io.BytesIO(reponse.content)).active
    lignes = list(feuille.iter_rows(values_only=True))
    entete = lignes[0]
    montants = [ligne[entete.index("Montant")] for ligne in lignes[1:]]
    assert all(isinstance(m, int | float) for m in montants)
    assert all(isinstance(ligne[0], date) for ligne in lignes[1:])
    # 652 943 de charges déclarées + 805 287 de commission (générée comme dépense, D9)
    assert round(sum(montants)) == 652943 + 805287


@pytest.mark.parametrize("jeu", sorted(JEUX))
@pytest.mark.parametrize("format_fichier", ["csv", "xlsx"])
def test_tous_les_exports_se_generent(connecte, db_vide, jeu, format_fichier):
    _importer(db_vide)
    assert connecte.get(f"/api/exports/{jeu}/{format_fichier}").status_code == 200


def test_export_inconnu_ou_sans_session(client, connecte, db_vide):
    assert connecte.get("/api/exports/inconnu/csv").status_code == 404
    assert connecte.get("/api/exports/depenses/pdf").status_code == 422
    connecte.cookies.clear()
    assert connecte.get("/api/exports/depenses/csv").status_code == 401
