"""The release check (#736): its web UI switch and its last answer.

``bootstrap_release_check`` holds one row (``id`` 1) once the check was switched or ran: the web
UI's switch (``enabled``; NULL: never switched, ``update_check`` in the settings wins over it),
the latest stable release PyPI named, and when it was last asked (ISO 8601 text, as elsewhere).
It is in the database, not the data directory, so every process of an instance follows the same
switch and asks at most once a day between them.

Revision ID: 5b7e2d9c41a6
Revises: 7b1e4d9a3c56
"""

import sqlalchemy as sa
from alembic import op

revision = "5b7e2d9c41a6"
down_revision = "7b1e4d9a3c56"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bootstrap_release_check",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("enabled", sa.Boolean),
        sa.Column("latest", sa.Text),
        sa.Column("checked_at", sa.Text),
    )


def downgrade() -> None:
    op.drop_table("bootstrap_release_check")
