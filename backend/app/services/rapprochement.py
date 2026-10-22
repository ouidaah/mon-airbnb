"""Rapprochement séjour par séjour : ce que dit Airbnb ↔ ce que déclare la conciergerie (Sprint 4, docs/10).

Conversion de contrôle à la parité fixe 1 € = 655,957 FCFA. Un écart relatif inférieur à SEUIL_CHANGE est présenté
comme un écart de change (conversion bancaire), au-delà comme un écart de montant à éclaircir. Ton neutre.
"""

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ImportBatch, Reservation
from app.services.comptes_rendus import logement

PARITE = {"EUR": Decimal("655.957"), "XOF": Decimal(1)}
SEUIL_CHANGE = Decimal("0.005")  # 0,5 %
LIBELLES = {
    "concordant": "Concordant",
    "ecart_change": "Concordant (écart de change)",
    "ecart_montant": "Écart de montant à éclaircir",
    "dates_differentes": "Dates différentes",
    "non_declare": "Réservé sur Airbnb, pas encore déclaré",
    "absent_airbnb": "Déclaré « Airbnb », absent de l'export Airbnb",
}


def _declare(r: Reservation) -> Decimal | None:
    montants = [m.amount for m in r.movements if m.kind == "montant_declare"]
    return sum(montants, Decimal(0)) if montants else None


def rapprochement(db: Session) -> dict:
    bien = logement(db)
    reservations = list(db.scalars(select(Reservation).where(Reservation.property_id == bien.id,
                                                             Reservation.status != "annulee")
                                   .order_by(Reservation.check_in)))
    imports = list(db.scalars(select(ImportBatch).where(ImportBatch.status == "confirme")))
    couverture = [(i.coverage_start, i.coverage_end) for i in imports if i.coverage_start]
    lignes = []
    for r in reservations:
        declare = _declare(r)
        if r.airbnb_revenu is None:
            couvert = any(debut <= r.check_in < fin for debut, fin in couverture)
            if r.source == "airbnb" and couvert:
                lignes.append({"statut": "absent_airbnb", "reservation": r, "declare": declare})
            continue
        equivalent = (r.airbnb_revenu * PARITE.get(r.airbnb_devise, Decimal(0))).quantize(Decimal(1), ROUND_HALF_UP)
        if declare is None:
            statut = "non_declare"
        elif (r.airbnb_check_in, r.airbnb_check_out) != (r.check_in, r.check_out):
            statut = "dates_differentes"
        elif equivalent and abs(declare - equivalent) / equivalent <= SEUIL_CHANGE:
            statut = "ecart_change" if declare != equivalent else "concordant"
        else:
            statut = "ecart_montant"
        lignes.append({"statut": statut, "reservation": r, "declare": declare, "equivalent": equivalent})

    def sortie(ligne: dict) -> dict:
        r, declare, equivalent = ligne["reservation"], ligne["declare"], ligne.get("equivalent")
        return {
            "statut": ligne["statut"], "libelle": LIBELLES[ligne["statut"]], "reservation_id": r.id,
            "code": r.confirmation_code, "voyageur": r.guest_label, "source_declaree": r.source,
            "declare_du": r.check_in.isoformat(), "declare_au": r.check_out.isoformat(),
            "airbnb_du": r.airbnb_check_in.isoformat() if r.airbnb_check_in else None,
            "airbnb_au": r.airbnb_check_out.isoformat() if r.airbnb_check_out else None,
            "airbnb_revenu": str(r.airbnb_revenu) if r.airbnb_revenu is not None else None,
            "airbnb_devise": r.airbnb_devise, "airbnb_equivalent_xof": str(equivalent) if equivalent else None,
            "declare_xof": str(declare) if declare is not None else None,
            "ecart_xof": str(declare - equivalent) if declare is not None and equivalent else None,
            "taux_implicite": str((declare / r.airbnb_revenu).quantize(Decimal("0.01")))
            if declare is not None and r.airbnb_revenu else None,
        }

    resultat = [sortie(ligne) for ligne in lignes]
    synthese = {}
    for ligne in resultat:
        bloc = synthese.setdefault(ligne["statut"], {"libelle": ligne["libelle"], "nombre": 0, "ecart_xof": Decimal(0),
                                                     "airbnb_equivalent_xof": Decimal(0)})
        bloc["nombre"] += 1
        bloc["ecart_xof"] += Decimal(ligne["ecart_xof"] or 0)
        bloc["airbnb_equivalent_xof"] += Decimal(ligne["airbnb_equivalent_xof"] or 0)
    return {
        "parite": "1 € = 655,957 FCFA",
        "imports": len(imports),
        "couverture": [{"debut": d.isoformat(), "fin": f.isoformat()} for d, f in couverture],
        "synthese": {k: {**v, "ecart_xof": str(v["ecart_xof"]),
                         "airbnb_equivalent_xof": str(v["airbnb_equivalent_xof"])} for k, v in synthese.items()},
        "lignes": resultat,
    }
