"""Dépenses et justificatifs. Aucune suppression : annulation motivée, historique avant/après."""

import hashlib
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte
from app.core.config import get_settings
from app.models import (
    AuditLog,
    ConciergeStatement,
    Currency,
    Document,
    Expense,
    ExpenseCategory,
    ExpenseDocument,
    MoneyMovement,
    Reservation,
    Supplier,
)
from app.schemas import Annulation, DepenseIn, DepenseModif, DepenseOut, DepensesOut, DocumentOut, HistoriqueOut
from app.services.audit import differences, instantane, journaliser
from app.services.comptes_rendus import logement

router = APIRouter(prefix="/api", tags=["dépenses"])

# Signatures binaires acceptées : le contenu doit correspondre, l'extension ne suffit pas
SIGNATURES = {
    b"%PDF-": ("application/pdf", ".pdf"),
    b"\xff\xd8\xff": ("image/jpeg", ".jpg"),
    b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
}
EXTENSIONS = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def verifier_montant_devise(db: Session, montant: Decimal | None, devise: str) -> None:
    monnaie = db.get(Currency, devise)
    if monnaie is None:
        raise HTTPException(422, f"Devise inconnue : {devise}")
    if montant is not None and montant != montant.quantize(Decimal(1).scaleb(-monnaie.minor_units)):
        raise HTTPException(422, f"Le {devise} s'exprime avec {monnaie.minor_units} décimale(s) : {montant} invalide.")


def _verifier(ctx: Contexte, d: DepenseIn) -> None:
    categorie = ctx.db.get(ExpenseCategory, d.category_id)
    if categorie is None or not categorie.is_active:
        raise HTTPException(422, "Catégorie inconnue ou désactivée.")
    if d.supplier_id is not None and ctx.db.get(Supplier, d.supplier_id) is None:
        raise HTTPException(422, "Fournisseur inconnu.")
    for montant in (d.amount_total, d.amount_excl_tax, d.tax_amount):
        verifier_montant_devise(ctx.db, montant, d.currency)
    if d.reservation_id is not None:
        if ctx.db.get(Reservation, d.reservation_id) is None:
            raise HTTPException(422, "Réservation inconnue.")
        # Règle anti double comptage n°1 (docs/02 §2.2)
        if categorie.system_key == "frais_airbnb" and ctx.db.scalar(select(exists().where(
                MoneyMovement.reservation_id == d.reservation_id, MoneyMovement.kind == "frais_service_hote"))):
            raise HTTPException(409, "Les frais Airbnb de cette réservation sont déjà déduits de son revenu net : "
                                     "les enregistrer ici les compterait deux fois.")


def _depense(ctx: Contexte, depense_id: int) -> Expense:
    depense = ctx.db.get(Expense, depense_id)
    if depense is None:
        raise HTTPException(404, "Dépense introuvable.")
    return depense


@router.get("/depenses", response_model=DepensesOut)
def lister(du: date | None = None, au: date | None = None, categorie_id: int | None = None,
           statut: str | None = None, sans_justificatif: bool = False, compte_rendu_id: int | None = None,
           ctx: Contexte = Depends(contexte)):
    requete = select(Expense).order_by(Expense.expense_date.desc(), Expense.id.desc())
    if du:
        requete = requete.where(Expense.expense_date >= du)
    if au:
        requete = requete.where(Expense.expense_date <= au)
    if categorie_id:
        requete = requete.where(Expense.category_id == categorie_id)
    if statut:
        requete = requete.where(Expense.status == statut)
    if compte_rendu_id:
        requete = requete.where(Expense.statement_id == compte_rendu_id)
    if sans_justificatif:
        # La commission générée est justifiée par le compte rendu lui-même
        requete = requete.where(~exists().where(ExpenseDocument.expense_id == Expense.id),
                                ~exists().where(ConciergeStatement.commission_expense_id == Expense.id))
    depenses = ctx.db.scalars(requete).all()
    totaux: dict[str, Decimal] = {}
    for d in depenses:
        if d.status != "annule":
            totaux[d.currency] = totaux.get(d.currency, Decimal(0)) + (-d.amount_total if d.is_credit_note
                                                                       else d.amount_total)
    return DepensesOut(depenses=depenses, total_par_devise=totaux, nombre=len(depenses))


@router.post("/depenses", response_model=DepenseOut, status_code=201)
def creer(donnees: DepenseIn, ctx: Contexte = Depends(contexte)):
    _verifier(ctx, donnees)
    depense = Expense(**donnees.model_dump(), property_id=logement(ctx.db).id, origin="manuel")
    ctx.db.add(depense)
    ctx.db.flush()
    journaliser(ctx.db, "depense_creee", **ctx.journal(), entite=depense, apres=instantane(depense))
    ctx.db.commit()
    return depense


@router.get("/depenses/{depense_id}", response_model=DepenseOut)
def lire(depense_id: int, ctx: Contexte = Depends(contexte)):
    return _depense(ctx, depense_id)


@router.patch("/depenses/{depense_id}", response_model=DepenseOut)
def modifier(depense_id: int, donnees: DepenseModif, ctx: Contexte = Depends(contexte)):
    depense = _depense(ctx, depense_id)
    if depense.status == "annule":
        raise HTTPException(409, "Une dépense annulée ne peut plus être modifiée.")
    if donnees.version != depense.version:
        raise HTTPException(409, "Cette dépense a été modifiée entre-temps. Rechargez-la avant de l'enregistrer.")
    _verifier(ctx, donnees)
    avant = instantane(depense)
    for cle, valeur in donnees.model_dump(exclude={"version"}).items():
        setattr(depense, cle, valeur)
    depense.version += 1
    depense.updated_at = datetime.now(UTC)
    ctx.db.flush()
    av, ap = differences(avant, instantane(depense))
    journaliser(ctx.db, "depense_modifiee", **ctx.journal(), entite=depense, avant=av, apres=ap)
    ctx.db.commit()
    return depense


@router.post("/depenses/{depense_id}/annuler", response_model=DepenseOut)
def annuler(depense_id: int, donnees: Annulation, ctx: Contexte = Depends(contexte)):
    depense = _depense(ctx, depense_id)
    if depense.status == "annule":
        raise HTTPException(409, "Dépense déjà annulée.")
    avant = instantane(depense)
    depense.status, depense.cancel_reason = "annule", donnees.motif
    depense.cancelled_at = depense.updated_at = datetime.now(UTC)
    depense.version += 1
    ctx.db.flush()
    av, ap = differences(avant, instantane(depense))
    journaliser(ctx.db, "depense_annulee", **ctx.journal(), entite=depense, avant=av, apres=ap)
    ctx.db.commit()
    return depense


@router.get("/depenses/{depense_id}/historique", response_model=list[HistoriqueOut])
def historique(depense_id: int, ctx: Contexte = Depends(contexte)):
    _depense(ctx, depense_id)
    lignes = ctx.db.scalars(select(AuditLog).where(AuditLog.entity_type == "expense", AuditLog.entity_id == depense_id)
                            .order_by(AuditLog.at, AuditLog.id))
    return [HistoriqueOut(at=e.at.isoformat(), action=e.action, avant=e.before, apres=e.after) for e in lignes]


# --- Justificatifs ---

@router.post("/justificatifs", status_code=201)
async def deposer(fichier: UploadFile = File(...), kind: str = Form("facture"), ctx: Contexte = Depends(contexte)):
    settings = get_settings()
    contenu = await fichier.read(settings.upload_max_bytes + 1)
    if len(contenu) > settings.upload_max_bytes:
        raise HTTPException(413, f"Fichier trop volumineux ({settings.upload_max_bytes // 1024 // 1024} Mo maximum).")
    if not contenu:
        raise HTTPException(422, "Fichier vide.")
    detecte = next((v for sig, v in SIGNATURES.items() if contenu.startswith(sig)), None)
    extension = Path(fichier.filename or "").suffix.lower()
    if detecte is None or EXTENSIONS.get(extension) != detecte[0]:
        raise HTTPException(415, "Type de fichier refusé : seuls les PDF, JPG et PNG authentiques sont acceptés.")
    if kind not in {"facture", "recu", "releve", "contrat", "rapport_conciergerie", "autre"}:
        raise HTTPException(422, "Type de justificatif inconnu.")

    empreinte = hashlib.sha256(contenu).hexdigest()
    existant = ctx.db.scalar(select(Document).where(Document.sha256 == empreinte))
    if existant:
        return {"document": DocumentOut.model_validate(existant), "deja_present": True}

    cle = f"{empreinte[:2]}/{uuid.uuid4().hex}{detecte[1]}"
    chemin = Path(settings.documents_dir) / cle
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(contenu)
    document = Document(sha256=empreinte, original_filename=(fichier.filename or "fichier")[:255], storage_key=cle,
                        mime_type=detecte[0], size_bytes=len(contenu), kind=kind)
    ctx.db.add(document)
    ctx.db.flush()
    journaliser(ctx.db, "justificatif_depose", **ctx.journal(), entite=document, apres=instantane(document))
    ctx.db.commit()
    return {"document": DocumentOut.model_validate(document), "deja_present": False}


@router.get("/justificatifs/{document_id}/fichier")
def telecharger(document_id: int, ctx: Contexte = Depends(contexte)):
    document = ctx.db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Justificatif introuvable.")
    chemin = Path(get_settings().documents_dir) / document.storage_key
    if not chemin.is_file():
        raise HTTPException(410, "Fichier absent du stockage : restaurer la dernière sauvegarde.")
    journaliser(ctx.db, "justificatif_consulte", **ctx.journal(), entite=document)
    ctx.db.commit()
    return FileResponse(chemin, media_type=document.mime_type, filename=document.original_filename,
                        content_disposition_type="inline",
                        headers={"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff",
                                 "Cache-Control": "private, no-store"})


@router.post("/depenses/{depense_id}/justificatifs/{document_id}", response_model=DepenseOut)
def lier(depense_id: int, document_id: int, ctx: Contexte = Depends(contexte)):
    depense = _depense(ctx, depense_id)
    if ctx.db.get(Document, document_id) is None:
        raise HTTPException(404, "Justificatif introuvable.")
    if not ctx.db.get(ExpenseDocument, (depense_id, document_id)):
        ctx.db.add(ExpenseDocument(expense_id=depense_id, document_id=document_id))
        journaliser(ctx.db, "justificatif_lie", **ctx.journal(), entite=depense, apres={"document_id": document_id})
        ctx.db.commit()
        ctx.db.refresh(depense)
    return depense


@router.delete("/depenses/{depense_id}/justificatifs/{document_id}", response_model=DepenseOut)
def delier(depense_id: int, document_id: int, ctx: Contexte = Depends(contexte)):
    """Retire le lien (le fichier, lui, est conservé)."""
    depense = _depense(ctx, depense_id)
    lien = ctx.db.get(ExpenseDocument, (depense_id, document_id))
    if lien:
        ctx.db.delete(lien)
        journaliser(ctx.db, "justificatif_delie", **ctx.journal(), entite=depense, avant={"document_id": document_id})
        ctx.db.commit()
        ctx.db.refresh(depense)
    return depense
