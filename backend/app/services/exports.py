"""Exports CSV et Excel (Sprint 6, lot 6b).

CSV : séparateur « ; », virgule décimale, dates jj/mm/aaaa, UTF-8 avec BOM — le fichier s'ouvre tel quel dans Excel
en français. XLSX : vrais nombres et vraies dates (formules et tris possibles), montants au format « # ##0 ».
Les montants viennent des mêmes calculs que les écrans : le total d'un export est celui du tableau de bord.
"""

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Anomaly,
    ConciergeStatement,
    Expense,
    ExpenseCategory,
    ExpenseDocument,
    Reservation,
    Supplier,
)
from app.services import anomalies, comptes_rendus, internet
from app.services.euros import en_euros
from app.services.tableau import tableau_de_bord

MONTANT, EUROS, ENTIER, DATE, TEXTE, POURCENT = "montant", "euros", "entier", "date", "texte", "pourcent"


@dataclass(frozen=True)
class Colonne:
    titre: str
    genre: str = TEXTE


@dataclass(frozen=True)
class Jeu:
    titre: str
    colonnes: list[Colonne]
    lignes: list[list]


def _d(valeur) -> Decimal | None:
    return None if valeur is None else Decimal(str(valeur))


def _jour(valeur) -> date | None:
    if valeur is None or isinstance(valeur, date) and not isinstance(valeur, datetime):
        return valeur
    return valeur.date() if isinstance(valeur, datetime) else date.fromisoformat(str(valeur)[:10])


def depenses(db: Session) -> Jeu:
    categories = {c.id: c.name for c in db.scalars(select(ExpenseCategory))}
    fournisseurs = {f.id: f.name for f in db.scalars(select(Supplier))}
    numeros = {c.id: c.number for c in db.scalars(select(ConciergeStatement))}
    avec_piece = set(db.scalars(select(ExpenseDocument.expense_id)))
    lignes = [[d.expense_date, d.label, categories.get(d.category_id), fournisseurs.get(d.supplier_id),
               -d.amount_total if d.is_credit_note else d.amount_total, d.currency, d.status, d.payment_method,
               numeros.get(d.statement_id), "oui" if d.id in avec_piece else "non", d.invoice_number, d.comments]
              for d in db.scalars(select(Expense).order_by(Expense.expense_date, Expense.id))]
    return Jeu("Dépenses", [Colonne("Date", DATE), Colonne("Libellé"), Colonne("Catégorie"), Colonne("Fournisseur"),
                            Colonne("Montant", MONTANT), Colonne("Devise"), Colonne("Statut"),
                            Colonne("Mode de paiement"), Colonne("Compte rendu n°", ENTIER),
                            Colonne("Justificatif"), Colonne("N° de facture"), Colonne("Commentaire")], lignes)


def sejours(db: Session) -> Jeu:
    numeros = {c.id: c.number for c in db.scalars(select(ConciergeStatement))}
    lignes = []
    for r in db.scalars(select(Reservation).order_by(Reservation.check_in)):
        net = sum((m.amount for m in r.movements if m.kind != "taxe_sejour_collectee"), Decimal(0))
        lignes.append([r.check_in, r.check_out, r.nights, r.source, r.confirmation_code, r.guest_label, r.status,
                       net, r.currency, numeros.get(r.statement_id)])
    return Jeu("Séjours", [Colonne("Arrivée", DATE), Colonne("Départ", DATE), Colonne("Nuits", ENTIER),
                           Colonne("Canal"), Colonne("Code"), Colonne("Voyageur"), Colonne("Statut"),
                           Colonne("Revenu net", MONTANT), Colonne("Devise"), Colonne("Compte rendu n°", ENTIER)],
               lignes)


def comptes_rendus_jeu(db: Session) -> Jeu:
    lignes = [[c.number, c.period_start, c.period_end, c.sejours, c.nuits, c.chiffre_affaires, c.charges, c.benefice,
               c.commission_theorique, c.part_proprietaire_theorique, _d(c.declare.commission),
               _d(c.declare.owner_amount), len(c.ecarts), c.justificatifs_manquants] for c in comptes_rendus.tous(db)]
    return Jeu("Comptes rendus", [
        Colonne("N°", ENTIER), Colonne("Début", DATE), Colonne("Fin", DATE), Colonne("Séjours", ENTIER),
        Colonne("Nuits", ENTIER), Colonne("Chiffre d'affaires", MONTANT), Colonne("Charges", MONTANT),
        Colonne("Bénéfice", MONTANT), Colonne("Commission recalculée", MONTANT),
        Colonne("Part propriétaire recalculée", MONTANT), Colonne("Commission déclarée", MONTANT),
        Colonne("Part propriétaire déclarée", MONTANT), Colonne("Écarts", ENTIER),
        Colonne("Justificatifs manquants", ENTIER)], lignes)


def mensuel(db: Session) -> Jeu:
    t = tableau_de_bord(db, None, None)
    couverture = {"complet": "complet", "partiel": "partiel", "non_couvert": "données insuffisantes"}
    lignes = [[m["mois"], couverture.get(m["couverture"], m["couverture"]), _d(m["revenu_net"]), _d(m["depenses"]),
               _d(m["loyer"]), _d(m["commission"]), _d(m["investissements"]), _d(m["resultat"]),
               _d(m["encaissements"]), _d(m["decaissements"]), _d(m["tresorerie"]), m["nuits_occupees"],
               m["nuits_reservables"], _d(m["taux_occupation"]), m["sejours"]] for m in t["mois"]]
    return Jeu("Historique mensuel", [
        Colonne("Mois"), Colonne("Couverture"), Colonne("Revenu net", MONTANT), Colonne("Dépenses", MONTANT),
        Colonne("Loyer et charges locatives", MONTANT), Colonne("Commission", MONTANT),
        Colonne("Investissements", MONTANT), Colonne("Résultat estimé", MONTANT), Colonne("Encaissements", MONTANT),
        Colonne("Décaissements", MONTANT), Colonne("Trésorerie", MONTANT), Colonne("Nuits occupées", ENTIER),
        Colonne("Nuits réservables", ENTIER), Colonne("Taux d'occupation (%)", POURCENT),
        Colonne("Séjours", ENTIER)], lignes)


def points(db: Session, masquees: frozenset[str] = frozenset()) -> Jeu:
    gravite = {"important": "important", "a_verifier": "à vérifier", "info": "information"}
    lignes = [[a.detected_at, anomalies.REGLES.get(a.rule_key, a.rule_key), gravite.get(a.severity, a.severity),
               a.status, a.title, a.message, a.amount, a.resolution_note]
              for a in db.scalars(select(Anomaly).where(Anomaly.rule_key.not_in(masquees))
                                  .order_by(Anomaly.detected_at, Anomaly.id))]
    return Jeu("Points à vérifier", [Colonne("Détecté le", DATE), Colonne("Contrôle"), Colonne("Gravité"),
                                     Colonne("Statut"), Colonne("Titre"), Colonne("Détail"),
                                     Colonne("Montant", MONTANT), Colonne("Note")], lignes)


def internet_jeu(db: Session) -> Jeu:
    r = internet.rapprochement(db)
    lignes = [[_jour(x["jour"]), x["compte"], _d(x["montant"]), _jour(x["jusqu_au"]),
               "oui" if x["paye_en_ligne"] else "non"] for x in r["recharges"]]
    return Jeu("Rechargements internet", [Colonne("Rechargé le", DATE), Colonne("Compte Isocel"),
                                          Colonne("Montant", MONTANT), Colonne("Illimité jusqu'au", DATE),
                                          Colonne("Payé en ligne")], lignes)


def avec_euros(jeu: Jeu) -> Jeu:
    """Ajoute après chaque colonne de montant sa contre-valeur en euros (parité fixe, au centime).

    Si le jeu a une colonne « Devise », une ligne déjà en euros est recopiée telle quelle et une autre devise reste
    vide ; sinon les montants sont en FCFA.
    """
    titres = [c.titre for c in jeu.colonnes]
    i_devise = titres.index("Devise") if "Devise" in titres else None
    colonnes, positions = [], []
    for i, c in enumerate(jeu.colonnes):
        colonnes.append(c)
        if c.genre == MONTANT:
            colonnes.append(Colonne(f"{c.titre} (€)", EUROS))
            positions.append(i)

    def euros(valeur, devise):
        if valeur is None or devise not in ("XOF", "EUR"):
            return None
        return Decimal(valeur) if devise == "EUR" else en_euros(valeur)

    lignes = []
    for ligne in jeu.lignes:
        devise = ligne[i_devise] if i_devise is not None else "XOF"
        nouvelle = []
        for i, valeur in enumerate(ligne):
            nouvelle.append(valeur)
            if i in positions:
                nouvelle.append(euros(valeur, devise))
        lignes.append(nouvelle)
    return Jeu(jeu.titre, colonnes, lignes)


JEUX: dict[str, Callable[[Session], Jeu]] = {
    "depenses": depenses, "sejours": sejours, "comptes-rendus": comptes_rendus_jeu, "mensuel": mensuel,
    "points": points, "internet": internet_jeu,
}


_NON_TEXTE = (DATE, MONTANT, EUROS, POURCENT, ENTIER)


def _neutraliser(valeur, genre: str):
    """Un texte qui commence par = + - @ (ou tabulation) serait lu comme une formule par Excel : on le préfixe d'une
    apostrophe. Les nombres et les dates ne sont pas concernés."""
    if genre not in _NON_TEXTE and isinstance(valeur, str) and valeur.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + valeur
    return valeur


def _texte_csv(valeur, genre: str) -> str:
    if valeur is None:
        return ""
    if genre == DATE:
        return f"{_jour(valeur):%d/%m/%Y}"
    if genre in (MONTANT, EUROS, POURCENT):
        return format(Decimal(valeur).normalize() if genre == POURCENT else Decimal(valeur).quantize(Decimal("0.01")),
                      "f").replace(".", ",")
    return str(_neutraliser(valeur, genre))


def en_csv(jeu: Jeu) -> bytes:
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    ecrivain.writerow([c.titre for c in jeu.colonnes])
    for ligne in jeu.lignes:
        ecrivain.writerow([_texte_csv(v, c.genre) for v, c in zip(ligne, jeu.colonnes, strict=True)])
    return ("﻿" + tampon.getvalue()).encode("utf-8")


def en_xlsx(jeu: Jeu) -> bytes:
    classeur = Workbook()
    feuille = classeur.active
    feuille.title = jeu.titre[:31]
    feuille.append([c.titre for c in jeu.colonnes])
    for cellule in feuille[1]:
        cellule.font = Font(bold=True)
    formats = {MONTANT: "#,##0", EUROS: "#,##0.00", ENTIER: "0", DATE: "DD/MM/YYYY", POURCENT: "0.0"}
    for ligne in jeu.lignes:
        feuille.append([_jour(v) if c.genre == DATE else _neutraliser(v, c.genre)
                        for v, c in zip(ligne, jeu.colonnes, strict=True)])
    for i, colonne in enumerate(jeu.colonnes, start=1):
        lettre = get_column_letter(i)
        if colonne.genre in formats:
            for cellule in feuille[lettre][1:]:
                cellule.number_format = formats[colonne.genre]
        largeur = max([len(colonne.titre)] + [len(_texte_csv(c.value, colonne.genre)) for c in feuille[lettre][1:]])
        feuille.column_dimensions[lettre].width = min(max(10, largeur + 2), 60)
    feuille.freeze_panes = "A2"
    tampon = io.BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()
