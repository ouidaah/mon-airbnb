"""Comptes rendus de la conciergerie : saisie, recalcul, écarts, solde dû (docs/07, 08, 09).

Un compte rendu saisi crée, dans une seule transaction :
- une réservation et un mouvement « montant déclaré » par séjour (montant tel qu'écrit par la conciergerie) ;
- une dépense « payée par la conciergerie » par charge, rattachée à la période du compte rendu ;
- une ligne de compte rendu conservant le libellé et le montant tels qu'écrits.
"""

import json
import unicodedata
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.calculs import controler_compte_rendu, nuits, tronquer
from app.models import (
    ConciergeStatement,
    ConciergeStatementLine,
    Expense,
    ExpenseCategory,
    ExpenseDocument,
    MoneyMovement,
    Payout,
    Property,
    Reservation,
    Supplier,
)
from app.schemas import (
    ChargeDeclaree,
    CompteRenduIn,
    CompteRenduOut,
    EcartOut,
    LigneCompteRenduOut,
    SejourDeclare,
    SoldeOut,
    TotauxDeclares,
)
from app.services.audit import instantane, journaliser

TOLERANCE = Decimal("1")  # arrondis de la conciergerie (commission à l'unité inférieure)
CENTIME = Decimal("0.01")  # affichage : le calcul reste exact, la sortie est arrondie au centime

# Libellé écrit par la conciergerie → catégorie (clé système). Premier mot-clé trouvé ; sinon « Divers ».
CORRESPONDANCES = [
    (("commission",), "commission_conciergerie"),
    (("entretien", "menage"), "menage"),
    (("draps", "serviette", "lavage tapis", "linge", "blanchisserie"), "linge"),
    (("isocel", "internet", "wifi"), "internet"),
    (("soneb", "eau"), "eau"),
    (("sbee", "compteur", "electricite", "courant"), "electricite"),
    (("plombier", "electricien", "reparation", "flexible", "maintenance"), "maintenance"),
    (("achat ventilo", "ventilateur", "poubelle", "meuble", "climatiseur", "television"), "equipements"),
    (("raclette", "acide", "sopalin", "papier", "savon", "gaz", "produit"), "consommables"),
]


def normaliser(texte: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return " ".join(sans_accents.lower().split())


def categorie_pour(db: Session, libelle: str) -> ExpenseCategory:
    texte = normaliser(libelle)
    cle = next((cle for mots, cle in CORRESPONDANCES if any(m in texte for m in mots)), "divers")
    return db.scalar(select(ExpenseCategory).where(ExpenseCategory.system_key == cle))


def _conciergerie(db: Session) -> Supplier:
    fournisseur = db.scalar(select(Supplier).where(Supplier.kind == "conciergerie").order_by(Supplier.id))
    if fournisseur is None:
        raise HTTPException(409, "Aucune conciergerie dans les fournisseurs.")
    return fournisseur


def logement(db: Session) -> Property:
    return db.scalar(select(Property).order_by(Property.id))


def _sejour_importe_seul(db: Session, cr: ConciergeStatement, s: SejourDeclare) -> Reservation | None:
    """Séjour créé par un import Airbnb, pas encore repris dans un compte rendu, chevauchant le séjour déclaré."""
    candidats = list(db.scalars(select(Reservation).where(
        Reservation.property_id == cr.property_id, Reservation.status != "annulee",
        Reservation.check_in < s.check_out, Reservation.check_out > s.check_in)))
    if len(candidats) == 1 and candidats[0].airbnb_import_id is not None and not any(
            m.kind == "montant_declare" for m in candidats[0].movements):
        return candidats[0]
    return None


def _refus_chevauchement(position: int, s: SejourDeclare) -> HTTPException:
    return HTTPException(409, f"Séjour n°{position} ({s.guest_label or 'sans nom'}, du {s.check_in:%d/%m/%Y} au "
                              f"{s.check_out:%d/%m/%Y}) : chevauche une réservation déjà enregistrée.")


def _creer_sejour(db: Session, cr: ConciergeStatement, position: int, s: SejourDeclare) -> Reservation:
    """Rattache le séjour déclaré à un séjour existant (mêmes dates, ou séjour importé d'Airbnb), sinon le crée.

    Le montant déclaré est ajouté s'il manque : un séjour importé d'Airbnb reçoit ainsi son revenu déclaré, et une
    ressaisie du même séjour ne le compte pas deux fois. Les dates Airbnb restent conservées (champs airbnb_*).
    """
    existante = db.scalar(select(Reservation).where(
        Reservation.property_id == cr.property_id, Reservation.check_in == s.check_in,
        Reservation.check_out == s.check_out, Reservation.status != "annulee"))
    if existante is None and (importe := _sejour_importe_seul(db, cr, s)) is not None:
        try:
            with db.begin_nested():
                importe.check_in, importe.check_out = s.check_in, s.check_out  # dates déclarées
                db.flush()
        except IntegrityError:
            raise _refus_chevauchement(position, s) from None
        existante = importe
    if existante is None:
        existante = Reservation(property_id=cr.property_id, source=s.source, check_in=s.check_in,
                                check_out=s.check_out, guest_label=s.guest_label or None, currency=cr.currency,
                                statement_id=cr.id, notes=s.note)
        try:
            with db.begin_nested():
                db.add(existante)
                db.flush()
        except IntegrityError as erreur:
            if "ex_reservation_chevauchement" in str(erreur.orig):
                raise _refus_chevauchement(position, s) from None
            raise
    if existante.statement_id is None:
        existante.statement_id = cr.id
    if not any(m.kind == "montant_declare" for m in existante.movements):
        db.add(MoneyMovement(property_id=cr.property_id, reservation_id=existante.id, kind="montant_declare",
                             amount=s.amount, currency=cr.currency, movement_date=s.check_in, source="compte_rendu",
                             natural_key=f"cr:{cr.property_id}:{cr.number}:sejour:{position}"))
        db.flush()
        db.refresh(existante)
    return existante


def _creer_charge(db: Session, cr: ConciergeStatement, conciergerie: Supplier, c: ChargeDeclaree) -> Expense | None:
    if not c.amount:
        return None  # montant non renseigné : seule la ligne est conservée, signalée à l'écran
    categorie = db.get(ExpenseCategory, c.category_id) if c.category_id else categorie_pour(db, c.label)
    if categorie is None:
        raise HTTPException(422, f"Catégorie inconnue pour « {c.label} ».")
    depense = Expense(
        property_id=cr.property_id, category_id=categorie.id, supplier_id=conciergerie.id, label=c.label,
        expense_date=cr.period_end, payment_date=cr.period_end, service_period_start=cr.period_start,
        service_period_end=_fin_incluse(cr), amount_total=c.amount, currency=cr.currency,
        payment_method="paye_par_conciergerie", status="paye", statement_id=cr.id, origin="compte_rendu",
        comments=c.note or f"Déclarée dans le compte rendu n°{cr.number} ; date précise non indiquée.")
    db.add(depense)
    db.flush()
    return depense


def _fin_incluse(cr: ConciergeStatement) -> date:
    """Les comptes rendus se suivent (06/10 → 05/11, puis 05/11 → 05/12) : le dernier jour appartient au suivant."""
    return cr.period_end - timedelta(days=1)


def _creer_commission(db: Session, cr: ConciergeStatement, conciergerie: Supplier, montant: Decimal) -> None:
    """Commission annoncée (ou, à défaut, recalculée) enregistrée comme dépense du compte rendu (D9)."""
    if montant <= 0:
        return
    categorie = db.scalar(select(ExpenseCategory).where(ExpenseCategory.system_key == "commission_conciergerie"))
    depense = Expense(
        property_id=cr.property_id, category_id=categorie.id, supplier_id=conciergerie.id,
        label=f"Commission conciergerie – compte rendu n°{cr.number}", expense_date=cr.period_end,
        payment_date=cr.period_end, service_period_start=cr.period_start, service_period_end=_fin_incluse(cr),
        amount_total=montant, currency=cr.currency, payment_method="retenu_sur_reversement", status="paye",
        statement_id=cr.id, origin="compte_rendu",
        comments="Commission annoncée dans le compte rendu (article 6 du contrat : 20 % du bénéfice).")
    db.add(depense)
    db.flush()
    cr.commission_expense_id = depense.id


def creer(db: Session, donnees: CompteRenduIn, *, user_id: int | None = None, ip: str | None = None
          ) -> ConciergeStatement:
    bien = logement(db)
    if db.scalar(select(ConciergeStatement.id).where(ConciergeStatement.property_id == bien.id,
                                                     ConciergeStatement.number == donnees.number)):
        raise HTTPException(409, f"Le compte rendu n°{donnees.number} existe déjà.")
    conciergerie = _conciergerie(db)
    d = donnees.declare
    taux = donnees.commission_rate
    if taux is None:
        from app.services.contrat import conditions_applicables  # import local : dépendance circulaire

        conditions = conditions_applicables(db, donnees.period_start)
        if conditions is None:
            raise HTTPException(422, "Aucun contrat enregistré : précisez le taux de commission.")
        taux = conditions.commission_rate
    cr = ConciergeStatement(
        property_id=bien.id, supplier_id=conciergerie.id, number=donnees.number, period_start=donnees.period_start,
        period_end=donnees.period_end, received_on=donnees.received_on, currency=bien.default_currency,
        commission_rate=taux, notes=donnees.notes,
        declared_revenue=d.revenue, declared_expenses=d.expenses, declared_profit=d.profit,
        declared_commission=d.commission, declared_owner_amount=d.owner_amount,
        declared_cumulative_revenue=d.cumulative_revenue, declared_cumulative_profit=d.cumulative_profit,
        declared_remaining=d.remaining)
    db.add(cr)
    db.flush()
    for position, sejour in enumerate(donnees.sejours, start=1):
        reservation = _creer_sejour(db, cr, position, sejour)
        db.add(ConciergeStatementLine(statement_id=cr.id, kind="sejour", position=position,
                                      label_as_written=sejour.guest_label or "(sans nom)",
                                      amount_as_written=sejour.amount, reservation_id=reservation.id,
                                      note=sejour.note))
    for position, charge in enumerate(donnees.charges, start=1):
        depense = _creer_charge(db, cr, conciergerie, charge)
        db.add(ConciergeStatementLine(
            statement_id=cr.id, kind="charge", position=position, label_as_written=charge.label,
            amount_as_written=charge.amount, expense_id=depense.id if depense else None,
            note=None if depense else "Montant non renseigné dans le compte rendu"))
    db.flush()
    if d.commission is not None:
        commission = d.commission
    else:
        controle = controler_compte_rendu([s.amount for s in donnees.sejours],
                                          [c.amount or Decimal(0) for c in donnees.charges], cr.commission_rate)
        commission = tronquer(controle.commission_theorique)
    _creer_commission(db, cr, conciergerie, commission)
    journaliser(db, "compte_rendu_cree", user_id=user_id, ip=ip, entite=cr, apres=instantane(cr))
    return cr


def _ecart(libelle: str, declare: Decimal | None, recalcule: Decimal) -> EcartOut | None:
    if declare is None or abs(declare - recalcule) <= TOLERANCE:
        return None
    return EcartOut(libelle=libelle, declare=declare, recalcule=recalcule, ecart=declare - recalcule)


def detail(db: Session, cr: ConciergeStatement, cumuls: tuple[Decimal, Decimal] | None = None,
           valeur_bien: Decimal | None = None, avec_lignes: bool = True) -> CompteRenduOut:
    """Recalcule un compte rendu. `cumuls` = (CA cumulé, parts déclarées cumulées) jusqu'à ce compte rendu inclus."""
    sejours = [ligne for ligne in cr.lines if ligne.kind == "sejour"]
    charges = [ligne for ligne in cr.lines if ligne.kind == "charge"]
    controle = controler_compte_rendu([ligne.amount_as_written for ligne in sejours],
                                      [ligne.amount_as_written or Decimal(0) for ligne in charges], cr.commission_rate)
    ecarts = [
        _ecart("Total des séjours", cr.declared_revenue, controle.chiffre_affaires),
        _ecart("Total des dépenses", cr.declared_expenses, controle.charges),
        _ecart("Bénéfice (Total 1)", cr.declared_profit, controle.benefice),
        _ecart("Commission", cr.declared_commission, controle.commission_theorique),
        _ecart("Part propriétaire (Total 2)", cr.declared_owner_amount, controle.part_proprietaire_theorique),
    ]
    if cumuls:
        ecarts.append(_ecart("Chiffre d'affaires cumulé", cr.declared_cumulative_revenue, cumuls[0]))
        ecarts.append(_ecart("Bénéfice cumulé", cr.declared_cumulative_profit, cumuls[1]))
        if valeur_bien is not None and cr.declared_cumulative_profit is not None:
            ecarts.append(_ecart("Reste à amortir", cr.declared_remaining,
                                 valeur_bien - cr.declared_cumulative_profit))
    reservations = [db.get(Reservation, ligne.reservation_id) for ligne in sejours if ligne.reservation_id]
    depenses_ids = [ligne.expense_id for ligne in charges if ligne.expense_id]
    avec_piece = set(db.scalars(select(ExpenseDocument.expense_id).where(
        ExpenseDocument.expense_id.in_(depenses_ids)))) if depenses_ids else set()
    return CompteRenduOut(
        id=cr.id, number=cr.number, period_start=cr.period_start, period_end=cr.period_end,
        received_on=cr.received_on, status=cr.status, commission_rate=cr.commission_rate, notes=cr.notes,
        chiffre_affaires=controle.chiffre_affaires, charges=controle.charges, benefice=controle.benefice,
        commission_theorique=controle.commission_theorique.quantize(CENTIME),
        part_proprietaire_theorique=controle.part_proprietaire_theorique.quantize(CENTIME),
        declare=TotauxDeclares(
            revenue=cr.declared_revenue, expenses=cr.declared_expenses, profit=cr.declared_profit,
            commission=cr.declared_commission, owner_amount=cr.declared_owner_amount,
            cumulative_revenue=cr.declared_cumulative_revenue, cumulative_profit=cr.declared_cumulative_profit,
            remaining=cr.declared_remaining),
        ecarts=[e for e in ecarts if e is not None],
        nuits=sum(nuits(r.check_in, r.check_out) for r in reservations if r),
        sejours=len(sejours),
        justificatifs_manquants=len([i for i in depenses_ids if i not in avec_piece]),
        lignes=[LigneCompteRenduOut.model_validate(ligne) for ligne in cr.lines] if avec_lignes else [],
    )


def tous(db: Session, avec_lignes: bool = False) -> list[CompteRenduOut]:
    """Tous les comptes rendus dans l'ordre, avec contrôle des lignes cumulées."""
    from app.services.contrat import conditions_applicables  # import local : dépendance circulaire

    ca = parts = Decimal(0)
    resultat = []
    for cr in db.scalars(select(ConciergeStatement).order_by(ConciergeStatement.number)):
        conditions = conditions_applicables(db, cr.period_start)
        valeur = conditions.investment_value if conditions else None
        d = detail(db, cr, avec_lignes=avec_lignes)
        ca += d.chiffre_affaires
        parts += cr.declared_owner_amount if cr.declared_owner_amount is not None else d.part_proprietaire_theorique
        resultat.append(detail(db, cr, (ca, parts), valeur, avec_lignes=avec_lignes))
    return resultat


def solde(db: Session) -> SoldeOut:
    comptes = tous(db)
    declarees = sum((c.declare.owner_amount if c.declare.owner_amount is not None else c.part_proprietaire_theorique
                     for c in comptes), Decimal(0))
    recalculees = sum((c.part_proprietaire_theorique for c in comptes), Decimal(0))
    recus = db.scalar(select(func.coalesce(func.sum(Payout.amount), 0)).where(Payout.payer == "conciergerie"))
    # Plus ancienne part non couverte : parts imputées dans l'ordre chronologique sur les versements reçus
    reste, plus_ancienne = Decimal(recus), None
    for c in comptes:
        part = c.declare.owner_amount if c.declare.owner_amount is not None else c.part_proprietaire_theorique
        if reste >= part:
            reste -= part
        else:
            plus_ancienne = c.period_end
            break
    return SoldeOut(
        parts_declarees=declarees, parts_recalculees=recalculees, versements_recus=Decimal(recus),
        solde_du_declare=declarees - Decimal(recus), solde_du_recalcule=recalculees - Decimal(recus),
        nombre_comptes_rendus=len(comptes), dernier_compte_rendu_fin=comptes[-1].period_end if comptes else None,
        plus_ancienne_part_non_versee=plus_ancienne)


CHAMPS_VERSION = {"period_start": "debut", "period_end": "fin", "declared_cumulative_revenue": "ca_cumule",
                  "declared_cumulative_profit": "benefice_cumule", "declared_remaining": "reste_a_amortir"}


def appliquer_version(db: Session, cr: ConciergeStatement, c: dict) -> str | None:
    """Nouvelle version d'un compte rendu déjà saisi (la conciergerie renvoie ses comptes rendus corrigés) : période
    et lignes de cumul. Les séjours, charges et totaux de la période ne changent pas par ce chemin : s'ils
    différaient, la mise à jour est refusée. Les dates des dépenses issues du compte rendu suivent la période."""
    d = c["declare"]
    for cle, attendu in (("benefice", cr.declared_profit), ("commission", cr.declared_commission),
                         ("part", cr.declared_owner_amount)):
        if attendu is not None and Decimal(d[cle]) != attendu:
            raise ValueError(f"Compte rendu n°{cr.number} : {cle} différent ({d[cle]} au lieu de {attendu}) ; "
                             "une nouvelle saisie est nécessaire.")
    nouveau = {"debut": date.fromisoformat(c["periode"][0]), "fin": date.fromisoformat(c["periode"][1]),
               "ca_cumule": Decimal(d["ca_cumule"]), "benefice_cumule": Decimal(d["benefice_cumule"]),
               "reste_a_amortir": Decimal(d["reste_a_amortir"])}
    avant = {champ: getattr(cr, champ) for champ in CHAMPS_VERSION}
    changes = {champ: nouveau[cle] for champ, cle in CHAMPS_VERSION.items() if avant[champ] != nouveau[cle]}
    if not changes:
        return None
    for champ, valeur in changes.items():
        setattr(cr, champ, valeur)
    if "period_start" in changes or "period_end" in changes:
        issues = select(Expense).where(Expense.statement_id == cr.id, Expense.origin == "compte_rendu")
        for depense in db.scalars(issues):
            depense.expense_date = depense.payment_date = cr.period_end
            depense.service_period_start, depense.service_period_end = cr.period_start, _fin_incluse(cr)
            depense.version += 1
    journaliser(db, "compte_rendu_nouvelle_version", entite=cr,
                avant={k: str(avant[k]) for k in changes}, apres={k: str(v) for k, v in changes.items()})
    return ", ".join(f"{k} {avant[k]} → {v}" for k, v in changes.items())


def importer_historique(db: Session, contenu_json: str, mettre_a_jour: bool = False) -> list[str]:
    """Reprise des comptes rendus au format de tests/data/comptes_rendus_kevin_group.json. Idempotent.
    `mettre_a_jour` : un compte rendu déjà présent reçoit la période et les cumuls de la nouvelle version."""
    donnees = json.loads(contenu_json)
    messages = []
    for c in donnees["comptes_rendus"]:
        existant = db.scalar(select(ConciergeStatement).where(ConciergeStatement.number == c["numero"]))
        if existant:
            changement = appliquer_version(db, existant, c) if mettre_a_jour else None
            messages.append(f"Compte rendu n°{c['numero']} : "
                            + (f"mis à jour ({changement})" if changement else "déjà présent, inchangé"))
            continue
        sejours = []
        for s in c["sejours"]:
            note = None
            if len(s) > 5 and s[5].get("depart_ecrit"):
                note = f"Date de départ écrite « {s[5]['depart_ecrit']} » dans le compte rendu, corrigée."
            sejours.append(SejourDeclare(guest_label=s[0], source=s[1], check_in=date.fromisoformat(s[2]),
                                         check_out=date.fromisoformat(s[3]), amount=Decimal(s[4]), note=note))
        d = c["declare"]
        cr = creer(db, CompteRenduIn(
            number=c["numero"], period_start=date.fromisoformat(c["periode"][0]),
            period_end=date.fromisoformat(c["periode"][1]), commission_rate=Decimal(donnees["taux_commission"]),
            sejours=sejours, charges=[ChargeDeclaree(label=libelle, amount=Decimal(m)) for libelle, m in c["charges"]],
            declare=TotauxDeclares(profit=Decimal(d["benefice"]), commission=Decimal(d["commission"]),
                                   owner_amount=Decimal(d["part"]), cumulative_revenue=Decimal(d["ca_cumule"]),
                                   cumulative_profit=Decimal(d["benefice_cumule"]),
                                   remaining=Decimal(d["reste_a_amortir"])),
            notes="; ".join(c.get("anomalies_attendues", [])) or None))
        messages.append(f"Compte rendu n°{cr.number} : repris ({len(sejours)} séjours, {len(c['charges'])} charges)")
    return messages
