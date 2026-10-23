"""Équivalent en euros des montants en FCFA : parité fixe 1 € = 655,957 FCFA (franc CFA de l'UEMOA).

Affichage seulement : tous les calculs et contrôles restent faits en FCFA, ce qui évite tout écart d'arrondi.
"""

from decimal import ROUND_HALF_UP, Decimal

PARITE_EUR = Decimal("655.957")
CENTIME = Decimal("0.01")
UNITE = Decimal(1)
MENTION = "Équivalents en euros à la parité fixe 1 € = 655,957 FCFA (indicatifs, arrondis)."


def en_euros(montant_xof, precision: Decimal = CENTIME) -> Decimal:
    return (Decimal(str(montant_xof)) / PARITE_EUR).quantize(precision, ROUND_HALF_UP)


def texte_euros(montant_xof) -> str:
    """« 4 911 € » (arrondi à l'euro, espace comme séparateur de milliers)."""
    valeur = en_euros(montant_xof, UNITE)
    return f"{'-' if valeur < 0 else ''}{abs(valeur):,.0f}".replace(",", " ") + " €"
