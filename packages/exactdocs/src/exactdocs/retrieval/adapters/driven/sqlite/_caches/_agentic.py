"""The agentic answer cache."""

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._caches._agentic_rows import (
    cached_answer,
    in_scope,
    newest_first,
    packed,
)
from exactdocs.retrieval.adapters.driven.sqlite._tables import agentic_answers
from exactdocs.retrieval.constants._cache import AGENT_CACHE_PER_SCOPE
from exactdocs.retrieval.constants._indexes import VECTOR_BATCH
from exactdocs.retrieval.models import AgentCacheScope, CachedAgentAnswer


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteAgentAnswerCache:
    """Implements ``ports.driven.AgentAnswerCache`` in ``retrieval_agentic_answers``.

    The same statements run on SQLite and PostgreSQL (an upsert of each dialect).
    """

    engine: AsyncEngine
    """The application database."""
    per_scope: int = AGENT_CACHE_PER_SCOPE
    """The most answers kept per scope; the oldest go first."""

    async def scoped(self, scope: AgentCacheScope) -> Sequence[CachedAgentAnswer]:
        """Read every answer of a scope.

        Args:
            scope: The scope.

        Returns:
            Its answers, newest first.
        """
        statement = (
            select(agentic_answers)
            .where(in_scope(scope))
            .order_by(*newest_first)
            .limit(self.per_scope)
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(statement)).all()
        return [cached_answer(row) for row in rows]

    async def put(self, answer: CachedAgentAnswer) -> None:
        """Keep the newer answer for a question, replace exact ties and trim the scope.

        Args:
            answer: The answer.
        """
        scope = answer.scope
        values = {
            "manifest_id": scope.manifest_id,
            "model": scope.model,
            "fingerprint": scope.fingerprint,
            "question_hash": answer.question.question_hash,
            "library": scope.library,
            "similarity": scope.similarity,
            "terms": json.dumps(list(answer.question.terms)),
            "guards": json.dumps(list(answer.question.guards)),
            "vector": packed(answer.question.vector),
            "picks": json.dumps(
                [
                    {
                        "chunk_id": p.chunk_id,
                        "justification": p.justification,
                        "explored_path": list(p.explored_path),
                    }
                    for p in answer.picks
                ]
            ),
            "answer_limit": answer.limit,
            "candidates": answer.candidates,
            "complete": int(answer.complete),
            "created_at": answer.created_at.astimezone(UTC).isoformat(),
        }
        upsert = (
            postgres_insert(agentic_answers)
            if self.engine.dialect.name == "postgresql"
            else sqlite_insert(agentic_answers)
        ).values(values)
        keys = ("manifest_id", "model", "fingerprint", "question_hash")
        upsert = upsert.on_conflict_do_update(
            index_elements=[agentic_answers.c[k] for k in keys],
            set_={k: upsert.excluded[k] for k in values if k not in keys},
            where=upsert.excluded.created_at >= agentic_answers.c.created_at,
        )
        newest = (
            select(agentic_answers.c.question_hash)
            .where(in_scope(scope))
            .order_by(*newest_first)
            .limit(self.per_scope)
        )
        trim = delete(agentic_answers).where(
            in_scope(scope), agentic_answers.c.question_hash.not_in(newest.scalar_subquery())
        )
        # Concurrent writers would otherwise trim the same row and leave an extra one.
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            await connection.execute(upsert)
            await connection.execute(trim)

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
                    delete(agentic_answers).where(agentic_answers.c.manifest_id.in_(part))
                )
                deleted += result.rowcount
        return deleted

    async def forget_library(self, library: str) -> int:
        """Delete a library's answers.

        Args:
            library: The library, any letter case.

        Returns:
            How many answers were deleted.
        """
        statement = delete(agentic_answers).where(agentic_answers.c.library == library.casefold())
        async with self.engine.begin() as connection:
            return (await connection.execute(statement)).rowcount

    async def prune(
        self, written_before: datetime, keep_models: Collection[str], keep_similarity: str
    ) -> int:
        """Delete answers past the TTL, of models not kept, or of another similarity space.

        Args:
            written_before: The TTL's cutoff.
            keep_models: The models still configured.
            keep_similarity: The space questions are compared in now.

        Returns:
            How many answers were deleted.
        """
        cutoff = written_before.astimezone(UTC).isoformat()
        # An empty list makes NOT IN true for every row: no model is configured, all go.
        stale = or_(
            agentic_answers.c.created_at < cutoff,
            agentic_answers.c.model.not_in(sorted(set(keep_models))),
            agentic_answers.c.similarity != keep_similarity,
        )
        async with self.engine.begin() as connection:
            return (await connection.execute(delete(agentic_answers).where(stale))).rowcount
