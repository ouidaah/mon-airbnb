"""Registre des anomalies (Sprint 5) : détection centralisée, rejouable sans doublon, avec cycle de traitement.

Chaque anomalie a une empreinte stable (même anomalie = même empreinte) et une empreinte de données : si vous l'avez
justifiée ou close et que ses données changent, elle est rouverte ; si elle n'est plus détectée, elle est close
automatiquement avec une note. Aucune anomalie n'est qualifiée de fraude : on décrit un écart et son calcul.
"""

import hashlib
import json
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Anomaly, ConciergeStatement, Expense, ExpenseCategory, ExpenseDocument
from app.services import calendrier, comptes_rendus
from app.services.comptes_rendus import logement, normaliser
from app.services.contrat import conditions_applicables
from app.services.rapprochement import rapprochement

LIGNES_RECAPITULATIVES = {"Chiffre d'affaires cumulé", "Bénéfice cumulé", "Reste à amortir"}
DELAI_JUSTIFICATIF_JOURS = 30
STATUTS_ACTIFS = ("ouverte", "en_discussion")
ORDRE_GRAVITE = {"important": 0, "a_verifier": 1, "info": 2}
REGLES = {
    "cr_ecart": "Écart dans un compte rendu",
    "airbnb": "Contrôle Airbnb",
    "calendrier": "Calendrier Airbnb",
    "justificatifs": "Justificatifs manquants",
    "doublon": "Doublon probable",
    "inhabituelle": "Dépense inhabituelle",
    "retard": "Compte rendu en retard",
    "solde": "Sommes non versées",
    "seuil": "Dépense au-delà du seuil d'accord",
    "commission_loyer": "Commission (loyer non déduit)",
    "internet": "Internet (rechargements Isocel)",
    "presence": "Présence (caméra)",
}


@dataclass
class Candidat:
    rule_key: str
    fingerprint: str
    severity: str
    title: str
    message: str
    details: dict = field(default_factory=dict)
    amount: Decimal | None = None
    period_month: date | None = None
    reservation_id: int | None = None
    expense_id: int | None = None
    statement_id: int | None = None

    def empreinte_donnees(self) -> str:
        brut = json.dumps({"m": self.message, "d": self.details, "a": str(self.amount)}, sort_keys=True, default=str)
        return hashlib.sha256(brut.encode()).hexdigest()


def _mois(jour: date) -> date:
    return jour.replace(day=1)


def _fcfa(valeur) -> str:
    return f"{Decimal(valeur):,.0f}".replace(",", " ") + " FCFA"


def _ecarts_comptes_rendus(db: Session) -> list[Candidat]:
    resultat = []
    for c in comptes_rendus.tous(db):
        for e in c.ecarts:
            presentation = e.libelle in LIGNES_RECAPITULATIVES
            resultat.append(Candidat(
                "cr_ecart", f"cr:{c.number}:{e.libelle}", "info" if presentation else "important",
                f"Compte rendu n°{c.number} : {e.libelle}",
                f"Écrit : {_fcfa(e.declare)} ; recalculé : {_fcfa(e.recalcule)} ; écart : {_fcfa(e.ecart)}."
                + (" Ligne récapitulative : sans effet sur les sommes dues, mais à faire corriger." if presentation
                   else " Cet écart modifie le calcul de ce qui vous revient."),
                {"declare": str(e.declare), "recalcule": str(e.recalcule), "ecart": str(e.ecart)},
                e.ecart, _mois(c.period_start), statement_id=c.id))
    return resultat


def _controle_airbnb(db: Session) -> list[Candidat]:
    resultat = []
    for ligne in rapprochement(db)["lignes"]:
        statut = ligne["statut"]
        if statut in ("concordant", "ecart_change"):
            continue
        montant = ligne["ecart_xof"] or ligne["airbnb_equivalent_xof"]
        dates_airbnb = (f"Airbnb : du {date.fromisoformat(ligne['airbnb_du']):%d/%m/%Y} au "
                        f"{date.fromisoformat(ligne['airbnb_au']):%d/%m/%Y}" if ligne["airbnb_du"] else "")
        dates_declarees = (f"déclaré : du {date.fromisoformat(ligne['declare_du']):%d/%m/%Y} au "
                           f"{date.fromisoformat(ligne['declare_au']):%d/%m/%Y}")
        resultat.append(Candidat(
            "airbnb", f"airbnb:{statut}:{ligne['reservation_id']}",
            "a_verifier" if statut == "non_declare" else "important",
            f"{ligne['libelle']} — {ligne['voyageur'] or 'séjour'} ({ligne['code'] or 'sans code'})",
            "; ".join(x for x in (dates_airbnb, dates_declarees if ligne["declare_xof"] else "pas encore déclaré",
                                  f"écart {_fcfa(ligne['ecart_xof'])}" if ligne["ecart_xof"] else
                                  f"≈ {_fcfa(ligne['airbnb_equivalent_xof'])} selon Airbnb"
                                  if ligne["airbnb_equivalent_xof"] else "") if x) + ".",
            {k: ligne[k] for k in ("airbnb_du", "airbnb_au", "declare_du", "declare_au", "airbnb_revenu",
                                   "airbnb_devise", "declare_xof", "ecart_xof", "taux_implicite")},
            Decimal(montant) if montant else None, _mois(date.fromisoformat(ligne["declare_du"])),
            reservation_id=ligne["reservation_id"]))
    return resultat


def _calendrier(db: Session) -> list[Candidat]:
    return [Candidat(
        "calendrier", f"calendrier:{e['type']}:{e['debut']}:{e['fin']}", "a_verifier", e["message"],
        f"Du {date.fromisoformat(e['debut']):%d/%m/%Y} au {date.fromisoformat(e['fin']):%d/%m/%Y} "
        f"({e['nuits']} nuit(s)).", {"type": e["type"], "debut": e["debut"], "fin": e["fin"], "nuits": e["nuits"]},
        None, _mois(date.fromisoformat(e["debut"])), reservation_id=e["reservation_id"])
        for e in calendrier.ecarts(db)["ecarts"]]


def _depenses(db: Session) -> list[Expense]:
    return list(db.scalars(select(Expense).where(Expense.status != "annule", Expense.currency == "XOF")
                           .order_by(Expense.expense_date, Expense.id)))


def _justificatifs(db: Session, aujourd_hui: date, depenses: list[Expense]) -> list[Candidat]:
    commissions = set(db.scalars(select(ConciergeStatement.commission_expense_id)))
    avec_piece = set(db.scalars(select(ExpenseDocument.expense_id)))
    comptes = {s.id: s for s in db.scalars(select(ConciergeStatement))}
    debut_location = logement(db).commercial_start
    groupes: dict[tuple, list[Expense]] = defaultdict(list)
    for d in depenses:
        recente = d.expense_date > aujourd_hui - timedelta(DELAI_JUSTIFICATIF_JOURS)
        if d.id in commissions or d.id in avec_piece or recente:
            continue
        if d.statement_id:
            groupes[("cr", comptes[d.statement_id].number)].append(d)
        elif debut_location and d.expense_date < debut_location:
            groupes[("demarrage", 0)].append(d)
        else:
            groupes[("depense", d.id)].append(d)
    resultat = []
    for (genre, cle), liste in sorted(groupes.items()):
        total = sum((d.amount_total for d in liste), Decimal(0))
        titre = {"cr": f"Compte rendu n°{cle} : {len(liste)} dépense(s) sans facture",
                 "demarrage": f"Dépenses de mise en location : {len(liste)} sans facture",
                 "depense": f"Dépense sans justificatif : {liste[0].label}"}[genre]
        message = (f"{len(liste)} dépense(s) pour {_fcfa(total)}. " + (
            "L'article 3 du contrat prévoit que les factures soient annexées au compte rendu." if genre == "cr"
            else "Joignez la facture ou le reçu si vous le retrouvez."))
        resultat.append(Candidat(
            "justificatifs", f"justificatifs:{genre}:{cle}", "a_verifier" if genre == "cr" else "info", titre, message,
            {"depenses": [{"id": d.id, "libelle": d.label, "montant": str(d.amount_total),
                           "date": d.expense_date.isoformat()} for d in liste]},
            total, _mois(comptes[liste[0].statement_id].period_start if genre == "cr" else liste[0].expense_date),
            expense_id=liste[0].id if genre == "depense" else None,
            statement_id=liste[0].statement_id if genre == "cr" else None))
    return resultat


def _doublons(depenses: list[Expense]) -> list[Candidat]:
    """Même fournisseur, même montant, même libellé (ou même n° de facture), à 7 jours d'écart au plus."""
    resultat = []
    for i, a in enumerate(depenses):
        for b in depenses[i + 1:]:
            if (b.expense_date - a.expense_date).days > 7:
                break
            if a.supplier_id != b.supplier_id or a.amount_total != b.amount_total:
                continue
            meme_facture = a.invoice_number and a.invoice_number == b.invoice_number
            if not (meme_facture or normaliser(a.label) == normaliser(b.label)):
                continue
            resultat.append(Candidat(
                "doublon", f"doublon:{a.id}:{b.id}", "important", f"Doublon probable : {a.label}",
                f"Deux dépenses de {_fcfa(a.amount_total)} chez le même fournisseur, le {a.expense_date:%d/%m/%Y} et "
                f"le {b.expense_date:%d/%m/%Y}"
                + (f", même facture n°{a.invoice_number}" if meme_facture else "") + ".",
                {"depenses": [a.id, b.id]}, a.amount_total, _mois(a.expense_date), expense_id=b.id))
    return resultat


def _inhabituelles(db: Session, depenses: list[Expense]) -> list[Candidat]:
    """Montant > médiane + 3 écarts absolus médians des 12 mois précédents (même catégorie, au moins 6 points)."""
    categories = {c.id: c for c in db.scalars(select(ExpenseCategory))}
    commissions = set(db.scalars(select(ConciergeStatement.commission_expense_id)))
    par_categorie: dict[int, list[Expense]] = defaultdict(list)
    for d in depenses:
        if d.id not in commissions and not d.is_credit_note:
            par_categorie[d.category_id].append(d)
    resultat = []
    for categorie_id, liste in par_categorie.items():
        for d in liste:
            historique = [float(x.amount_total) for x in liste
                          if d.expense_date - timedelta(days=365) <= x.expense_date < d.expense_date]
            if len(historique) < 6:
                continue
            mediane = statistics.median(historique)
            ecart = max(statistics.median(abs(x - mediane) for x in historique), 0.1 * mediane)
            seuil = mediane + 3 * ecart
            if float(d.amount_total) <= seuil:
                continue
            nom = categories[categorie_id].name
            resultat.append(Candidat(
                "inhabituelle", f"inhabituelle:{d.id}", "a_verifier", f"Dépense inhabituelle : {d.label} ({nom})",
                f"{_fcfa(d.amount_total)} le {d.expense_date:%d/%m/%Y}, pour une médiane de {_fcfa(round(mediane))} "
                f"sur les 12 mois précédents ({len(historique)} dépenses de la catégorie « {nom} »).",
                {"mediane": round(mediane), "seuil": round(seuil), "points": len(historique)},
                d.amount_total, _mois(d.expense_date), expense_id=d.id, statement_id=d.statement_id))
    return resultat


def _retard_et_solde(db: Session, aujourd_hui: date) -> list[Candidat]:
    resultat = []
    dernier = db.scalar(select(ConciergeStatement).order_by(ConciergeStatement.period_end.desc()))
    if dernier is None:
        return resultat
    conditions = conditions_applicables(db, dernier.period_end)
    delai = conditions.report_delay_days if conditions else 45
    echeance = dernier.period_end + timedelta(days=delai)
    if aujourd_hui > echeance:
        resultat.append(Candidat(
            "retard", f"retard:{dernier.period_end.isoformat()}", "important",
            f"Compte rendu en retard (période débutant le {dernier.period_end:%d/%m/%Y})",
            f"Le compte rendu suivant le n°{dernier.number} était attendu au plus tard le {echeance:%d/%m/%Y} "
            f"(délai contractuel de {delai} jours) : {(aujourd_hui - echeance).days} jour(s) de retard.",
            {"echeance": echeance.isoformat(), "delai": delai}, None, _mois(dernier.period_end)))
    solde = comptes_rendus.solde(db)
    if solde.solde_du_declare > 0 and solde.plus_ancienne_part_non_versee \
            and aujourd_hui > solde.plus_ancienne_part_non_versee + timedelta(days=delai):
        resultat.append(Candidat(
            "solde", "solde:conciergerie", "important", "Sommes annoncées et non versées",
            f"{_fcfa(solde.solde_du_declare)} annoncés dans les comptes rendus et non reçus ; part non versée la plus "
            f"ancienne : période close le {solde.plus_ancienne_part_non_versee:%d/%m/%Y}.",
            {"parts": str(solde.parts_declarees), "recus": str(solde.versements_recus)}, solde.solde_du_declare))
    return resultat


def _seuil(db: Session, depenses: list[Expense]) -> list[Candidat]:
    resultat = []
    for d in depenses:
        conditions = conditions_applicables(db, d.expense_date)
        if not conditions or conditions.approval_threshold is None or d.owner_approved:
            continue
        if d.payment_method in ("paye_par_conciergerie", "retenu_sur_reversement") \
                and d.amount_total > conditions.approval_threshold:
            resultat.append(Candidat(
                "seuil", f"seuil:{d.id}", "important", f"Dépense au-delà du seuil d'accord : {d.label}",
                f"{_fcfa(d.amount_total)} engagés par la conciergerie, au-delà du seuil d'accord préalable de "
                f"{_fcfa(conditions.approval_threshold)} prévu au contrat, sans accord enregistré.",
                {"seuil": str(conditions.approval_threshold)}, d.amount_total, _mois(d.expense_date), expense_id=d.id))
    return resultat


def _commission_loyer(db: Session) -> list[Candidat]:
    from app.services.regularisation import regularisation

    r = regularisation(db)
    ecart = Decimal(r["totaux"]["ecart"]) if r["applicable"] else Decimal(0)
    if ecart <= 1:
        return []
    detail = "; ".join(f"n°{ligne['numero']} : {_fcfa(ligne['commission_prise'])} pris, "
                       f"{_fcfa(ligne['commission_recalculee'])} après loyer" for ligne in r["lignes"]
                       if Decimal(ligne["ecart"]) > 0)
    return [Candidat(
        "commission_loyer", "commission_loyer", "important", "Commission calculée sans déduire le loyer",
        f"Le loyer et les charges locatives ({_fcfa(r['totaux']['loyer'])} sur les périodes des comptes rendus) sont "
        f"des charges de l'appartement (article 5 du contrat) ; déduits du bénéfice, la commission passe de "
        f"{_fcfa(r['totaux']['commission_prise'])} à {_fcfa(r['totaux']['commission_recalculee'])}, soit "
        f"{_fcfa(ecart)} à régulariser. Détail : {detail}.",
        {"totaux": r["totaux"], "methode": r["methode"]}, ecart)]


def _internet(db: Session, aujourd_hui: date) -> list[Candidat]:
    from app.services.internet import TOLERANCE_JOURS, rapprochement

    d = rapprochement(db, aujourd_hui)["depassement"]
    if d is None:
        return []
    return [Candidat(
        "internet", "internet:cumul", "a_verifier", "Internet : montant déclaré supérieur aux rechargements constatés",
        f"Jusqu'au compte rendu n°{d['numero']}, {_fcfa(d['cumul_declare'])} déclarés en internet pour "
        f"{_fcfa(d['cumul_recharge'])} de rechargements Isocel confirmés par e-mail (tolérance de {TOLERANCE_JOURS} "
        f"jours après la période), soit {_fcfa(d['ecart_cumule'])} sans rechargement correspondant.",
        {k: d[k] for k in ("numero", "cumul_declare", "cumul_recharge", "ecart_cumule")},
        Decimal(d["ecart_cumule"]), _mois(date.fromisoformat(d["debut"])), statement_id=d["statement_id"])]


def _presence(db: Session) -> list[Candidat]:
    from app.services.presence import synthese

    s = synthese(db)
    resultat = []
    for p in s["presences_sans_sejour"]:
        debut, fin = date.fromisoformat(p["debut"]), date.fromisoformat(p["fin"])
        resultat.append(Candidat(
            "presence", f"presence:sans_sejour:{p['debut']}",
            "important" if p["nature"] == "probable" else "a_verifier",
            f"Présence constatée sans séjour déclaré : du {debut:%d/%m/%Y} au {fin:%d/%m/%Y}",
            f"La caméra du palier a enregistré des passages sur {p['duree']} jour(s) consécutifs, du {debut:%d/%m/%Y} "
            f"au {fin:%d/%m/%Y}, sans séjour déclaré ni blocage qualifié sur ces dates. Ce n'est qu'un indice "
            "(ménage, travaux, visite possibles) : à rapprocher du compte rendu de la période.",
            {"debut": p["debut"], "fin": p["fin"], "duree": p["duree"], "nature": p["nature"]}, None, _mois(debut)))
    for x in s["sejours_sans_detection"]:
        arrivee, depart = date.fromisoformat(x["arrivee"]), date.fromisoformat(x["depart"])
        resultat.append(Candidat(
            "presence", f"presence:sans_detection:{x['reservation_id']}", "a_verifier",
            f"Séjour déclaré sans détection de la caméra : {x['libelle']}",
            f"Séjour du {arrivee:%d/%m/%Y} au {depart:%d/%m/%Y} : aucun passage enregistré par la caméra sur ces "
            "dates, alors qu'elles sont toutes couvertes par une capture. Caméra éteinte ou carte pleine possibles.",
            {"arrivee": x["arrivee"], "depart": x["depart"]}, None, _mois(arrivee), reservation_id=x["reservation_id"]))
    return resultat


def candidats(db: Session, aujourd_hui: date) -> list[Candidat]:
    depenses = _depenses(db)
    return (_ecarts_comptes_rendus(db) + _controle_airbnb(db) + _calendrier(db)
            + _justificatifs(db, aujourd_hui, depenses) + _doublons(depenses) + _inhabituelles(db, depenses)
            + _retard_et_solde(db, aujourd_hui) + _seuil(db, depenses) + _commission_loyer(db)
            + _internet(db, aujourd_hui) + _presence(db))


def detecter(db: Session, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    maintenant = datetime.now(UTC)
    bien = logement(db)
    existantes = {a.fingerprint: a for a in db.scalars(select(Anomaly))}
    vues, bilan = set(), {"nouvelles": 0, "rouvertes": 0, "resolues": 0, "detectees": 0}
    importantes = []  # nouvelles ou rouvertes, pour la notification au propriétaire
    for c in candidats(db, aujourd_hui):
        if c.fingerprint in vues:
            continue
        vues.add(c.fingerprint)
        bilan["detectees"] += 1
        empreinte = c.empreinte_donnees()
        a = existantes.get(c.fingerprint)
        valeurs = {"rule_key": c.rule_key, "severity": c.severity, "title": c.title[:300], "message": c.message,
                   "details": c.details, "amount": c.amount, "period_month": c.period_month,
                   "reservation_id": c.reservation_id, "expense_id": c.expense_id, "statement_id": c.statement_id}
        if a is None:
            db.add(Anomaly(property_id=bien.id, fingerprint=c.fingerprint, data_hash=empreinte, **valeurs))
            bilan["nouvelles"] += 1
            if c.severity == "important":
                importantes.append(c.title)
            continue
        for cle, valeur in valeurs.items():
            setattr(a, cle, valeur)
        a.last_seen_at = maintenant
        auto_close = a.status == "close" and (a.resolution_note or "").startswith("Plus détectée")
        if (a.data_hash != empreinte and a.status in ("justifiee", "close")) or auto_close:
            note = "données modifiées" if a.data_hash != empreinte else "de nouveau détectée"
            a.resolution_note = f"{a.resolution_note or ''} — rouverte le {aujourd_hui:%d/%m/%Y} ({note})".strip(" —")
            a.status, a.resolved_at = "ouverte", None
            bilan["rouvertes"] += 1
            if c.severity == "important":
                importantes.append(c.title)
        a.data_hash = empreinte
    for empreinte, a in existantes.items():
        if empreinte not in vues and a.status in STATUTS_ACTIFS:
            a.status, a.resolved_at = "close", maintenant
            a.resolution_note = (f"Plus détectée le {aujourd_hui:%d/%m/%Y} : les données ont été corrigées "
                                 "ou complétées.")
            bilan["resolues"] += 1
    db.flush()
    bilan["nouvelles_importantes"] = importantes
    return bilan
