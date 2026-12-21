"""The retrieval domain's closed value sets: the account roles that mode rules know.

Also whom a mode rule is for, the algorithms the Redis backend can index a space's vectors
with, the kinds of scope the spend ledger counts to, and what each vector store needs to search.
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


class SpendScope(StrEnum):
    """A kind of scope the spend ledger counts to: the first part of its row key.

    The usage and its history name it too (docs/decisions/ai-retrieval/cost.md).
    """

    INSTANCE = "instance"
    """What the whole instance spends; its scope ID is ``SPEND_INSTANCE_ID``."""
    EMBEDDING = "embedding"
    """What embedding runs spend, instance-wide (the separate embedding budget); its scope ID is
    ``SPEND_INSTANCE_ID``. Embedding runs count to the instance's and the library's rows as
    well."""
    LIBRARY = "library"
    """What one library spends; its scope ID is the library ID."""
    USER = "user"
    """What one account spends (the API token's or the session's); its scope ID is the account
    ID. A stdio MCP process has no account: it counts to instance and library only."""


SPEND_INSTANCE_WIDE_KINDS: Final[frozenset[SpendScope]] = frozenset(
    {SpendScope.INSTANCE, SpendScope.EMBEDDING}
)
"""The scope kinds with one row per window, whose scope ID is ``SPEND_INSTANCE_ID``, and which
the harness keys leave unscoped; the others (``library``, ``user``) have one per library or
account."""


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
