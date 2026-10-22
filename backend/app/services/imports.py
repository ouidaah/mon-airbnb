"""Import des exports Airbnb en deux temps (Sprint 4) : prévisualisation, confirmation, annulation.

Les données Airbnb sont rattachées aux séjours (champs airbnb_*) ; elles ne s'ajoutent jamais au revenu, qui reste
celui déclaré par la conciergerie. Un séjour Airbnb inconnu des comptes rendus est créé pour compter ses nuits et
signalé « non déclaré ».
"""

import hashlib
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.adaptateurs import FormatInconnu, LigneReservation, analyser
from app.models import Document, Expense, ImportBatch, ImportRow, MoneyMovement, Reservation
from app.services.audit import journaliser
from app.services.comptes_rendus import logement

TAILLE_MAX = 2 * 1024 * 1024
CHAMPS_AIRBNB = ("airbnb_check_in", "airbnb_check_out", "airbnb_revenu", "airbnb_devise", "airbnb_statut")


def _conserver_fichier(db: Session, contenu: bytes, nom: str) -> Document:
    """Fichier original conservé tel quel (type « import »), hors de la racine web, jamais servi directement."""
    empreinte = hashlib.sha256(contenu).hexdigest()
    existant = db.scalar(select(Document).where(Document.sha256 == empreinte))
    if existant:
        return existant
    cle = f"{empreinte[:2]}/{uuid.uuid4().hex}.csv"
    chemin = Path(get_settings().documents_dir) / cle
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(contenu)
    document = Document(sha256=empreinte, original_filename=nom[:255], storage_key=cle, mime_type="text/csv",
                        size_bytes=len(contenu), kind="import")
    db.add(document)
    db.flush()
    return document


def _valeurs_airbnb(ligne: LigneReservation) -> dict:
    return {"airbnb_check_in": ligne.debut, "airbnb_check_out": ligne.fin, "airbnb_revenu": ligne.revenu,
            "airbnb_devise": ligne.devise, "airbnb_statut": ligne.statut[:60]}


def _classer(db: Session, propriete: int, ligne: LigneReservation) -> tuple[str, Reservation | None, list[str]]:
    """Statut d'une ligne au regard des séjours déjà connus."""
    if ligne.annulee:
        return "ignoree", None, [f"Séjour annulé sur Airbnb (« {ligne.statut} ») : non importé."]
    par_code = db.scalar(select(Reservation).where(Reservation.confirmation_code == ligne.code))
    if par_code:
        identique = all(getattr(par_code, c) == v for c, v in _valeurs_airbnb(ligne).items())
        return ("deja_importee" if identique else "rapprochee"), par_code, []
    actives = select(Reservation).where(Reservation.property_id == propriete, Reservation.status != "annulee")
    memes_dates = db.scalar(actives.where(Reservation.check_in == ligne.debut, Reservation.check_out == ligne.fin))
    if memes_dates:
        messages = []
        if memes_dates.source != "airbnb":
            messages.append(f"Déclaré « {memes_dates.source} » par la conciergerie, mais réservé sur Airbnb.")
        return "rapprochee", memes_dates, messages
    chevauche = db.scalar(actives.where(Reservation.check_in < ligne.fin, Reservation.check_out > ligne.debut)
                          .order_by(Reservation.check_in))
    if chevauche:
        return "dates_differentes", chevauche, [
            f"Airbnb : du {ligne.debut:%d/%m/%Y} au {ligne.fin:%d/%m/%Y} ; déclaré : du "
            f"{chevauche.check_in:%d/%m/%Y} au {chevauche.check_out:%d/%m/%Y}."]
    return "nouvelle", None, ["Séjour Airbnb absent des comptes rendus : ses nuits seront comptées, son revenu "
                              "signalé « en attente de compte rendu »."]


def _normaliser(ligne: LigneReservation) -> dict:
    return {"code": ligne.code, "statut": ligne.statut, "voyageur": ligne.voyageur, "voyageurs": ligne.voyageurs,
            "debut": ligne.debut.isoformat(), "fin": ligne.fin.isoformat(),
            "reservee_le": ligne.reservee_le.isoformat() if ligne.reservee_le else None,
            "annonce": ligne.annonce, "revenu": str(ligne.revenu), "devise": ligne.devise}


def _depuis_normalise(n: dict, numero: int) -> LigneReservation:
    return LigneReservation(numero, n["code"], n["statut"], n["voyageur"], n["voyageurs"],
                            date.fromisoformat(n["debut"]), date.fromisoformat(n["fin"]),
                            date.fromisoformat(n["reservee_le"]) if n["reservee_le"] else None, n["annonce"],
                            Decimal(n["revenu"]), n["devise"])


def _compter(lignes: list[ImportRow]) -> dict:
    compte: dict = {}
    for r in lignes:
        compte[r.status] = compte.get(r.status, 0) + 1
    return compte


def previsualiser(db: Session, contenu: bytes, nom: str, *, user_id=None, ip=None) -> ImportBatch:
    if len(contenu) > TAILLE_MAX:
        raise HTTPException(413, "Fichier trop volumineux (2 Mo maximum pour un export).")
    try:
        lecture = analyser(contenu)
    except FormatInconnu as erreur:
        raise HTTPException(422, str(erreur)) from None
    bien = logement(db)
    lot = ImportBatch(property_id=bien.id, kind="airbnb_reservations", adapter_key=lecture.adaptateur,
                      adapter_version=lecture.version, original_filename=nom[:255], status="previsualise",
                      document_id=_conserver_fichier(db, contenu, nom).id)
    if lecture.lignes:
        lot.coverage_start = min(ligne.debut for ligne in lecture.lignes)
        lot.coverage_end = max(ligne.fin for ligne in lecture.lignes)
    db.add(lot)
    db.flush()
    lignes = []
    for ligne in lecture.lignes:
        statut, reservation, messages = _classer(db, bien.id, ligne)
        lignes.append(ImportRow(import_id=lot.id, row_number=ligne.numero, normalized=_normaliser(ligne),
                                status=statut, messages=messages,
                                reservation_id=reservation.id if reservation else None))
    lignes += [ImportRow(import_id=lot.id, row_number=numero, status="rejetee", messages=motifs)
               for numero, motifs in lecture.rejets]
    db.add_all(lignes)
    lot.counts = _compter(lignes)
    db.flush()
    journaliser(db, "import_previsualise", user_id=user_id, ip=ip, entite=lot,
                apres={"fichier": nom, "adaptateur": lecture.adaptateur, "lignes": lot.counts})
    db.refresh(lot)
    return lot


def confirmer(db: Session, lot: ImportBatch, *, user_id=None, ip=None) -> ImportBatch:
    """Applique l'import ; chaque ligne est reclassée au moment de la confirmation (les données ont pu changer)."""
    if lot.status != "previsualise":
        raise HTTPException(409, "Seul un import en prévisualisation peut être confirmé.")
    bien = logement(db)
    for rang in lot.rows:
        if rang.status == "rejetee" or rang.normalized is None:
            continue
        ligne = _depuis_normalise(rang.normalized, rang.row_number)
        statut, reservation, messages = _classer(db, bien.id, ligne)
        rang.status, rang.messages = statut, messages
        if statut in ("ignoree", "deja_importee"):
            rang.reservation_id = reservation.id if reservation else None
            continue
        if statut == "nouvelle":
            reservation = Reservation(property_id=bien.id, source="airbnb", confirmation_code=ligne.code,
                                      booked_on=ligne.reservee_le, check_in=ligne.debut, check_out=ligne.fin,
                                      guest_label=ligne.voyageur or None, guests_count=ligne.voyageurs,
                                      currency=bien.default_currency, airbnb_import_id=lot.id,
                                      **_valeurs_airbnb(ligne))
            db.add(reservation)
            db.flush()
            rang.created_reservation = True
        else:
            rang.normalized = {**rang.normalized, "avant": {
                c: (str(getattr(reservation, c)) if getattr(reservation, c) is not None else None)
                for c in (*CHAMPS_AIRBNB, "confirmation_code", "airbnb_import_id")}}
            for champ, valeur in _valeurs_airbnb(ligne).items():
                setattr(reservation, champ, valeur)
            reservation.airbnb_import_id = lot.id
            if reservation.source == "airbnb" and reservation.confirmation_code is None:
                reservation.confirmation_code = ligne.code
        rang.reservation_id = reservation.id
    lot.status, lot.confirmed_at = "confirme", datetime.now(UTC)
    lot.counts = _compter(lot.rows)
    db.flush()
    journaliser(db, "import_confirme", user_id=user_id, ip=ip, entite=lot, apres={"lignes": lot.counts})
    return lot


def annuler(db: Session, lot: ImportBatch, *, user_id=None, ip=None) -> ImportBatch:
    """Annule un import. S'il était confirmé, défait ses effets tant qu'aucun compte rendu ne s'y est rattaché."""
    if lot.status == "annule":
        raise HTTPException(409, "Import déjà annulé.")
    if lot.status == "confirme":
        for rang in lot.rows:
            if not rang.reservation_id or rang.status not in ("nouvelle", "rapprochee", "dates_differentes"):
                continue
            reservation = db.get(Reservation, rang.reservation_id)
            if rang.created_reservation:
                lie = db.scalar(select(exists().where(MoneyMovement.reservation_id == reservation.id))) or \
                    db.scalar(select(exists().where(Expense.reservation_id == reservation.id))) or \
                    reservation.statement_id is not None
                if lie:
                    raise HTTPException(409, f"Le séjour du {reservation.check_in:%d/%m/%Y} créé par cet import "
                                             "est désormais repris dans un compte rendu : l'import ne peut plus "
                                             "être annulé.")
        a_supprimer = []
        for rang in lot.rows:
            if not rang.reservation_id or rang.status not in ("nouvelle", "rapprochee", "dates_differentes"):
                continue
            reservation = db.get(Reservation, rang.reservation_id)
            if rang.created_reservation:
                a_supprimer.append(reservation)
                rang.reservation_id = None  # la ligne d'import ne référence plus le séjour avant sa suppression
            else:
                avant = rang.normalized.get("avant", {})
                for champ in (*CHAMPS_AIRBNB, "confirmation_code"):
                    valeur = avant.get(champ)
                    if champ in ("airbnb_check_in", "airbnb_check_out") and valeur:
                        valeur = date.fromisoformat(valeur)
                    elif champ == "airbnb_revenu" and valeur:
                        valeur = Decimal(valeur)
                    setattr(reservation, champ, valeur)
                ancien_lot = avant.get("airbnb_import_id")
                reservation.airbnb_import_id = int(ancien_lot) if ancien_lot else None
        db.flush()
        for reservation in a_supprimer:
            db.delete(reservation)
    lot.status, lot.cancelled_at = "annule", datetime.now(UTC)
    db.flush()
    journaliser(db, "import_annule", user_id=user_id, ip=ip, entite=lot)
    return lot
