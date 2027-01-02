"""The GitHub Apps an instance admin connects in the web UI, and the creations under way.

``ingestion_github_apps`` has a row for each: the app and its private key, sealed with the
instance's key under its own purpose. ``ingestion_github_app_setups`` remembers for an hour who
started creating an app on GitHub; taking a row out is what makes GitHub's answer count once.
``ingestion_library_credentials.kind`` says which libraries an app reads, without opening every
credential; it is NULL for the tokens and deploy keys stored before.

Revision ID: 4d8f2b6c91ae
Revises: 9c3e5a7f1d24
"""

import sqlalchemy as sa
from alembic import op

revision = "4d8f2b6c91ae"
down_revision = "9c3e5a7f1d24"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ingestion_library_credentials", sa.Column("kind", sa.Text))
    op.create_table(
        "ingestion_github_apps",
        sa.Column("client_id", sa.Text, primary_key=True),
        sa.Column("sealed", sa.Text, nullable=False),
        sa.Column("connected_at", sa.Text, nullable=False),
    )
    op.create_table(
        "ingestion_github_app_setups",
        sa.Column("state_hash", sa.Text, primary_key=True),
        sa.Column("owner", sa.Text, nullable=False),
        sa.Column("base_url", sa.Text, nullable=False),
        sa.Column("created_at", sa.Text, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ingestion_github_app_setups")
    op.drop_table("ingestion_github_apps")
    op.drop_column("ingestion_library_credentials", "kind")
