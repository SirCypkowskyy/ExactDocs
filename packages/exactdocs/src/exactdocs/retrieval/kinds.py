"""The retrieval domain's closed value sets: the account roles that mode rules know.

Also whom a mode rule is for, the algorithms the Redis backend can index a space's vectors
with, the engines of the Elastic backends, how much text a search returns, who shares cached
agentic answers, the kinds of scope the spend ledger counts to, what each vector store needs to
search, and the model roles an operator configures (and the ones that think).
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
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


class ElasticFlavour(StrEnum):
    """The engine of an Elastic backend, and the name the backend is registered under (#354)."""

    ELASTICSEARCH = "elasticsearch"
    """Elasticsearch."""
    OPENSEARCH = "opensearch"
    """OpenSearch: another vector field type, and a hybrid query of its own."""


ELASTIC_MIN_MAJOR: Final[Mapping[ElasticFlavour, int]] = MappingProxyType(
    {ElasticFlavour.ELASTICSEARCH: 8, ElasticFlavour.OPENSEARCH: 2}
)
"""The oldest major version of each engine the adapter works with (dense vectors with cosine
similarity and filtered kNN)."""


class Detail(StrEnum):
    """How much text a ``search_docs`` call asks for."""

    CONCISE = "concise"
    """The default budget (``default_token_budget``)."""
    DETAILED = "detailed"
    """Up to ``WHOLE_FIRST_CHUNK_TOKEN_CAP``."""


class AgentCacheAudience(StrEnum):
    """Who shares cached agentic answers (``[ai.agentic_cache] scope``)."""

    LIBRARY = "library"
    """Every caller of a library's version."""
    CALLER = "caller"
    """Each caller only their own."""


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
