"""Règles de présence (Sprint 7, D21 à D23), sans base de données : périodes et rapprochement avec les séjours.

Entrée : jours observés {jour: détecté ?}, toutes sources confondues (un jour est détecté si une source au moins l'a
détecté). Un jour absent du dictionnaire n'est pas observé : il n'est jamais traité comme une absence.
"""

from dataclasses import dataclass
from datetime import date, timedelta

PASSAGE, POSSIBLE, PROBABLE = "passage", "possible", "probable"
UN_JOUR = timedelta(days=1)


@dataclass(frozen=True)
class Periode:
    debut: date
    fin: date  # dernier jour inclus
    jours_detectes: int

    @property
    def duree(self) -> int:
        return (self.fin - self.debut).days + 1

    @property
    def nature(self) -> str:
        """D21 : 1 jour = passage ; 2 jours = séjour possible ; 3 jours et plus = séjour probable."""
        return PASSAGE if self.duree == 1 else POSSIBLE if self.duree == 2 else PROBABLE


@dataclass(frozen=True)
class Sejour:
    id: int
    debut: date  # arrivée
    fin: date  # départ (jour de départ exclu des nuits, mais une présence ce jour-là est expliquée)
    libelle: str


def periodes(detectes: set[date], observes: dict[date, bool]) -> list[Periode]:
    """Regroupe les jours détectés ; un seul jour observé sans détection est toléré entre deux jours détectés.

    Un jour non observé interrompt la période : on ne présume rien de ce qu'on n'a pas vu.
    """
    resultat: list[Periode] = []
    for jour in sorted(detectes):
        if resultat:
            precedente = resultat[-1]
            ecart = (jour - precedente.fin).days
            trou = precedente.fin + UN_JOUR
            if ecart == 1 or (ecart == 2 and observes.get(trou) is False):
                resultat[-1] = Periode(precedente.debut, jour, precedente.jours_detectes + 1)
                continue
        resultat.append(Periode(jour, jour, 1))
    return resultat


def _explique(jour: date, sejours: list[Sejour], blocages: list[tuple[date, date]]) -> bool:
    """D22 : un jour est expliqué par un séjour (arrivée à départ inclus) ou un blocage qualifié (fin exclue)."""
    return any(s.debut <= jour <= s.fin for s in sejours) or any(d <= jour < f for d, f in blocages)


def presences_sans_sejour(observes: dict[date, bool], sejours: list[Sejour],
                          blocages: list[tuple[date, date]]) -> list[Periode]:
    """Périodes (au moins séjour possible) formées des jours détectés qu'aucun séjour ni blocage n'explique."""
    detectes = {j for j, d in observes.items() if d and not _explique(j, sejours, blocages)}
    return [p for p in periodes(detectes, observes) if p.nature != PASSAGE]


def sejours_sans_detection(observes: dict[date, bool], sejours: list[Sejour]) -> list[Sejour]:
    """D23 : séjours dont toutes les nuits sont observées, sans aucune détection de l'arrivée au départ."""
    resultat = []
    for s in sejours:
        nuits = [s.debut + timedelta(days=i) for i in range((s.fin - s.debut).days)]
        if not nuits or not all(n in observes for n in nuits):
            continue
        if not any(observes.get(s.debut + timedelta(days=i)) for i in range((s.fin - s.debut).days + 1)):
            resultat.append(s)
    return resultat
