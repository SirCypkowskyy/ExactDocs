"""The cache of HyDE's hypothetical answers."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._tables import hyde_answers
from exactdocs.retrieval.constants._indexes import VECTOR_BATCH
from exactdocs.retrieval.models import HydeKey


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteHypothesisCache:
    """Implements ``ports.driven.HypotheticalAnswerCache`` in ``retrieval_hyde_answers``.

    The same statements run on SQLite and PostgreSQL (an upsert of each dialect).
    """

    engine: AsyncEngine
    """The application database."""

    async def get(self, key: HydeKey) -> str | None:
        """Read a stored answer.

        Args:
            key: The query, the manifest and the model.

        Returns:
            The answer, or ``None``.
        """
        statement = select(hyde_answers.c.answer).where(
            hyde_answers.c.manifest_id == key.manifest_id,
            hyde_answers.c.model == key.model,
            hyde_answers.c.query_hash == key.query_hash,
        )
        async with self.engine.connect() as connection:
            return (await connection.execute(statement)).scalar_one_or_none()

    async def put(self, key: HydeKey, answer: str, at: datetime) -> None:
        """Store an answer, replacing one stored under the same key.

        Args:
            key: The query, the manifest and the model.
            answer: The hypothetical answer.
            at: When it was written.
        """
        values = {
            "manifest_id": key.manifest_id,
            "model": key.model,
            "query_hash": key.query_hash,
            "answer": answer,
            "created_at": at.astimezone(UTC).isoformat(),
        }
        upsert = (
            postgres_insert(hyde_answers)
            if self.engine.dialect.name == "postgresql"
            else sqlite_insert(hyde_answers)
        ).values(values)
        upsert = upsert.on_conflict_do_update(
            index_elements=[
                hyde_answers.c.manifest_id,
                hyde_answers.c.model,
                hyde_answers.c.query_hash,
            ],
            set_={"answer": upsert.excluded.answer, "created_at": upsert.excluded.created_at},
        )
        async with self.engine.begin() as connection:
            await connection.execute(upsert)

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete the answers of these manifests.

        Args:
            manifest_ids: The manifests.

        Returns:
            How many answers were deleted.
        """
        if not manifest_ids:
            return 0
        deleted = 0
        async with self.engine.begin() as connection:
            for part in batched(sorted(set(manifest_ids)), VECTOR_BATCH, strict=False):
                result = await connection.execute(
                    delete(hyde_answers).where(hyde_answers.c.manifest_id.in_(part))
                )
                deleted += result.rowcount
        return deleted

    async def prune(self, written_before: datetime, keep_models: Collection[str]) -> int:
        """Delete the answers written before a time, and those of models not kept.

        Args:
            written_before: The TTL's cutoff.
            keep_models: The models still configured.

        Returns:
            How many answers were deleted.
        """
        cutoff = written_before.astimezone(UTC).isoformat()
        # An empty list makes NOT IN true for every row: no model is configured, all go.
        stale = or_(
            hyde_answers.c.created_at < cutoff,
            hyde_answers.c.model.not_in(sorted(set(keep_models))),
        )
        async with self.engine.begin() as connection:
            return (await connection.execute(delete(hyde_answers).where(stale))).rowcount
