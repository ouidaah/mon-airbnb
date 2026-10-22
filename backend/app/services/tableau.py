"""Tableau de bord : lecture des données, moteur mensuel (app.domain.tableau), indicateurs d'une période.

Chaque indicateur porte sa définition et sa fiabilité :
- « verifie »  : saisi par le propriétaire à partir de ses propres relevés (versements reçus) ;
- « declare »  : issu des comptes rendus de la conciergerie, non recoupé ;
- « estime »   : calcul (répartitions, résultat) à partir de données déclarées ;
- « indisponible » : la donnée n'existe pas (ex. revenu brut Airbnb sans export Airbnb).
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.domain.tableau import DepenseT, MoisCalcule, SejourT, VersementT, calculer, mois_entre
from app.models import (
    CalendarBlock,
    ConciergeStatement,
    Expense,
    ExpenseCategory,
    ExpenseDocument,
    Payout,
    Reservation,
)
from app.services.comptes_rendus import logement

DEFINITIONS = {
    "revenu_net": ("Revenu net", "Montants revenant à l'appartement pour les nuits de la période : versements Airbnb "
                   "nets de frais et sommes encaissées en direct. Un séjour à cheval sur deux mois est réparti selon "
                   "ses nuits. Les montants issus des comptes rendus sont ceux déclarés par la conciergerie."),
    "revenu_brut": ("Revenu brut Airbnb", "Nuitées + ménage payés par les voyageurs, avant frais Airbnb. "
                    "Disponible seulement avec un export Airbnb ; ne s'additionne jamais au revenu net."),
    "versements_recus": ("Versements reçus", "Sommes effectivement reçues par vous pendant la période, d'après vos "
                         "relevés. C'est de la trésorerie, pas un revenu supplémentaire."),
    "depenses": ("Dépenses d'exploitation", "Charges courantes rattachées à la période (ménage, linge, eau, internet, "
                 "réparations…), commission et loyer exclus. Une facture couvrant plusieurs mois est répartie au "
                 "prorata des jours."),
    "commission": ("Commission de la conciergerie", "Commission annoncée dans chaque compte rendu (20 % du bénéfice, "
                   "article 6 du contrat), répartie sur la période du compte rendu."),
    "investissements": ("Investissements", "Achats d'équipement et travaux. Ils n'entrent pas dans le résultat "
                        "d'exploitation, mais sortent bien de la trésorerie."),
    "resultat": ("Résultat d'exploitation estimé", "Revenu net − dépenses d'exploitation (loyer compris) − commission. "
                 "Estimation de gestion : ce n'est pas un résultat fiscal."),
    "loyer": ("Loyer et charges locatives", "Loyer payé au bailleur et charges (gardiennage, vidange), rattachés "
              "aux mois couverts par chaque quittance. Payés par vous, ils ne figurent pas dans les comptes rendus."),
    "resultat_avant_loyer": ("Résultat avant loyer", "Résultat d'exploitation hors loyer et charges locatives : c'est "
                             "l'équivalent du « bénéfice » des comptes rendus, après commission."),
    "tresorerie": ("Trésorerie de l'activité", "Versements reçus − dépenses payées par vous pendant la période. Les "
                   "dépenses réglées par la conciergerie sont déjà déduites de ce qu'elle doit vous reverser."),
    "taux_occupation": ("Taux d'occupation", "Nuits occupées ÷ nuits réservables × 100. Les nuits avant la mise en "
                        "location (06/10/2025) et celles que vous avez bloquées ne sont pas réservables. Les mois "
                        "sans compte rendu sont exclus (données insuffisantes)."),
    "nuits_occupees": ("Nuits occupées", "Nuits des séjours non annulés tombant dans les mois couverts par un "
                       "compte rendu."),
    "revenu_par_nuit": ("Revenu net par nuit occupée", "Revenu net ÷ nuits occupées. Pour les séjours issus des "
                        "comptes rendus, le ménage éventuellement facturé au voyageur est inclus."),
    "duree_moyenne_sejour": ("Durée moyenne des séjours", "Nuits des séjours arrivés pendant la période ÷ "
                             "nombre de ces séjours."),
    "nuits_bloquees": ("Nuits bloquées par vous", "Nuits que vous avez bloquées (usage personnel, travaux, "
                       "non commercialisé) : elles sont retirées des nuits réservables. Les dates bloquées sur "
                       "Airbnb sans explication ne le sont pas."),
    "cout_menage_par_sejour": ("Coût du ménage par séjour", "Dépenses de ménage de la période ÷ nombre de séjours "
                               "arrivés dans la période."),
    "couts_gestion": ("Coûts de gestion", "(Commission + ménage) ÷ revenu net × 100."),
    "sans_justificatif": ("Dépenses sans justificatif", "Dépenses non annulées de la période sans facture ni reçu "
                          "attaché (hors commission, justifiée par le compte rendu)."),
    "a_verifier": ("Dépenses à vérifier", "Dépenses de la période au statut « à vérifier »."),
}


def _mois(texte: str | None, defaut: tuple[int, int]) -> tuple[int, int]:
    if not texte:
        return defaut
    annee, mois = texte.split("-")
    return int(annee), int(mois)


def _pct(numerateur: Decimal | int, denominateur: Decimal | int) -> Decimal | None:
    if not denominateur:
        return None
    return (Decimal(numerateur) * 100 / Decimal(denominateur)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _div1(numerateur: int, denominateur: int) -> Decimal | None:
    return None if not denominateur else (Decimal(numerateur) / denominateur).quantize(Decimal("0.1"), ROUND_HALF_UP)


def _div(numerateur: Decimal, denominateur: int | Decimal) -> Decimal | None:
    return None if not denominateur else (numerateur / Decimal(denominateur)).quantize(Decimal(1), ROUND_HALF_UP)


def charger(db: Session):
    """Données du logement converties pour le moteur. Seul le XOF est agrégé ; le reste est signalé."""
    bien = logement(db)
    avertissements, hors_devise = [], 0
    sejours = []
    for r in db.scalars(select(Reservation).where(Reservation.property_id == bien.id)):
        if r.currency != "XOF":
            hors_devise += 1
            continue
        sejours.append(SejourT(r.check_in, r.check_out, r.status == "annulee",
                               tuple((m.kind, m.amount) for m in r.movements)))
    categories = {c.id: c for c in db.scalars(select(ExpenseCategory))}
    dates_sejours = {r.id: (r.check_in, r.check_out) for r in db.scalars(select(Reservation))}
    depenses = []
    for e in db.scalars(select(Expense).where(Expense.property_id == bien.id, Expense.status != "annule")):
        if e.currency != "XOF":
            hors_devise += 1
            continue
        c = categories[e.category_id]
        depenses.append(DepenseT(
            montant=-e.amount_total if e.is_credit_note else e.amount_total, nature=c.nature,
            cle_categorie=c.system_key or f"cat:{c.id}", nom_categorie=c.name, date_depense=e.expense_date,
            date_paiement=e.payment_date if e.status == "paye" else None, debut_periode=e.service_period_start,
            fin_periode=e.service_period_end, sejour=dates_sejours.get(e.reservation_id),
            payee_par_proprietaire=e.payment_method not in {"paye_par_conciergerie", "retenu_sur_reversement"}))
    versements = [VersementT(p.bank_received_on or p.payout_date, p.amount)
                  for p in db.scalars(select(Payout).where(Payout.property_id == bien.id)) if p.currency == "XOF"]
    periodes = [(s.period_start, s.period_end) for s in db.scalars(select(ConciergeStatement))]
    blocages = [(b.start_date, b.end_date) for b in db.scalars(select(CalendarBlock).where(
        CalendarBlock.property_id == bien.id))]
    if hors_devise:
        avertissements.append(f"{hors_devise} élément(s) dans une autre devise que le FCFA ne sont pas inclus.")
    noms = {c.system_key or f"cat:{c.id}": (c.name, c.nature) for c in categories.values()}
    return bien, sejours, depenses, versements, periodes, noms, avertissements, blocages


def tableau_de_bord(db: Session, debut: str | None, fin: str | None, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    bien, sejours, depenses, versements, periodes, noms, avertissements, blocages = charger(db)
    origine = bien.commercial_start or aujourd_hui
    m_debut = _mois(debut, (origine.year, origine.month))
    m_fin = _mois(fin, (aujourd_hui.year, aujourd_hui.month))
    if m_fin < m_debut:
        m_debut, m_fin = m_fin, m_debut
    liste = mois_entre(m_debut, m_fin)
    calc = calculer(liste, sejours, depenses, versements, periodes, bien.commercial_start, blocages)
    mois = [calc[m] for m in liste]

    total = MoisCalcule(m_debut)
    # Taux et moyennes par nuit : uniquement sur les mois couverts par un compte rendu (un mois sans données
    # n'est pas un mois sans voyageurs). Les montants, eux, sont tous comptés.
    revenu_mois_couverts = Decimal(0)
    for c in mois:
        for champ in ("revenu_net", "revenu_brut", "revenu_hebergement", "revenu_declare", "charges_exploitation",
                      "investissements", "encaissements", "decaissements", "sejours_arrives",
                      "nuits_sejours_arrives"):
            setattr(total, champ, getattr(total, champ) + getattr(c, champ))
        if c.couverture != "non_couvert":
            total.nuits_bloquees += c.nuits_bloquees
            total.nuits_reservables += c.nuits_reservables
            total.nuits_occupees += c.nuits_occupees
            revenu_mois_couverts += c.revenu_net
        total.a_du_brut |= c.a_du_brut
        for cle, montant in c.par_categorie.items():
            total.par_categorie[cle] += montant
    commission = total.par_categorie.get("commission_conciergerie", Decimal(0))
    loyer = total.par_categorie.get("loyer", Decimal(0)) + total.par_categorie.get("charges_locatives", Decimal(0))
    menage = total.par_categorie.get("menage", Decimal(0))
    declare = total.revenu_declare != 0
    fiab_revenu = "declare" if declare else "verifie"

    premier = date(*m_debut, 1)
    borne_fin = date(m_fin[0] + (m_fin[1] == 12), m_fin[1] % 12 + 1, 1)
    dans_periode = (Expense.status != "annule", Expense.expense_date >= premier, Expense.expense_date < borne_fin)
    sans_piece = len(db.scalars(select(Expense.id).where(
        *dans_periode, ~exists().where(ExpenseDocument.expense_id == Expense.id),
        ~exists().where(ConciergeStatement.commission_expense_id == Expense.id))).all())
    a_verifier = len(db.scalars(select(Expense.id).where(*dans_periode, Expense.status == "a_verifier")).all())

    def indicateur(cle, valeur, unite="XOF", fiabilite="estime"):
        libelle, definition = DEFINITIONS[cle]
        return {"cle": cle, "libelle": libelle, "valeur": None if valeur is None else str(valeur), "unite": unite,
                "fiabilite": "indisponible" if valeur is None else fiabilite, "definition": definition}

    indicateurs = [
        indicateur("revenu_net", total.revenu_net, fiabilite=fiab_revenu),
        indicateur("revenu_brut", total.revenu_brut if total.a_du_brut else None, fiabilite="verifie"),
        indicateur("versements_recus", total.encaissements, fiabilite="verifie"),
        indicateur("depenses", total.charges_exploitation - commission - loyer,
                   fiabilite="declare" if declare else "verifie"),
        indicateur("loyer", loyer, fiabilite="verifie"),
        indicateur("commission", commission, fiabilite="declare"),
        indicateur("resultat", total.resultat),
        indicateur("resultat_avant_loyer", total.resultat + loyer),
        indicateur("investissements", total.investissements, fiabilite="declare" if declare else "verifie"),
        indicateur("tresorerie", total.tresorerie, fiabilite="verifie"),
        indicateur("taux_occupation", _pct(total.nuits_occupees, total.nuits_reservables), "%", fiab_revenu),
        indicateur("nuits_occupees", total.nuits_occupees, "nuits", fiab_revenu),
        indicateur("revenu_par_nuit", _div(revenu_mois_couverts, total.nuits_occupees), fiabilite=fiab_revenu),
        indicateur("cout_menage_par_sejour", _div(menage, total.sejours_arrives)),
        indicateur("duree_moyenne_sejour", _div1(total.nuits_sejours_arrives, total.sejours_arrives), "nuits",
                   fiab_revenu),
        indicateur("nuits_bloquees", total.nuits_bloquees, "nuits", "verifie"),
        indicateur("couts_gestion", _pct(commission + menage, total.revenu_net), "%"),
        indicateur("sans_justificatif", sans_piece, "nombre", "verifie"),
        indicateur("a_verifier", a_verifier, "nombre", "verifie"),
    ]

    en_attente = [r for r in db.scalars(select(Reservation).where(
        Reservation.property_id == bien.id, Reservation.status != "annulee", Reservation.airbnb_revenu.is_not(None),
        Reservation.check_in < borne_fin, Reservation.check_out > premier)) if not r.movements]
    if en_attente:
        from app.services.rapprochement import PARITE
        estime = sum((r.airbnb_revenu * PARITE.get(r.airbnb_devise, Decimal(0)) for r in en_attente), Decimal(0))
        montant = f"{estime.quantize(Decimal(1), ROUND_HALF_UP):,}".replace(",", " ")
        avertissements.append(
            f"{len(en_attente)} séjour(s) réservé(s) sur Airbnb sans compte rendu : nuits comptées, revenu non compté "
            f"(environ {montant} FCFA d'après Airbnb, en attente de déclaration).")

    incomplets = [f"{a}-{m:02d}" for (a, m), c in zip(liste, mois, strict=True) if c.couverture != "complet"]
    if incomplets:
        avertissements.append("Mois sans compte rendu complet (données insuffisantes ou partielles) : "
                              + ", ".join(incomplets) + ".")
    return {
        "debut": f"{m_debut[0]}-{m_debut[1]:02d}",
        "fin": f"{m_fin[0]}-{m_fin[1]:02d}",
        "indicateurs": indicateurs,
        "mois": [{
            "mois": f"{a}-{m:02d}", "couverture": c.couverture, "revenu_net": str(c.revenu_net),
            "depenses": str(c.charges_exploitation - c.par_categorie.get("commission_conciergerie", Decimal(0))
                            - _loyer(c)),
            "loyer": str(_loyer(c)),
            "commission": str(c.par_categorie.get("commission_conciergerie", Decimal(0))),
            "charges_totales": str(c.charges_exploitation),  # dépenses d'exploitation + commission
            "investissements": str(c.investissements), "resultat": str(c.resultat),
            "encaissements": str(c.encaissements), "decaissements": str(c.decaissements),
            "tresorerie": str(c.tresorerie), "nuits_occupees": c.nuits_occupees,
            "nuits_reservables": c.nuits_reservables,
            "taux_occupation": None if c.couverture == "non_couvert"
            else _str(_pct(c.nuits_occupees, c.nuits_reservables)),
            "sejours": c.sejours_arrives,
        } for (a, m), c in zip(liste, mois, strict=True)],
        "categories": sorted(({"cle": cle, "nom": noms.get(cle, (cle, ""))[0], "nature": noms.get(cle, ("", ""))[1],
                               "montant": str(montant)} for cle, montant in total.par_categorie.items() if montant),
                             key=lambda c: -Decimal(c["montant"])),
        "avertissements": avertissements,
        "investissement": investissement_initial(db, bien.commercial_start),
    }


def investissement_initial(db: Session, mise_en_location: date | None) -> dict | None:
    """Mise de départ (dépenses antérieures à la mise en location) et part récupérée, sur toute la durée."""
    if mise_en_location is None:
        return None
    from app.services.comptes_rendus import solde  # import local : évite une dépendance circulaire

    # Investissements et caution seulement : un loyer payé d'avance la veille de l'ouverture reste une charge
    lignes = db.execute(select(Expense.amount_total, ExpenseCategory.system_key)
                        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
                        .where(Expense.status != "annule", Expense.currency == "XOF",
                               Expense.expense_date < mise_en_location,
                               ExpenseCategory.nature.in_(("investissement", "hors_resultat")))).all()
    total = sum((m for m, _ in lignes), Decimal(0))
    if not total:
        return None
    caution = sum((m for m, cle in lignes if cle == "caution"), Decimal(0))
    s = solde(db)
    return {
        "mise_de_depart": str(total), "dont_caution": str(caution), "avant_le": mise_en_location.isoformat(),
        "parts_annoncees": str(s.parts_declarees), "versements_recus": str(s.versements_recus),
        "pct_annonce": _str(_pct(s.parts_declarees, total)), "pct_recu": _str(_pct(s.versements_recus, total)),
        "definition": "Investissements payés avant la mise en location (équipement, décoration, frais d'agence, "
                      "loyers et électricité d'avant l'ouverture) et caution. « Récupéré » compare les parts "
                      "annoncées par la conciergerie, puis les versements réellement reçus, à cette mise de départ.",
    }


def _loyer(c: MoisCalcule) -> Decimal:
    return c.par_categorie.get("loyer", Decimal(0)) + c.par_categorie.get("charges_locatives", Decimal(0))


def _str(valeur):
    return None if valeur is None else str(valeur)
