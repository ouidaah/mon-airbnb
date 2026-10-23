"""Formats d'échange de l'API. Les montants circulent en chaînes décimales ; un float JSON est refusé."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator


def _refuser_float(valeur):
    if isinstance(valeur, float):
        raise ValueError("montant envoyé en nombre à virgule flottante : l'envoyer en texte, ex. \"12500\"")
    return valeur


def _normaliser(valeur: Decimal) -> Decimal:
    return valeur.quantize(Decimal("0.01"))  # même forme que NUMERIC(14, 2) en base


Montant = Annotated[Decimal, BeforeValidator(_refuser_float), Field(max_digits=14, decimal_places=2),
                    AfterValidator(_normaliser)]
MontantPositif = Annotated[Montant, Field(gt=0)]
Taux = Annotated[Decimal, BeforeValidator(_refuser_float), Field(ge=0, le=1, max_digits=6, decimal_places=4)]
Texte = Annotated[str, Field(max_length=200)]


class Sortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Référentiels ---

class CategorieIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    nature: Literal["exploitation", "investissement", "hors_resultat"] = "exploitation"
    parent_id: int | None = None
    is_active: bool = True


class CategorieOut(Sortie):
    id: int
    name: str
    nature: str
    parent_id: int | None
    system_key: str | None
    is_active: bool


class FournisseurIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    kind: Literal["conciergerie", "bailleur", "artisan", "fournisseur", "administration", "autre"] = "autre"
    contact: str | None = None
    notes: str | None = None
    is_active: bool = True


class FournisseurOut(Sortie):
    id: int
    name: str
    kind: str
    contact: str | None
    notes: str | None
    is_active: bool


class LogementOut(Sortie):
    id: int
    name: str
    address: str | None
    city: str | None
    default_currency: str
    commercial_start: date | None
    airbnb_listing_id: str | None


# --- Comptes rendus ---

Source = Literal["airbnb", "agence", "direct", "autre"]


class SejourDeclare(BaseModel):
    guest_label: Annotated[str, Field(max_length=60)] = ""
    source: Source
    check_in: date
    check_out: date
    amount: MontantPositif
    note: str | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.check_out <= self.check_in:
            raise ValueError(f"le départ ({self.check_out}) doit être après l'arrivée ({self.check_in})")
        return self


class ChargeDeclaree(BaseModel):
    label: Annotated[str, Field(min_length=1, max_length=200)]
    amount: Annotated[Montant, Field(ge=0)] | None = None  # None ou 0 : montant non renseigné par la conciergerie
    category_id: int | None = None  # sinon, déduite du libellé
    note: str | None = None


class TotauxDeclares(BaseModel):
    revenue: Montant | None = None
    expenses: Montant | None = None
    profit: Montant | None = None
    commission: Montant | None = None
    owner_amount: Montant | None = None
    cumulative_revenue: Montant | None = None
    cumulative_profit: Montant | None = None
    remaining: Montant | None = None


class CompteRenduIn(BaseModel):
    number: Annotated[int, Field(ge=1)]
    period_start: date
    period_end: date
    received_on: date | None = None
    commission_rate: Taux | None = None  # par défaut : taux du contrat en vigueur au début de la période
    sejours: list[SejourDeclare] = []
    charges: list[ChargeDeclaree] = []
    declare: TotauxDeclares = TotauxDeclares()
    notes: str | None = None

    @model_validator(mode="after")
    def _periode(self):
        if self.period_end <= self.period_start:
            raise ValueError("la fin de période doit être après le début")
        return self


class EcartOut(BaseModel):
    libelle: str
    declare: Decimal
    recalcule: Decimal
    ecart: Decimal


class LigneCompteRenduOut(Sortie):
    id: int
    kind: str
    position: int
    label_as_written: str
    amount_as_written: Decimal | None
    reservation_id: int | None
    expense_id: int | None
    note: str | None


class CompteRenduOut(BaseModel):
    id: int
    number: int
    period_start: date
    period_end: date
    received_on: date | None
    status: str
    commission_rate: Decimal
    notes: str | None
    chiffre_affaires: Decimal
    charges: Decimal
    benefice: Decimal
    commission_theorique: Decimal
    part_proprietaire_theorique: Decimal
    declare: TotauxDeclares
    ecarts: list[EcartOut]
    nuits: int
    sejours: int
    justificatifs_manquants: int
    lignes: list[LigneCompteRenduOut] = []


class SoldeOut(BaseModel):
    parts_declarees: Decimal
    parts_recalculees: Decimal
    versements_recus: Decimal
    solde_du_declare: Decimal
    solde_du_recalcule: Decimal
    nombre_comptes_rendus: int
    dernier_compte_rendu_fin: date | None
    plus_ancienne_part_non_versee: date | None
    regularisation_commission: Decimal | None = None  # commission prise en trop si le loyer est déduit du bénéfice
    solde_du_regularise: Decimal | None = None


# --- Versements ---

class VersementIn(BaseModel):
    payer: Literal["airbnb", "conciergerie", "voyageur", "autre"] = "conciergerie"
    payout_date: date
    amount: MontantPositif
    currency: Annotated[str, Field(min_length=3, max_length=3)] = "XOF"
    reference: Annotated[str, Field(max_length=80)] | None = None
    payment_method: Literal["virement", "especes", "mobile_money", "cheque", "autre"] | None = None
    destination_label: Annotated[str, Field(max_length=120)] | None = None
    notes: str | None = None


class VersementOut(Sortie):
    id: int
    payer: str
    payout_date: date
    amount: Decimal
    currency: str
    reference: str | None
    payment_method: str | None
    destination_label: str | None
    notes: str | None


# --- Dépenses ---

Statut = Literal["a_payer", "paye", "a_verifier", "annule"]
MoyenPaiement = Literal["especes", "virement", "mobile_money", "carte", "cheque", "paye_par_conciergerie",
                        "retenu_sur_reversement", "autre"]


class DepenseIn(BaseModel):
    category_id: int
    supplier_id: int | None = None
    label: Annotated[str, Field(min_length=1, max_length=200)]
    expense_date: date
    payment_date: date | None = None
    service_period_start: date | None = None
    service_period_end: date | None = None
    invoice_number: Annotated[str, Field(max_length=60)] | None = None
    amount_excl_tax: Montant | None = None
    tax_amount: Montant | None = None
    amount_total: MontantPositif
    currency: Annotated[str, Field(min_length=3, max_length=3)] = "XOF"
    is_credit_note: bool = False
    payment_method: MoyenPaiement | None = None
    status: Literal["a_payer", "paye", "a_verifier"] = "a_verifier"
    reservation_id: int | None = None
    owner_approved: bool = False
    comments: str | None = None

    @model_validator(mode="after")
    def _coherence(self):
        if self.amount_excl_tax is not None and self.tax_amount is not None \
                and self.amount_excl_tax + self.tax_amount != self.amount_total:
            raise ValueError("HT + taxes doit être égal au montant total")
        if self.status == "paye" and self.payment_date is None:
            raise ValueError("une dépense payée doit avoir une date de paiement")
        debut, fin = self.service_period_start, self.service_period_end
        if debut and fin and fin < debut:
            raise ValueError("la fin de la période couverte précède son début")
        return self


class DepenseModif(DepenseIn):
    version: int


class Annulation(BaseModel):
    motif: Annotated[str, Field(min_length=3, max_length=500)]


class DocumentOut(Sortie):
    id: int
    original_filename: str
    mime_type: str
    size_bytes: int
    kind: str


class DepenseOut(Sortie):
    id: int
    category_id: int
    supplier_id: int | None
    label: str
    expense_date: date
    payment_date: date | None
    service_period_start: date | None
    service_period_end: date | None
    invoice_number: str | None
    amount_excl_tax: Decimal | None
    tax_amount: Decimal | None
    amount_total: Decimal
    currency: str
    is_credit_note: bool
    payment_method: str | None
    status: str
    reservation_id: int | None
    statement_id: int | None
    owner_approved: bool
    cancel_reason: str | None
    comments: str | None
    origin: str
    version: int
    documents: list[DocumentOut]


class DepensesOut(BaseModel):
    depenses: list[DepenseOut]
    total_par_devise: dict[str, Decimal]
    nombre: int


class HistoriqueOut(BaseModel):
    at: str
    action: str
    avant: dict | None
    apres: dict | None


# --- Réservations ---

TypeMouvement = Literal["montant_declare", "hebergement", "menage_voyageur", "frais_service_hote", "taxe_retenue",
                        "taxe_sejour_collectee", "ajustement", "remboursement", "indemnite_annulation", "resolution",
                        "autre_retenue"]


class MouvementIn(BaseModel):
    kind: TypeMouvement
    amount: Montant
    movement_date: date | None = None

    @field_validator("amount")
    @classmethod
    def _non_nul(cls, v):
        if v == 0:
            raise ValueError("montant nul")
        return v


class MouvementOut(Sortie):
    id: int
    kind: str
    amount: Decimal
    currency: str
    movement_date: date
    source: str


class ReservationIn(BaseModel):
    source: Source
    confirmation_code: Annotated[str, Field(max_length=40)] | None = None
    booked_on: date | None = None
    check_in: date
    check_out: date
    guest_label: Annotated[str, Field(max_length=60)] | None = None
    guests_count: Annotated[int, Field(ge=1, le=50)] | None = None
    currency: Annotated[str, Field(min_length=3, max_length=3)] = "XOF"
    notes: str | None = None
    mouvements: list[MouvementIn] = []

    @model_validator(mode="after")
    def _dates(self):
        if self.check_out <= self.check_in:
            raise ValueError("le départ doit être après l'arrivée")
        return self


class ReservationModif(BaseModel):
    version: int
    confirmation_code: Annotated[str, Field(max_length=40)] | None = None
    booked_on: date | None = None
    check_in: date
    check_out: date
    guest_label: Annotated[str, Field(max_length=60)] | None = None
    guests_count: Annotated[int, Field(ge=1, le=50)] | None = None
    notes: str | None = None


class ReservationOut(Sortie):
    id: int
    source: str
    confirmation_code: str | None
    booked_on: date | None
    check_in: date
    check_out: date
    nights: int
    status: str
    cancel_reason: str | None
    guest_label: str | None
    guests_count: int | None
    currency: str
    statement_id: int | None
    notes: str | None
    version: int
    movements: list[MouvementOut]
    revenu_net: Decimal
