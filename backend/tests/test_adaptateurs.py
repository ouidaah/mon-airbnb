"""Adaptateur de l'export « Réservations » d'Airbnb (fonctions pures)."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from app.domain.adaptateurs import FormatInconnu, analyser, minimiser_nom, montant

FICHIER = (Path(__file__).parent / "data" / "airbnb_reservations_anonymise.csv").read_bytes()
ENTETE = ('"Code de confirmation","Statut","Nom du voyageur","Contact","# des adultes","# des enfants","# des bébés",'
          '"Date de début","Date de fin","# des nuits","Réservée","Annonce","Revenus"\n')


def test_lecture_du_fichier_reel_anonymise():
    lecture = analyser(FICHIER)
    assert (lecture.adaptateur, lecture.version, lecture.rejets) == ("airbnb_reservations_fr", "1", [])
    assert len(lecture.lignes) == 14
    premiere = next(ligne for ligne in lecture.lignes if ligne.debut == date(2025, 10, 10))
    assert (premiere.fin, premiere.revenu, premiere.devise, premiere.voyageur) == (
        date(2025, 10, 19), D("329.22"), "EUR", "Voyageur14 T.")
    assert sum(ligne.revenu for ligne in lecture.lignes) == D("4909.32")


@pytest.mark.parametrize("texte,attendu", [
    ("329,22 €", (D("329.22"), "EUR")), ("1 234,56 €", (D("1234.56"), "EUR")), ("€1,234.56", (D("1234.56"), "EUR")),
    ("80 250 FCFA", (D("80250"), "XOF")), ("-12,50 €", (D("-12.50"), "EUR")),
])
def test_montants(texte, attendu):
    assert montant(texte) == attendu


@pytest.mark.parametrize("texte", ["329,22", "12,345 €"])  # devise absente ; 3 décimales ambiguës
def test_montants_refuses(texte):
    with pytest.raises(ValueError):
        montant(texte)


def test_minimisation_du_nom():
    assert minimiser_nom("Oluwagbemiga Ayodimeji Kehinde") == "Oluwagbemiga K."
    assert minimiser_nom("Laura") == "Laura"


def test_format_inconnu_refuse_avec_les_colonnes_trouvees():
    with pytest.raises(FormatInconnu, match="Colonnes trouvées : Date, Montant"):
        analyser(b"Date;Montant\n01/01/2026;10\n")


def test_lignes_illisibles_rejetees_avec_motif():
    lignes = ENTETE + (
        '"HMOK000001","Confirmée","A B","0600","1","0","0","10/11/2026","12/11/2026","2","2026-10-01","X","50,00 €"\n'
        '"HMBAD00001","Confirmée","A B","","1","0","0","31/02/2026","12/11/2026","","","X","50,00 €"\n'
        '"HMBAD00002","Confirmée","A B","","1","0","0","10/11/2026","12/11/2026","5","","X","50,00 €"\n'
        '"hm-bad","Confirmée","A B","","1","0","0","10/11/2026","09/11/2026","","","X","cinquante"\n')
    lecture = analyser(lignes.encode("utf-8"))
    assert [ligne.code for ligne in lecture.lignes] == ["HMOK000001"]
    assert "0600" not in repr(lecture.lignes)  # téléphone jamais lu
    motifs = dict(lecture.rejets)
    assert "date illisible" in motifs[3][0] or "day is out of range" in motifs[3][0]
    assert motifs[4] == ["5 nuits annoncées pour 2 nuits entre les dates"]
    assert len(motifs[5]) == 3  # fin avant début, montant illisible, code invalide


def test_separateur_point_virgule_et_bom():
    contenu = ("﻿" + ENTETE.replace(",", ";") +
               '"HMOK000001";"Annulée par le voyageur";"A B";"";"1";"0";"0";"10/11/2026";"12/11/2026";"2";"";"X";'
               '"50,00 €"\n').encode("utf-8")
    lecture = analyser(contenu)
    assert lecture.lignes[0].annulee
