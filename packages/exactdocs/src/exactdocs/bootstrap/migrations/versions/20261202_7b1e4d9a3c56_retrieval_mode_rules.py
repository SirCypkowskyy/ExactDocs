"""Retrieval mode rules and each account's own default mode (#731).

``retrieval_mode_rules`` holds which modes the accounts of an account role (``admin``, ``user``)
or the members of a group may use: one row per role or group, ``modes`` a JSON list of
``RetrievalMode`` values. No row for anyone: every account may use every mode, as before.
``retrieval_account_modes`` holds the default mode an account chose for its own searches; the
account ID is held by value (no cross-domain foreign key).

Revision ID: 7b1e4d9a3c56
Revises: 38424919f102
"""

import sqlalchemy as sa
from alembic import op

revision = "7b1e4d9a3c56"
down_revision = "38424919f102"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "retrieval_mode_rules",
        sa.Column("kind", sa.Text, primary_key=True),
        sa.Column("subject", sa.Text, primary_key=True),
        sa.Column("modes", sa.Text, nullable=False),
    )
    op.create_table(
        "retrieval_account_modes",
        sa.Column("account_id", sa.Text, primary_key=True),
        sa.Column("mode", sa.Text, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("retrieval_account_modes")
    op.drop_table("retrieval_mode_rules")
