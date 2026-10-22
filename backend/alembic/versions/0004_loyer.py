"""Loyer : le propriétaire est locataire de l'appartement (bail Zogbo) et règle lui-même le loyer.

- catégories système : loyer et charges locatives (exploitation), caution (hors résultat, récupérable),
  frais de mise en location (investissement initial : loyers et frais avant l'ouverture, décoration…) ;
- type de fournisseur « bailleur ».

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

NOUVELLES = [
    ("loyer", "Loyer", "exploitation", 15),
    ("charges_locatives", "Charges locatives (gardiennage, vidange)", "exploitation", 16),
    ("caution", "Caution (dépôt de garantie)", "hors_resultat", 17),
    ("mise_en_location", "Frais de mise en location", "investissement", 18),
]


def upgrade() -> None:
    categorie = sa.table("expense_category", sa.column("name"), sa.column("nature"), sa.column("system_key"),
                         sa.column("sort_order"))
    op.bulk_insert(categorie, [{"system_key": c, "name": n, "nature": nat, "sort_order": o} for c, n, nat, o in NOUVELLES])
    op.drop_constraint(op.f("ck_supplier_kind"), "supplier", type_="check")
    op.create_check_constraint(
        "kind", "supplier", "kind IN ('conciergerie', 'bailleur', 'artisan', 'fournisseur', 'administration', 'autre')")


def downgrade() -> None:
    op.execute("UPDATE supplier SET kind = 'autre' WHERE kind = 'bailleur'")
    op.drop_constraint(op.f("ck_supplier_kind"), "supplier", type_="check")
    op.create_check_constraint(
        "kind", "supplier", "kind IN ('conciergerie', 'artisan', 'fournisseur', 'administration', 'autre')")
    op.execute("DELETE FROM expense_category WHERE system_key IN ('loyer', 'charges_locatives', 'caution', "
               "'mise_en_location') AND NOT EXISTS (SELECT 1 FROM expense WHERE expense.category_id = expense_category.id)")
