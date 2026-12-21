"""The retrieval domain's closed value sets: the account roles that mode rules know.

Also whom a mode rule is for, the algorithms the Redis backend can index a space's vectors
with, what each vector store needs to search, and the model roles an operator configures (and
the ones that think).
"""

from enum import StrEnum
from typing import Final


class AccountRole(StrEnum):
    """An account's role, as mode rules see it (#731).

    The values of identity's ``Role``, held by value because domains do not import each other.
    """

    ADMIN = "admin"
    """An administrator of the instance."""
    USER = "user"
    """Any other account, and an account that identity does not know."""


class RedisVectorAlgorithm(StrEnum):
    """How the Redis backend indexes a space's vectors: its ``vector_algorithm`` option."""

    HNSW = "hnsw"
    """Approximate nearest neighbours over an HNSW graph, the default."""
    FLAT = "flat"
    """Exact search: every vector is compared with the query."""


class ModeRuleKind(StrEnum):
    """Whom a mode rule is for (#731)."""

    ROLE = "role"
    """Every account with one account role: ``admin`` or ``user``."""
    GROUP = "group"
    """Every member of one group, named as ExactDocs stores it (``group_prefix`` included)."""


class VectorStoreRequirement(StrEnum):
    """What a vector store needs to search, as `/api/health` and the vector store state name it."""

    SQLITE_VEC = "sqlite-vec"
    """The sqlite-vec extension, on SQLite."""
    LIBSQL = "libSQL vectors"
    """libSQL's own vector functions, on a libSQL database (it loads no extension)."""
    PGVECTOR = "vector"
    """pgvector's PostgreSQL extension. The store creates it (``CREATE EXTENSION IF NOT
    EXISTS``) the first time it is needed, when it is not in the database yet."""
    MEMORY = "memory"
    """Nothing outside this process: the in-memory reference store."""


class ModelRole(StrEnum):
    """A model an operator can configure; which ones are set decides the modes on offer.

    No mode needs ``judge`` to run; the LLM judge (#96) uses it to rerank. It defaults to the
    ``llm`` role.
    """

    EMBEDDING = "embedding"
    """Turns chunks and queries into vectors (hybrid search). Instance-wide only."""
    RERANKER = "reranker"
    """Reorders the best candidates of any mode (reranking is a flag on top of a mode)."""
    LLM = "llm"
    """Writes hypothetical answers (HyDE) and drives the agentic explorer."""
    JUDGE = "judge"
    """An LLM that grades candidates (#96), or a decision model that gives each the probability
    that it answers the query (#735); the ``llm`` role when it is not set."""


THINKING_ROLES: Final[frozenset[ModelRole]] = frozenset({ModelRole.LLM, ModelRole.JUDGE})
"""The roles whose model takes a thinking level (#421): the chat roles, ``llm`` and ``judge``."""
