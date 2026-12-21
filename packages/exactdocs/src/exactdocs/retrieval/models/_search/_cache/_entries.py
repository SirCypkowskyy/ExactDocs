"""What the agentic answer cache keeps: questions as hashes, picks and answers (#100)."""

import hashlib
import hmac
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from exactdocs.retrieval.constants._cache import AGENT_CACHE_TERM_HASH_CHARS
from exactdocs.retrieval.models._index import ChunkId
from exactdocs.retrieval.models._search._cache._questions import (
    dense_similarity,
    question_guards,
    question_terms,
)
from exactdocs.retrieval.models._search._cache._scopes import AgentCacheScope
from exactdocs.retrieval.models._search._hyde import normalized_query


@dataclass(frozen=True, slots=True, kw_only=True)
class CachedQuestion:
    """A question as the agentic answer cache keeps it: hashes and an embedding, never its text.

    ``question_hash`` is an HMAC-SHA256 of the normalized question and each of ``terms`` an HMAC
    of one term (``AGENT_CACHE_TERM_HASH_CHARS`` hex characters), under the instance's agentic
    cache key, so neither can be checked against likely questions without that key. Equal terms
    have equal hashes, so the lexical similarity of two questions is the same on their hashes.
    """

    question_hash: str
    """HMAC-SHA256 (hex) of ``normalized_query``."""
    terms: tuple[str, ...]
    """The HMAC of each of ``question_terms``, in order."""
    guards: tuple[str, ...] = ()
    """The HMAC of each of ``question_guards``, in their order."""
    vector: tuple[float, ...] | None = None
    """The question's embedding in the scope's space; ``None`` in a ``bm25`` scope."""

    @classmethod
    def of(cls, query: str, *, key: bytes, vector: Sequence[float] | None = None) -> CachedQuestion:
        """Hash a question.

        Args:
            query: The question as the caller sent it.
            key: The instance's agentic cache key.
            vector: Its embedding, when the scope compares embeddings.

        Returns:
            The question.
        """

        def keyed(text: str) -> str:
            """HMAC a text under the cache key.

            Args:
                text: The text.

            Returns:
                The HMAC-SHA256, in hex.
            """
            return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()

        return cls(
            question_hash=keyed(normalized_query(query)),
            terms=tuple(keyed(t)[:AGENT_CACHE_TERM_HASH_CHARS] for t in question_terms(query)),
            guards=tuple(keyed(g)[:AGENT_CACHE_TERM_HASH_CHARS] for g in question_guards(query)),
            vector=None if vector is None else tuple(vector),
        )

    def similarity(self, other: CachedQuestion) -> float:
        """Say whether two questions are the same question asked again (1) or not (0).

        A re-ask has the same content terms in the same order, after filler is dropped and
        words are folded, and the same guards. Neither words nor embeddings tell a sibling or
        an opposite ("enable" / "disable", "client" / "server") from a paraphrase (the default
        embedding model scores both 0.85 to 0.96), and order carries meaning ("replace requests
        with httpx"), so there is no partial match. When both questions have an embedding, its
        cosine must also clear the threshold, as a confirmation, never as a bridge.

        Args:
            other: A cached question of the same scope.

        Returns:
            1 for the same normalized question; 0 when their guards or their terms (in order)
            differ; else 1, or their embeddings' cosine when both have one.
        """
        if self.question_hash == other.question_hash:
            return 1.0
        if self.guards != other.guards or self.terms != other.terms:
            return 0.0
        if self.vector is None or other.vector is None:
            return 1.0
        return dense_similarity(self.vector, other.vector)


@dataclass(frozen=True, slots=True, kw_only=True)
class CachedPick:
    """A chunk a cached agentic answer holds, with what the agent said and did for it."""

    chunk_id: ChunkId
    """The chunk; looked up again in the pinned manifest, under the tag filter, at every hit."""
    justification: str
    """The agent's justification, already made safe (``model_text``)."""
    explored_path: tuple[str, ...] = ()
    """The read calls that reached its article."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CachedAgentAnswer:
    """An agentic answer kept for similar questions of the same scope."""

    scope: AgentCacheScope
    """What it belongs to."""
    question: CachedQuestion
    """The question it answered."""
    picks: tuple[CachedPick, ...]
    """Its chunks, best first."""
    limit: int
    """How many chunks the agent was asked for: a search asking for more runs the agent."""
    candidates: int
    """How many chunks the agent looked at."""
    complete: bool
    """False when the agent picked more than ``limit``."""
    created_at: datetime
    """When it was found; the TTL counts from it."""

    @property
    def retention_key(self) -> tuple[datetime, str]:
        """Order scoped answers by freshness, then hash, with the largest key first.

        Returns:
            The UTC instant and the question's hexadecimal digest.
        """
        return self.created_at.astimezone(UTC), self.question.question_hash
