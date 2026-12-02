"""The spend ledger's counters are 64-bit, as the budgets they are compared with (#722).

``retrieval_ai_spend`` was created with ``sa.Integer`` counters (``9c4e1a7b3f52``,
``b5e8d2a7c4f9``): 64 bits on SQLite, but 32 on PostgreSQL, where a window stopped counting at
2^31 - 1 micro-dollars (about $2,147) or tokens with ``integer out of range``. The budgets in
``retrieval_library_settings`` are already ``BigInteger`` (``b8e5c3a1f9d7``). On SQLite the batch
rebuilds the table with the same rows; on PostgreSQL the columns change type in place.

No other counter needs it: ``retrieval_ai_spend_replays`` holds no counter; the usage counts are
per day and key, the ingestion job counters per job, manifest sizes per file (bounded by the
importer's limit), all far below 2^31.

Revision ID: 38424919f102
Revises: e8a3f5c2b917
"""

import sqlalchemy as sa
from alembic import op

revision = "38424919f102"
down_revision = "e8a3f5c2b917"
branch_labels = None
depends_on = None

_COUNTERS = ("input_tokens", "output_tokens", "requests", "usd_micros", "unpriced", "local_tokens")


def _retype(old: type[sa.Integer], new: type[sa.Integer]) -> None:
    with op.batch_alter_table("retrieval_ai_spend") as batch:
        for name in _COUNTERS:
            batch.alter_column(
                name,
                existing_type=old(),
                type_=new(),
                existing_nullable=False,
                existing_server_default=sa.text("0"),
            )


def upgrade() -> None:
    _retype(sa.Integer, sa.BigInteger)


def downgrade() -> None:
    # A counter past 2^31 - 1 does not fit PostgreSQL's integer: the downgrade fails there, rolling
    # back, rather than cut a window's spend.
    _retype(sa.BigInteger, sa.Integer)
