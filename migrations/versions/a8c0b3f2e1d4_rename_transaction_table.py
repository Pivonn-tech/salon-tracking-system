"""rename transaction table

Revision ID: a8c0b3f2e1d4
Revises: 3743182af2f0
Create Date: 2026-03-27 10:20:00.000000

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = "a8c0b3f2e1d4"
down_revision = "3743182af2f0"
branch_labels = None
depends_on = None


def upgrade():
    op.rename_table("transaction", "transactions")


def downgrade():
    op.rename_table("transactions", "transaction")
