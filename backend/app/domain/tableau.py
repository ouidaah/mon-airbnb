"""Moteur de calcul mensuel du tableau de bord (docs/02 §2.2 à §2.6, décisions D2, D9, D10).

Chaque montant est rattaché aux mois civils par répartition au plus fort reste : la somme des parts est
toujours égale au montant d'origine. Fonctions pures, sans base de données.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from app.domain.calculs import Blocage, Mois, Sejour, jours_de_nuit, nuits_par_mois, occupation_du_mois, repartir

ZERO = Decimal(0)
TAXE_DE_PASSAGE = "taxe_sejour_collectee"  # collectée pour l'État : ni revenu, ni charge (§2.2 règle 3)
TYPES_BRUT = {"hebergement", "menage_voyageur"}
PAYE_PAR_UN_TIERS = {"paye_par_conciergerie", "retenu_sur_reversement"}  # déjà déduit avant reversement


@dataclass(frozen=True)
class SejourT:
    arrivee: date
    depart: date
    annule: bool
    mouvements: tuple[tuple[str, Decimal], ...]  # (type, montant signé)


@dataclass(frozen=True)
class DepenseT:
    montant: Decimal  # signé : un avoir est négatif
    nature: str  # exploitation / investissement / hors_resultat
    cle_categorie: str  # clé système ou « cat:<id> »
    nom_categorie: str
    date_depense: date
    date_paiement: date | None
    debut_periode: date | None
    fin_periode: date | None  # incluse
    sejour: tuple[date, date] | None  # dates du séjour rattaché
    payee_par_proprietaire: bool


@dataclass(frozen=True)
class VersementT:
    date: date
    montant: Decimal


@dataclass
class MoisCalcule:
    mois: Mois
    revenu_net: Decimal = ZERO
    revenu_brut: Decimal = ZERO
    revenu_hebergement: Decimal = ZERO
    revenu_declare: Decimal = ZERO  # part du revenu net issue des montants déclarés par la conciergerie
    a_du_brut: bool = False
    charges_exploitation: Decimal = ZERO
    investissements: Decimal = ZERO
    hors_resultat: Decimal = ZERO
    par_categorie: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: ZERO))
    encaissements: Decimal = ZERO
    decaissements: Decimal = ZERO
    nuits_calendaires: int = 0
    nuits_hors_commercialisation: int = 0
    nuits_reservables: int = 0
    nuits_occupees: int = 0
    sejours_arrives: int = 0
    nuits_sejours_arrives: int = 0  # nuits totales des séjours arrivés dans le mois (durée moyenne)
    nuits_bloquees: int = 0
    jours_couverts: int = 0

    @property
    def resultat(self) -> Decimal:
        return self.revenu_net - self.charges_exploitation

    @property
    def tresorerie(self) -> Decimal:
        return self.encaissements - self.decaissements

    @property
    def couverture(self) -> str:
        if self.jours_couverts >= self.nuits_calendaires - self.nuits_hors_commercialisation:
            return "complet"
        return "partiel" if self.jours_couverts else "non_couvert"


def mois_entre(debut: Mois, fin: Mois) -> list[Mois]:
    resultat, (a, m) = [], debut
    while (a, m) <= fin:
        resultat.append((a, m))
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return resultat


def _jours_par_mois(debut: date, fin_incluse: date) -> dict[Mois, int]:
    compte: dict[Mois, int] = defaultdict(int)
    for jour in jours_de_nuit(debut, fin_incluse + timedelta(days=1)):
        compte[(jour.year, jour.month)] += 1
    return compte


def _repartir(montant: Decimal, poids: dict[Mois, int]) -> dict[Mois, Decimal]:
    cles = sorted(poids)
    return dict(zip(cles, repartir(montant, [poids[c] for c in cles], 0), strict=True))


def rattacher_depense(d: DepenseT) -> dict[Mois, Decimal]:
    """Ordre de priorité du §2.3 : période couverte, sinon séjour rattaché, sinon date de la dépense."""
    if d.debut_periode and d.fin_periode and d.fin_periode >= d.debut_periode:
        return _repartir(d.montant, _jours_par_mois(d.debut_periode, d.fin_periode))
    if d.sejour:
        return _repartir(d.montant, nuits_par_mois(*d.sejour))
    return {(d.date_depense.year, d.date_depense.month): d.montant}


def calculer(
    mois: list[Mois],
    sejours: Iterable[SejourT],
    depenses: Iterable[DepenseT],
    versements: Iterable[VersementT],
    periodes_couvertes: Iterable[tuple[date, date]] = (),  # [début, fin[
    debut_commercialisation: date | None = None,
    blocages: Iterable[tuple[date, date]] = (),  # blocages qualifiés par le propriétaire [début, fin[
) -> dict[Mois, MoisCalcule]:
    """Montants en XOF (0 décimale). Les mois hors de la liste sont ignorés."""
    calc = {m: MoisCalcule(m) for m in mois}
    sejours = list(sejours)

    for s in sejours:
        if s.annule:
            continue
        if (s.arrivee.year, s.arrivee.month) in calc:
            calc[(s.arrivee.year, s.arrivee.month)].sejours_arrives += 1
            calc[(s.arrivee.year, s.arrivee.month)].nuits_sejours_arrives += (s.depart - s.arrivee).days
        poids = nuits_par_mois(s.arrivee, s.depart)
        for type_, montant in s.mouvements:
            if type_ == TAXE_DE_PASSAGE:
                continue
            for m, part in _repartir(montant, poids).items():
                if m not in calc:
                    continue
                calc[m].revenu_net += part
                if type_ == "montant_declare":
                    calc[m].revenu_declare += part
                if type_ in TYPES_BRUT:
                    calc[m].revenu_brut += part
                    calc[m].a_du_brut = True
                if type_ == "hebergement":
                    calc[m].revenu_hebergement += part

    for d in depenses:
        for m, part in rattacher_depense(d).items():
            if m not in calc:
                continue
            if d.nature == "exploitation":
                calc[m].charges_exploitation += part
            elif d.nature == "investissement":
                calc[m].investissements += part
            else:
                calc[m].hors_resultat += part
            calc[m].par_categorie[d.cle_categorie] += part
        if d.payee_par_proprietaire and d.date_paiement:
            m = (d.date_paiement.year, d.date_paiement.month)
            if m in calc:
                calc[m].decaissements += d.montant

    for v in versements:
        m = (v.date.year, v.date.month)
        if m in calc:
            calc[m].encaissements += v.montant

    jours_couverts = set()
    for debut, fin in periodes_couvertes:
        jours_couverts.update(jours_de_nuit(debut, fin))
    sejours_occ = [Sejour(s.arrivee, s.depart, s.annule) for s in sejours]
    blocages_occ = [Blocage(debut, fin) for debut, fin in blocages]
    for (a, m), c in calc.items():
        occ = occupation_du_mois(a, m, sejours_occ, blocages_occ, debut_commercialisation=debut_commercialisation)
        c.nuits_calendaires = occ.nuits_calendaires
        c.nuits_hors_commercialisation = occ.nuits_hors_commercialisation
        c.nuits_reservables = occ.nuits_reservables
        c.nuits_bloquees = occ.nuits_bloquees
        c.nuits_occupees = occ.nuits_occupees
        premier = date(a, m, 1)
        c.jours_couverts = sum(1 for j in jours_de_nuit(premier, premier + timedelta(
            days=calendar.monthrange(a, m)[1])) if j in jours_couverts
            and not (debut_commercialisation and j < debut_commercialisation))
    return calc
