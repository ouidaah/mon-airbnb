"""Règles de calcul financier et d'occupation (docs/02-regles-de-calcul.md).

Fonctions pures, sans base de données : elles sont la spécification exécutable des chiffres affichés.
Tous les montants sont des Decimal ; un float est refusé.
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

Mois = tuple[int, int]  # (année, mois)


def _decimal(montant: Decimal | int) -> Decimal:
    if isinstance(montant, float):
        raise TypeError("Montant en float refusé : utiliser Decimal")
    return Decimal(montant)


def arrondir(montant: Decimal, decimales: int) -> Decimal:
    """Arrondi d'affichage : au plus proche, demi vers le haut (§2.4)."""
    return _decimal(montant).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)


# --- Nuits ---------------------------------------------------------------------------------------

def nuits(arrivee: date, depart: date) -> int:
    """Nombre de nuits d'un séjour : la nuit du jour J va de J à J+1 ; le jour de départ n'est pas une nuit."""
    if depart <= arrivee:
        raise ValueError(f"Départ ({depart}) non postérieur à l'arrivée ({arrivee})")
    return (depart - arrivee).days


def jours_de_nuit(debut: date, fin: date) -> Iterable[date]:
    """Chaque date J dont la nuit (J → J+1) est comprise dans [debut, fin[."""
    jour = debut
    while jour < fin:
        yield jour
        jour += timedelta(days=1)


def nuits_par_mois(arrivee: date, depart: date) -> dict[Mois, int]:
    """Découpe un séjour aux bornes des mois civils, sans double comptage."""
    nuits(arrivee, depart)  # validation
    resultat: dict[Mois, int] = {}
    for jour in jours_de_nuit(arrivee, depart):
        cle = (jour.year, jour.month)
        resultat[cle] = resultat.get(cle, 0) + 1
    return resultat


# --- Répartition sans perte ----------------------------------------------------------------------

def repartir(montant: Decimal, poids: Sequence[int], decimales: int) -> list[Decimal]:
    """Répartit un montant au prorata de poids entiers, par la méthode du plus fort reste (§2.4).

    La somme des parts est toujours exactement égale au montant. À reste égal, la première part l'emporte.
    """
    montant = _decimal(montant)
    if not poids or any(p < 0 for p in poids) or sum(poids) == 0:
        raise ValueError("Poids invalides")
    signe = -1 if montant < 0 else 1
    unite = Decimal(1).scaleb(-decimales)
    total_unites = int((abs(montant) / unite).to_integral_value(rounding=ROUND_HALF_UP))
    somme_poids = sum(poids)
    bases = [total_unites * p // somme_poids for p in poids]
    restes = [total_unites * p % somme_poids for p in poids]
    manquant = total_unites - sum(bases)
    for i in sorted(range(len(poids)), key=lambda i: (-restes[i], i))[:manquant]:
        bases[i] += 1
    return [signe * b * unite for b in bases]


def repartir_sejour_par_mois(montant: Decimal, arrivee: date, depart: date, decimales: int) -> dict[Mois, Decimal]:
    """Rattache un montant lié à un séjour aux mois civils, au prorata des nuits (décision D2)."""
    decoupage = nuits_par_mois(arrivee, depart)
    mois = sorted(decoupage)
    parts = repartir(montant, [decoupage[m] for m in mois], decimales)
    return dict(zip(mois, parts, strict=True))


# --- Occupation ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Sejour:
    arrivee: date
    depart: date
    annule: bool = False


@dataclass(frozen=True)
class Blocage:
    debut: date
    fin: date  # exclue


@dataclass(frozen=True)
class Occupation:
    nuits_calendaires: int
    nuits_hors_commercialisation: int
    nuits_bloquees: int
    nuits_reservables: int
    nuits_occupees: int
    taux: Decimal | None  # None = non calculable (aucune nuit réservable)
    nuits_bloquees_et_occupees: int  # incohérence de calendrier à signaler


def occupation_du_mois(
    annee: int,
    mois: int,
    sejours: Iterable[Sejour],
    blocages: Iterable[Blocage] = (),
    debut_commercialisation: date | None = None,
    fin_commercialisation: date | None = None,
) -> Occupation:
    """Indicateurs d'occupation d'un mois civil (§2.6).

    - Un séjour annulé ne consomme aucune nuit ; ses nuits restent réservables.
    - Une nuit à la fois bloquée et occupée compte comme occupée (et est signalée).
    - Taux = occupées / réservables, arrondi à 0,1 %.
    """
    premier = date(annee, mois, 1)
    lendemain_dernier = premier + timedelta(days=calendar.monthrange(annee, mois)[1])
    jours = set(jours_de_nuit(premier, lendemain_dernier))

    hors = {j for j in jours
            if (debut_commercialisation and j < debut_commercialisation)
            or (fin_commercialisation and j >= fin_commercialisation)}
    occupees = {j for s in sejours if not s.annule
                for j in jours_de_nuit(s.arrivee, s.depart) if j in jours and j not in hors}
    bloquees_brutes = {j for b in blocages for j in jours_de_nuit(b.debut, b.fin) if j in jours and j not in hors}
    conflits = bloquees_brutes & occupees
    bloquees = bloquees_brutes - occupees
    reservables = len(jours) - len(hors) - len(bloquees)
    taux = None if reservables == 0 else arrondir(Decimal(len(occupees)) * 100 / reservables, 1)
    return Occupation(len(jours), len(hors), len(bloquees), reservables, len(occupees), taux, len(conflits))


# --- Contrôle du compte rendu de la conciergerie ---------------------------------------------------

@dataclass(frozen=True)
class ControleCompteRendu:
    chiffre_affaires: Decimal
    charges: Decimal
    benefice: Decimal
    commission_theorique: Decimal  # exacte, non arrondie
    part_proprietaire_theorique: Decimal  # exacte, non arrondie
    ecarts: tuple[str, ...]


def controler_compte_rendu(
    montants_sejours: Iterable[Decimal],
    montants_charges: Iterable[Decimal],
    taux_commission: Decimal,
    *,
    benefice_declare: Decimal | None = None,
    commission_declaree: Decimal | None = None,
    part_declaree: Decimal | None = None,
    tolerance: Decimal = Decimal("1"),
) -> ControleCompteRendu:
    """Recalcule un compte rendu selon l'article 6 du contrat (20 % du bénéfice = CA − charges).

    Les écarts sont décrits en termes neutres ; aucun n'est qualifié de faute.
    """
    ca = sum((_decimal(m) for m in montants_sejours), Decimal(0))
    charges = sum((_decimal(m) for m in montants_charges), Decimal(0))
    benefice = ca - charges
    commission = benefice * _decimal(taux_commission) if benefice > 0 else Decimal(0)
    part = benefice - commission
    ecarts = []
    for libelle, declare, attendu in (("Bénéfice", benefice_declare, benefice),
                                      ("Commission", commission_declaree, commission),
                                      ("Part propriétaire", part_declaree, part)):
        if declare is not None and abs(_decimal(declare) - attendu) > tolerance:
            ecarts.append(f"{libelle} déclaré(e) {declare} ; recalculé(e) {attendu} ; écart {declare - attendu:+}")
    return ControleCompteRendu(ca, charges, benefice, commission, part, tuple(ecarts))


def tronquer(montant: Decimal, decimales: int = 0) -> Decimal:
    """Arrondi inférieur, tel que pratiqué par la conciergerie sur la commission (constaté, doc 09)."""
    return _decimal(montant).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_FLOOR)


# --- Remboursement du loyer par la conciergerie (méthode du 21/11/2026) ---------------------------------

@dataclass(frozen=True)
class PointLoyer:
    """Un compte rendu (« point ») vu sous l'angle du remboursement du loyer."""
    numero: int
    reste_avant: Decimal  # loyer resté impayé au point précédent
    loyer_du: Decimal  # loyers échus pendant ce point (mois entiers, dus le jour d'échéance)
    a_payer: Decimal  # reste_avant + loyer_du
    disponible: Decimal  # bénéfice avant loyer : entrées − dépenses hors loyer
    paye: Decimal  # ce que les entrées remboursent : min(max(disponible, 0), a_payer)
    reste: Decimal  # a_payer − paye : reporté au point suivant
    apres_loyer: Decimal  # disponible − paye : base de la commission
    commission: Decimal


def chainer_loyer(points: Iterable[tuple[int, Decimal, Decimal, Decimal]]) -> list[PointLoyer]:
    """Enchaîne les points : les entrées paient d'abord le loyer, le manque est reporté, la commission vient après.

    Chaque élément est (numéro, bénéfice avant loyer, loyers échus pendant le point, taux de commission).
    Le loyer se compte en mois entiers (aucun prorata au jour). Le reste impayé s'ajoute au loyer du point suivant
    et passe avant toute commission ; la commission, au taux du contrat et arrondie à l'unité inférieure, ne porte
    que sur ce qui reste une fois le loyer payé. Un bénéfice négatif ne rembourse rien et n'est pas reporté
    (non prévu au contrat).
    """
    resultat: list[PointLoyer] = []
    reste = Decimal(0)
    for numero, benefice, du, taux in points:
        benefice, du, taux = _decimal(benefice), _decimal(du), _decimal(taux)
        a_payer = reste + du
        paye = min(max(benefice, Decimal(0)), a_payer)
        apres = benefice - paye
        commission = tronquer(max(apres, Decimal(0)) * taux)
        resultat.append(PointLoyer(numero, reste, du, a_payer, benefice, paye, a_payer - paye, apres, commission))
        reste = a_payer - paye
    return resultat
