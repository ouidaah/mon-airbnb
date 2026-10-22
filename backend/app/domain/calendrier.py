"""Calendrier : lecture de l'export iCal d'Airbnb et recoupement avec les séjours déclarés (fonctions pures).

Le recoupement ne qualifie jamais un écart de faute : il signale des nuits à vérifier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from app.domain.calculs import jours_de_nuit

CODE_RESERVATION = re.compile(r"/reservations/details/([A-Z0-9]{6,15})")
MOTS_BLOCAGE = ("not available", "non disponible", "indisponible", "blocked", "bloqu")


@dataclass(frozen=True)
class EvenementAirbnb:
    uid: str
    kind: str  # « reserve » ou « bloque »
    debut: date
    fin: date  # exclue
    code: str | None = None


class FluxInvalide(ValueError):
    pass


def _date(valeur: str) -> date:
    texte = valeur.split(":")[-1].strip()[:8]
    try:
        return date(int(texte[:4]), int(texte[4:6]), int(texte[6:8]))
    except ValueError:
        raise FluxInvalide(f"Date illisible dans le flux iCal : {valeur!r}") from None


def lire_ical(texte: str) -> list[EvenementAirbnb]:
    """Lecture tolérante du format iCalendar (RFC 5545) tel qu'exporté par Airbnb.

    Seuls UID, DTSTART, DTEND, SUMMARY et le code de réservation de DESCRIPTION sont lus ; le reste (dont les
    4 derniers chiffres du téléphone du voyageur) est ignoré.
    """
    if "BEGIN:VCALENDAR" not in texte[:200].upper():
        raise FluxInvalide("Le contenu reçu n'est pas un calendrier iCal.")
    lignes: list[str] = []
    for brute in texte.replace("\r\n", "\n").split("\n"):
        if brute[:1] in (" ", "\t") and lignes:  # ligne repliée : suite de la précédente
            lignes[-1] += brute[1:]
        else:
            lignes.append(brute)
    evenements, courant = [], None
    for ligne in lignes:
        if ligne.upper() == "BEGIN:VEVENT":
            courant = {}
        elif ligne.upper() == "END:VEVENT" and courant is not None:
            if "DTSTART" in courant and "DTEND" in courant and "UID" in courant:
                debut, fin = _date(courant["DTSTART"]), _date(courant["DTEND"])
                if fin > debut:
                    resume = courant.get("SUMMARY", "").lower()
                    kind = "bloque" if any(m in resume for m in MOTS_BLOCAGE) else "reserve"
                    code = CODE_RESERVATION.search(courant.get("DESCRIPTION", "").replace("\\n", "\n"))
                    evenements.append(EvenementAirbnb(courant["UID"][:255], kind, debut, fin,
                                                      code.group(1) if code else None))
            courant = None
        elif courant is not None and ":" in ligne:
            cle, valeur = ligne.split(":", 1)
            cle = cle.split(";")[0].upper()
            courant[cle] = valeur if cle not in ("DTSTART", "DTEND") else ligne
    return evenements


# --- Recoupement ------------------------------------------------------------------------------

@dataclass(frozen=True)
class SejourDeclare:
    id: int
    source: str  # airbnb / agence / direct / autre
    debut: date
    fin: date
    libelle: str


@dataclass(frozen=True)
class Ecart:
    type: str
    debut: date
    fin: date  # exclue
    message: str
    sejour_id: int | None = None

    @property
    def nuits(self) -> int:
        return (self.fin - self.debut).days


TYPES = {
    "airbnb_non_declare": "Nuits réservées sur Airbnb sans séjour déclaré dans les comptes rendus",
    "bloque_non_explique": "Nuits bloquées sur Airbnb sans séjour Agence déclaré ni blocage de votre part",
    "declare_absent_airbnb": "Séjour Airbnb déclaré, absent des réservations du calendrier Airbnb",
    "agence_non_bloque": "Séjour Agence déclaré, dates non bloquées sur Airbnb (risque de double réservation)",
}


def _plages(nuits: list[date]) -> list[tuple[date, date]]:
    """Regroupe des nuits en plages consécutives [début, fin[."""
    plages: list[tuple[date, date]] = []
    for nuit in sorted(nuits):
        if plages and plages[-1][1] == nuit:
            plages[-1] = (plages[-1][0], nuit + timedelta(days=1))
        else:
            plages.append((nuit, nuit + timedelta(days=1)))
    return plages


def recouper(sejours: list[SejourDeclare], evenements: list[EvenementAirbnb],
             blocages: list[tuple[date, date]], fenetre: tuple[date, date]) -> list[Ecart]:
    """Compare, nuit par nuit et dans la fenêtre observée [début, fin[, calendrier Airbnb et séjours déclarés."""
    debut_f, fin_f = fenetre

    def dans_fenetre(debut: date, fin: date) -> set[date]:
        return set(jours_de_nuit(max(debut, debut_f), min(fin, fin_f)))

    declarees: set[date] = set()
    for s in sejours:
        declarees |= dans_fenetre(s.debut, s.fin)
    reservees = set().union(*(dans_fenetre(e.debut, e.fin) for e in evenements if e.kind == "reserve"))
    bloquees = set().union(*(dans_fenetre(e.debut, e.fin) for e in evenements if e.kind == "bloque"))
    bloquees_par_vous = set().union(*(dans_fenetre(d, f) for d, f in blocages))

    ecarts = [Ecart("airbnb_non_declare", d, f, TYPES["airbnb_non_declare"])
              for d, f in _plages(list(reservees - declarees))]
    ecarts += [Ecart("bloque_non_explique", d, f, TYPES["bloque_non_explique"])
               for d, f in _plages(list(bloquees - declarees - bloquees_par_vous - reservees))]
    for s in sejours:
        nuits = dans_fenetre(s.debut, s.fin)
        if s.source == "airbnb":
            manquantes = nuits - reservees
            type_ = "declare_absent_airbnb"
        else:
            manquantes = nuits - bloquees - reservees
            type_ = "agence_non_bloque"
        ecarts += [Ecart(type_, d, f, f"{TYPES[type_]} ({s.libelle})", s.id) for d, f in _plages(list(manquantes))]
    return sorted(ecarts, key=lambda e: (e.debut, e.type))
