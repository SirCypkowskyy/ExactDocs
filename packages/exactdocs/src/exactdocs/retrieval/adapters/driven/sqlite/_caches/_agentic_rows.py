"""A cached agentic answer's row: its scope, its order and how it is read back."""

import json
import struct
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Row, and_

from exactdocs.retrieval.adapters.driven.sqlite._tables import agentic_answers
from exactdocs.retrieval.models import (
    AgentCacheScope,
    CachedAgentAnswer,
    CachedPick,
    CachedQuestion,
    ChunkId,
)


def packed(vector: Sequence[float] | None) -> bytes | None:
    """Store a question's embedding as float32, little-endian.

    Args:
        vector: The embedding, if any.

    Returns:
        The bytes, or ``None``.
    """
    return None if vector is None else struct.pack(f"<{len(vector)}f", *vector)


def _unpacked(blob: bytes | None) -> tuple[float, ...] | None:
    """Read a question's embedding back.

    Args:
        blob: What ``packed`` stored.

    Returns:
        The embedding, or ``None``.
    """
    return None if blob is None else struct.unpack(f"<{len(blob) // 4}f", blob)


def cached_answer(row: Row[Any]) -> CachedAgentAnswer:
    """Read a cached agentic answer from its row.

    Args:
        row: A ``retrieval_agentic_answers`` row.

    Returns:
        The answer.
    """
    scope = AgentCacheScope(
        library=row.library,
        manifest_id=row.manifest_id,
        model=row.model,
        fingerprint=row.fingerprint,
        similarity=row.similarity,
    )
    question = CachedQuestion(
        question_hash=row.question_hash,
        terms=tuple(json.loads(row.terms)),
        guards=tuple(json.loads(row.guards)),
        vector=_unpacked(row.vector),
    )
    picks = tuple(
        CachedPick(
            chunk_id=ChunkId(p["chunk_id"]),
            justification=p["justification"],
            explored_path=tuple(p["explored_path"]),
        )
        for p in json.loads(row.picks)
    )
    return CachedAgentAnswer(
        scope=scope,
        question=question,
        picks=picks,
        limit=row.answer_limit,
        candidates=row.candidates,
        complete=bool(row.complete),
        created_at=datetime.fromisoformat(row.created_at),
    )


def in_scope(scope: AgentCacheScope) -> ColumnElement[bool]:
    """Select a scope's rows.

    Args:
        scope: The scope.

    Returns:
        The condition.
    """
    return and_(
        agentic_answers.c.manifest_id == scope.manifest_id,
        agentic_answers.c.model == scope.model,
        agentic_answers.c.fingerprint == scope.fingerprint,
    )


newest_first = (agentic_answers.c.created_at.desc(), agentic_answers.c.question_hash.desc())
"""SQL equivalent of descending ``CachedAgentAnswer.retention_key``."""
