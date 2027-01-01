"""Audit F04 : un texte d'export ne doit jamais devenir une formule dans Excel."""

import io
from decimal import Decimal

from openpyxl import load_workbook

from app.services.exports import MONTANT, TEXTE, Colonne, Jeu, en_csv, en_xlsx

PIEGES = ['=HYPERLINK("https://example.invalid","clic")', "+1+1", "-2+3", "@SUM(A1)", "\t=1+1"]
JEU = Jeu("Essai", [Colonne("Libellé", TEXTE), Colonne("Montant", MONTANT)], [[p, Decimal("-1500")] for p in PIEGES])


def test_csv_neutralise_les_textes_mais_pas_les_montants_negatifs():
    lignes = en_csv(JEU).decode("utf-8-sig").splitlines()[1:]
    assert all(ligne.startswith(("'", '"\'')) for ligne in lignes)
    assert all(ligne.endswith(";-1500,00") for ligne in lignes)


def test_xlsx_aucune_cellule_de_formule():
    feuille = load_workbook(io.BytesIO(en_xlsx(JEU))).active
    assert all(c.data_type != "f" for ligne in feuille.iter_rows() for c in ligne)
    assert feuille["A2"].value.startswith("'=") and feuille["B2"].value == -1500
