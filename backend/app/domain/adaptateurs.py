"""Adaptateurs d'import des fichiers Airbnb (fonctions pures). Voir docs/adaptateurs-import.md.

Aucun format n'est supposé : un fichier n'est lu que si un adaptateur reconnaît ses en-têtes. Une ligne illisible est
rejetée avec son motif ; elle n'est jamais devinée.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation


class FormatInconnu(ValueError):
    pass


@dataclass(frozen=True)
class LigneReservation:
    numero: int  # numéro de ligne dans le fichier (en-tête = 1)
    code: str
    statut: str
    voyageur: str  # prénom + initiale du nom (minimisation)
    voyageurs: int | None
    debut: date
    fin: date  # jour de départ (exclu)
    reservee_le: date | None
    annonce: str
    revenu: Decimal
    devise: str

    @property
    def annulee(self) -> bool:
        return "annul" in self.statut.lower()


@dataclass
class Lecture:
    adaptateur: str
    version: str
    libelle: str
    lignes: list[LigneReservation] = field(default_factory=list)
    rejets: list[tuple[int, list[str]]] = field(default_factory=list)  # (numéro de ligne, motifs)


def decoder(contenu: bytes) -> str:
    for encodage in ("utf-8-sig", "cp1252"):
        try:
            return contenu.decode(encodage)
        except UnicodeDecodeError:
            continue
    raise FormatInconnu("Encodage du fichier non reconnu (attendu : UTF-8).")


def _date(texte: str) -> date:
    texte = texte.strip()
    if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", texte):
        return date(int(m[3]), int(m[2]), int(m[1]))
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", texte):
        return date(int(m[1]), int(m[2]), int(m[3]))
    raise ValueError(f"date illisible « {texte} »")


DEVISES = (("€", "EUR"), ("EUR", "EUR"), ("FCFA", "XOF"), ("XOF", "XOF"), ("CFA", "XOF"), ("$", "USD"), ("USD", "USD"))


def montant(texte: str) -> tuple[Decimal, str]:
    """« 329,22 € » → (329.22, EUR) ; « 1 234,56 € », « €1,234.56 », « 80 250 FCFA » acceptés."""
    brut = texte.strip()
    devise = next((code for symbole, code in DEVISES if symbole in brut.upper()), None)
    if devise is None:
        raise ValueError(f"devise absente ou inconnue dans « {brut} »")
    chiffres = re.sub(r"[^\d,.\-]", "", brut)
    if "," in chiffres and "." in chiffres:  # le dernier séparateur est la virgule décimale
        chiffres = chiffres.replace(",", "") if chiffres.rfind(".") > chiffres.rfind(",") else \
            chiffres.replace(".", "").replace(",", ".")
    else:
        chiffres = chiffres.replace(",", ".")
    try:
        valeur = Decimal(chiffres)
    except InvalidOperation:
        raise ValueError(f"montant illisible « {brut} »") from None
    if valeur.as_tuple().exponent < -2:
        raise ValueError(f"montant avec plus de 2 décimales « {brut} »")
    return valeur, devise


def minimiser_nom(nom: str) -> str:
    """« Laura Lawson » → « Laura L. » : assez pour reconnaître un séjour, pas plus."""
    morceaux = nom.split()
    if not morceaux:
        return ""
    return morceaux[0] if len(morceaux) == 1 else f"{morceaux[0]} {morceaux[-1][0].upper()}."


class ReservationsAirbnbFR:
    """Export « Réservations » d'Airbnb (interface en français), accessible au co-hôte.

    Colonnes observées le 22/10/2026 : Code de confirmation, Statut, Nom du voyageur, Contact, # des adultes,
    # des enfants, # des bébés, Date de début (JJ/MM/AAAA), Date de fin, # des nuits, Réservée (AAAA-MM-JJ), Annonce,
    Revenus (« 329,22 € » : montant revenant à l'hôte). « Contact » (téléphone) n'est jamais lu.
    """

    cle, version, libelle = "airbnb_reservations_fr", "1", "Airbnb — export des réservations (français)"
    requises = ("Code de confirmation", "Statut", "Nom du voyageur", "Date de début", "Date de fin", "Revenus")

    def reconnait(self, entetes: list[str]) -> bool:
        return all(c in entetes for c in self.requises)

    def lire(self, lignes: list[dict], lecture: Lecture) -> None:
        for numero, ligne in enumerate(lignes, start=2):
            motifs = []
            try:
                debut, fin = _date(ligne["Date de début"]), _date(ligne["Date de fin"])
                if fin <= debut:
                    motifs.append("la date de fin n'est pas après la date de début")
            except ValueError as e:
                motifs.append(str(e))
                debut = fin = None
            try:
                revenu, devise = montant(ligne["Revenus"])
            except ValueError as e:
                motifs.append(str(e))
                revenu, devise = None, None
            nuits = (ligne.get("# des nuits") or "").strip()
            if debut and fin and nuits.isdigit() and int(nuits) != (fin - debut).days:
                motifs.append(f"{nuits} nuits annoncées pour {(fin - debut).days} nuits entre les dates")
            code = (ligne.get("Code de confirmation") or "").strip()
            if not re.fullmatch(r"[A-Z0-9]{6,15}", code):
                motifs.append(f"code de confirmation invalide « {code} »")
            reservee = None
            if (ligne.get("Réservée") or "").strip():
                try:
                    reservee = _date(ligne["Réservée"])
                except ValueError as e:
                    motifs.append(str(e))
            if motifs:
                lecture.rejets.append((numero, motifs))
                continue
            compte = [ligne.get(c, "").strip() for c in ("# des adultes", "# des enfants", "# des bébés")]
            lecture.lignes.append(LigneReservation(
                numero=numero, code=code, statut=ligne["Statut"].strip(),
                voyageur=minimiser_nom(ligne["Nom du voyageur"]),
                voyageurs=sum(int(c) for c in compte if c.isdigit()) or None,
                debut=debut, fin=fin, reservee_le=reservee, annonce=(ligne.get("Annonce") or "").strip(),
                revenu=revenu, devise=devise))


ADAPTATEURS = [ReservationsAirbnbFR()]


def analyser(contenu: bytes) -> Lecture:
    texte = decoder(contenu)
    premiere = texte.splitlines()[0] if texte.strip() else ""
    separateur = max((";", ",", "\t"), key=premiere.count)
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=separateur)
    entetes = [e.strip() for e in (lecteur.fieldnames or [])]
    lecteur.fieldnames = entetes
    for adaptateur in ADAPTATEURS:
        if adaptateur.reconnait(entetes):
            lecture = Lecture(adaptateur.cle, adaptateur.version, adaptateur.libelle)
            adaptateur.lire(list(lecteur), lecture)
            return lecture
    attendues = "; ".join(f"{a.libelle} : {', '.join(a.requises)}" for a in ADAPTATEURS)
    raise FormatInconnu(f"Format de fichier non reconnu. Colonnes trouvées : {', '.join(entetes) or 'aucune'}. "
                        f"Formats pris en charge — {attendues}.")
