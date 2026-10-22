"""Lecture de l'export iCal Airbnb et recoupement avec les séjours déclarés (fonctions pures)."""

from datetime import date
from pathlib import Path

import pytest

from app.domain.calendrier import EvenementAirbnb, FluxInvalide, SejourDeclare, lire_ical, recouper
from app.domain.tableau import calculer, mois_entre

ICS = (Path(__file__).parent / "data" / "airbnb_exemple.ics").read_text("utf-8")
NOV = (date(2026, 11, 1), date(2026, 12, 1))


def test_lecture_de_l_export_airbnb():
    evenements = lire_ical(ICS)
    assert [(e.kind, e.debut, e.fin, e.code) for e in evenements] == [
        ("reserve", date(2026, 11, 3), date(2026, 11, 8), "HMABCD1234"),  # code lu malgré la ligne repliée
        ("bloque", date(2026, 11, 10), date(2026, 11, 15), None),
        ("bloque", date(2026, 11, 20), date(2026, 11, 25), None),
    ]
    assert "9876" not in repr(evenements)  # téléphone du voyageur jamais conservé


def test_contenu_qui_n_est_pas_un_calendrier():
    with pytest.raises(FluxInvalide):
        lire_ical("<html>Connexion requise</html>")


def _ecarts(sejours, blocages=()):
    return [(e.type, e.debut.day, e.fin.day) for e in recouper(sejours, lire_ical(ICS), list(blocages), NOV)]


def test_tout_concorde():
    sejours = [SejourDeclare(1, "airbnb", date(2026, 11, 3), date(2026, 11, 8), "A"),
               SejourDeclare(2, "agence", date(2026, 11, 10), date(2026, 11, 15), "B")]
    assert _ecarts(sejours, [(date(2026, 11, 20), date(2026, 11, 25))]) == []  # le 2e blocage est le vôtre


def test_ecarts_detectes():
    sejours = [SejourDeclare(2, "agence", date(2026, 11, 10), date(2026, 11, 13), "B"),  # 2 nuits bloquées en trop
               SejourDeclare(3, "airbnb", date(2026, 11, 26), date(2026, 11, 28), "C"),  # absent d'Airbnb
               SejourDeclare(4, "agence", date(2026, 11, 28), date(2026, 11, 30), "D")]  # non bloqué
    assert _ecarts(sejours) == [
        ("airbnb_non_declare", 3, 8),  # réservé sur Airbnb, rien de déclaré
        ("bloque_non_explique", 13, 15),
        ("bloque_non_explique", 20, 25),
        ("declare_absent_airbnb", 26, 28),
        ("agence_non_bloque", 28, 30),
    ]


def test_fenetre_observee():
    ecarts = recouper([], lire_ical(ICS), [], (date(2026, 11, 5), date(2026, 11, 12)))
    assert [(e.type, e.debut.day, e.fin.day) for e in ecarts] == [
        ("airbnb_non_declare", 5, 8), ("bloque_non_explique", 10, 12)]


def test_blocages_qualifies_dans_l_occupation():
    # Exemple de février du document 02 : blocage travaux du 20 au 25, 9 nuits occupées → 23 réservables
    from app.domain.tableau import SejourT
    sejours = [SejourT(date(2026, 1, 29), date(2026, 2, 3), False, ()),
               SejourT(date(2026, 2, 10), date(2026, 2, 17), False, ()),
               SejourT(date(2026, 2, 25), date(2026, 2, 27), True, ())]
    fevrier = calculer(mois_entre((2026, 2), (2026, 2)), sejours, [], [],
                       blocages=[(date(2026, 2, 20), date(2026, 2, 25))])[(2026, 2)]
    assert (fevrier.nuits_reservables, fevrier.nuits_occupees, fevrier.nuits_bloquees) == (23, 9, 5)


def test_evenement_sans_dates_valides_ignore():
    flux = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:x\nDTSTART;VALUE=DATE:20261110\nDTEND;VALUE=DATE:20261110\n" \
           "END:VEVENT\nEND:VCALENDAR"
    assert lire_ical(flux) == []
    assert EvenementAirbnb("u", "reserve", date(2026, 1, 1), date(2026, 1, 2)).code is None
