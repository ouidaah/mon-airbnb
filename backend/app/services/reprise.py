"""Reprise d'un lot de dépenses historiques (JSON + justificatifs), en ligne de commande.

Format :
{
  "fournisseurs": [{"name": "Gérard Z.", "kind": "bailleur"}],
  "depenses": [{
     "cle": "loyer-2025T4",                # identifiant de reprise : relancer la reprise ne crée pas de doublon
     "categorie": "loyer",                 # clé système de la catégorie
     "fournisseur": "Gérard Z.",
     "label": "...", "expense_date": "2025-10-05", "payment_date": "2025-10-05",
     "service_period_start": "2025-10-01", "service_period_end": "2025-12-31",
     "amount_total": "960000", "currency": "XOF", "status": "paye", "payment_method": null,
     "comments": "...", "justificatifs": [{"fichier": "quittance.jpg", "kind": "recu"}]
  }],
  "annulations": [{"cle": "loyer-2025T4", "motif": "..."}]   # corrige une reprise précédente (jamais d'effacement)
}
Chaque dépense est validée par les mêmes règles que la saisie à l'écran (schéma DepenseIn).
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Expense, ExpenseCategory, ExpenseDocument, Supplier
from app.schemas import DepenseIn
from app.services import documents
from app.services.audit import differences, instantane, journaliser
from app.services.comptes_rendus import logement, normaliser


def _marque(cle: str) -> str:
    return f"[reprise:{cle}]"


def importer_depenses(db: Session, contenu_json: str, dossier: Path) -> list[str]:
    donnees = json.loads(contenu_json)
    messages = []
    for f in donnees.get("fournisseurs", []):
        if db.scalar(select(Supplier).where(Supplier.normalized_name == normaliser(f["name"]))) is None:
            fournisseur = Supplier(name=f["name"], normalized_name=normaliser(f["name"]), kind=f.get("kind", "autre"),
                                   notes=f.get("notes"))
            db.add(fournisseur)
            db.flush()
            journaliser(db, "fournisseur_cree_cli", entite=fournisseur, apres=instantane(fournisseur))
            messages.append(f"Fournisseur créé : {f['name']}")

    for a in donnees.get("annulations", []):
        depense = db.scalar(select(Expense).where(Expense.comments.contains(_marque(a["cle"]))))
        if depense is None:
            raise ValueError(f"Annulation : aucune dépense reprise sous la clé « {a['cle']} »")
        if depense.status == "annule":
            messages.append(f"{a['cle']} : déjà annulée, ignorée")
            continue
        avant = instantane(depense)
        depense.status, depense.cancel_reason = "annule", a["motif"]
        depense.cancelled_at = depense.updated_at = datetime.now(UTC)
        depense.version += 1
        db.flush()
        journaliser(db, "depense_annulee_cli", entite=depense,
                    **dict(zip(("avant", "apres"), differences(avant, instantane(depense)), strict=True)))
        messages.append(f"{a['cle']} : annulée ({a['motif']})")

    bien = logement(db)
    for d in donnees.get("depenses", []):
        marque = _marque(d["cle"])
        if db.scalar(select(Expense.id).where(Expense.comments.contains(marque))):
            messages.append(f"{d['cle']} : déjà repris, ignoré")
            continue
        categorie = db.scalar(select(ExpenseCategory).where(ExpenseCategory.system_key == d["categorie"]))
        if categorie is None:
            raise ValueError(f"{d['cle']} : catégorie inconnue « {d['categorie']} »")
        fournisseur = None
        if d.get("fournisseur"):
            fournisseur = db.scalar(select(Supplier).where(Supplier.normalized_name == normaliser(d["fournisseur"])))
            if fournisseur is None:
                raise ValueError(f"{d['cle']} : fournisseur inconnu « {d['fournisseur']} »")
        saisie = DepenseIn.model_validate({
            **{k: d.get(k) for k in ("label", "expense_date", "payment_date", "service_period_start",
                                     "service_period_end", "amount_total", "payment_method", "status")},
            "currency": d.get("currency", "XOF"), "category_id": categorie.id,
            "supplier_id": fournisseur.id if fournisseur else None,
            "comments": f"{d.get('comments', '').strip()} {marque}".strip()})
        depense = Expense(**saisie.model_dump(), property_id=bien.id, origin="import")
        db.add(depense)
        db.flush()
        journaliser(db, "depense_reprise_cli", entite=depense, apres=instantane(depense))
        pieces = 0
        for j in d.get("justificatifs", []):
            chemin = dossier / j["fichier"]
            document, _ = documents.enregistrer(db, chemin.read_bytes(), chemin.name, j.get("kind", "facture"))
            if db.get(ExpenseDocument, (depense.id, document.id)) is None:
                db.add(ExpenseDocument(expense_id=depense.id, document_id=document.id))
                pieces += 1
        messages.append(f"{d['cle']} : {saisie.label} — {saisie.amount_total} {saisie.currency}"
                        f" ({pieces} justificatif(s))")
    return messages
