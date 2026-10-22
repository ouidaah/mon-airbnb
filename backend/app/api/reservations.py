"""Réservations et leurs mouvements financiers (formulaire « Revenu », docs/01 M5)."""

from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.depenses import verifier_montant_devise
from app.api.deps import Contexte, contexte
from app.models import MoneyMovement, Reservation
from app.schemas import Annulation, MouvementOut, ReservationIn, ReservationModif, ReservationOut
from app.services.audit import differences, instantane, journaliser
from app.services.comptes_rendus import logement

router = APIRouter(prefix="/api", tags=["réservations"])


def _sortie(r: Reservation) -> ReservationOut:
    # Revenu net : tous les mouvements sauf les taxes de séjour collectées pour l'État (flux de passage, docs/02 §2.2)
    net = sum((m.amount for m in r.movements if m.kind != "taxe_sejour_collectee"), Decimal(0))
    return ReservationOut(**instantane(r), movements=[MouvementOut.model_validate(m) for m in r.movements],
                          revenu_net=net)


def _flush_sans_chevauchement(ctx: Contexte, check_in: date, check_out: date) -> None:
    try:
        ctx.db.flush()
    except IntegrityError as erreur:
        ctx.db.rollback()
        texte = str(erreur.orig)
        if "ex_reservation_chevauchement" in texte:
            raise HTTPException(409, f"Le séjour du {check_in:%d/%m/%Y} au {check_out:%d/%m/%Y} chevauche une "
                                     "réservation existante.") from None
        if "uq_reservation_source_code" in texte:
            raise HTTPException(409, "Ce code de confirmation est déjà enregistré (doublon probable).") from None
        raise


def _reservation(ctx: Contexte, reservation_id: int) -> Reservation:
    reservation = ctx.db.get(Reservation, reservation_id)
    if reservation is None:
        raise HTTPException(404, "Réservation introuvable.")
    return reservation


@router.get("/reservations", response_model=list[ReservationOut])
def lister(annee: int | None = None, ctx: Contexte = Depends(contexte)):
    requete = select(Reservation).order_by(Reservation.check_in.desc())
    if annee:
        requete = requete.where(Reservation.check_in < date(annee + 1, 1, 1), Reservation.check_out > date(annee, 1, 1))
    return [_sortie(r) for r in ctx.db.scalars(requete)]


@router.post("/reservations", response_model=ReservationOut, status_code=201)
def creer(donnees: ReservationIn, ctx: Contexte = Depends(contexte)):
    for m in donnees.mouvements:
        verifier_montant_devise(ctx.db, m.amount, donnees.currency)
    bien = logement(ctx.db)
    reservation = Reservation(**donnees.model_dump(exclude={"mouvements"}), property_id=bien.id)
    ctx.db.add(reservation)
    _flush_sans_chevauchement(ctx, donnees.check_in, donnees.check_out)
    for m in donnees.mouvements:
        ctx.db.add(MoneyMovement(property_id=bien.id, reservation_id=reservation.id, kind=m.kind, amount=m.amount,
                                 currency=donnees.currency, movement_date=m.movement_date or donnees.check_in,
                                 source="manuel"))
    ctx.db.flush()
    ctx.db.refresh(reservation)
    journaliser(ctx.db, "reservation_creee", **ctx.journal(), entite=reservation,
                apres={**instantane(reservation),
                       "mouvements": [m.model_dump(mode="json") for m in donnees.mouvements]})
    ctx.db.commit()
    return _sortie(reservation)


@router.get("/reservations/{reservation_id}", response_model=ReservationOut)
def lire(reservation_id: int, ctx: Contexte = Depends(contexte)):
    return _sortie(_reservation(ctx, reservation_id))


@router.patch("/reservations/{reservation_id}", response_model=ReservationOut)
def modifier(reservation_id: int, donnees: ReservationModif, ctx: Contexte = Depends(contexte)):
    reservation = _reservation(ctx, reservation_id)
    if reservation.status == "annulee":
        raise HTTPException(409, "Une réservation annulée ne peut plus être modifiée.")
    if donnees.version != reservation.version:
        raise HTTPException(409, "Cette réservation a été modifiée entre-temps. Rechargez-la.")
    if donnees.check_out <= donnees.check_in:
        raise HTTPException(422, "Le départ doit être après l'arrivée.")
    avant = instantane(reservation)
    for cle, valeur in donnees.model_dump(exclude={"version"}).items():
        setattr(reservation, cle, valeur)
    reservation.version += 1
    reservation.updated_at = datetime.now(UTC)
    _flush_sans_chevauchement(ctx, donnees.check_in, donnees.check_out)
    ctx.db.refresh(reservation)
    av, ap = differences(avant, instantane(reservation))
    journaliser(ctx.db, "reservation_modifiee", **ctx.journal(), entite=reservation, avant=av, apres=ap)
    ctx.db.commit()
    return _sortie(reservation)


@router.post("/reservations/{reservation_id}/annuler", response_model=ReservationOut)
def annuler(reservation_id: int, donnees: Annulation, ctx: Contexte = Depends(contexte)):
    """Le séjour ne consomme plus de nuits ; ses dates redeviennent disponibles. Les mouvements sont conservés."""
    reservation = _reservation(ctx, reservation_id)
    if reservation.status == "annulee":
        raise HTTPException(409, "Réservation déjà annulée.")
    avant = instantane(reservation)
    reservation.status, reservation.cancel_reason = "annulee", donnees.motif
    reservation.cancelled_on = date.today()
    reservation.version += 1
    ctx.db.flush()
    av, ap = differences(avant, instantane(reservation))
    journaliser(ctx.db, "reservation_annulee", **ctx.journal(), entite=reservation, avant=av, apres=ap)
    ctx.db.commit()
    return _sortie(reservation)
