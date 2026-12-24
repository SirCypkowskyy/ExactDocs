"""Retrieval's tables, as the queries see them."""

from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
)

# Retrieval's tables, prefixed `retrieval_`. The schema itself is created by an Alembic revision
# in `exactdocs.bootstrap`; this is only the adapter's query-side description of it. There is no
# foreign key to the catalog: manifest IDs are held by value.
metadata = MetaData()
chunk_set_rows = Table(
    "retrieval_chunk_sets",
    metadata,
    Column("blob_sha", Text, primary_key=True),
    Column("config_hash", Text, primary_key=True),
    Column("digest", Text, nullable=False),  # ChunkSet.digest, to notice a stale config_hash
)
chunks = Table(
    "retrieval_chunks",
    metadata,
    # `id` is the stable key of the full-text index (`retrieval_search.rowid`).
    Column("id", Integer, primary_key=True),
    Column("blob_sha", Text, nullable=False),
    Column("config_hash", Text, nullable=False),
    Column("position", Integer, nullable=False),
    Column("heading_path", Text, nullable=False),  # JSON list
    Column("occurrence_index", Integer, nullable=False),
    # the part of a section split at its blocks (#141); 0 for a whole section
    Column("part", Integer, nullable=False, server_default="0"),
    Column("content", Text, nullable=False),
    Column("content_hash", Text, nullable=False),
    Column("anchor", Text, nullable=False),
    Column("code_languages", Text, nullable=False),  # JSON list
    # JSON list of [heading path, anchor, starts chunk]; NULL: stored before they were recorded
    Column("headings", Text, nullable=True),
    ForeignKeyConstraint(
        ["blob_sha", "config_hash"],
        ["retrieval_chunk_sets.blob_sha", "retrieval_chunk_sets.config_hash"],
        ondelete="CASCADE",
    ),
    UniqueConstraint("blob_sha", "config_hash", "position"),
)
indexed_manifests = Table(
    "retrieval_manifests",
    metadata,
    Column("manifest_id", Text, primary_key=True),
    Column("version_id", Text, nullable=False),
    Column("library", Text, nullable=False),
    Column("indexed_at", Text, nullable=False),  # ISO 8601, UTC
    Index("ix_retrieval_manifests_library_indexed_at", "library", "indexed_at"),
    Index("ix_retrieval_manifests_indexed_at", "indexed_at"),
)
manifest_chunks = Table(
    "retrieval_manifest_chunks",
    metadata,
    Column(
        "manifest_id",
        Text,
        ForeignKey("retrieval_manifests.manifest_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("chunk_id", Text, primary_key=True),
    Column("article_path", Text, nullable=False),
    Column("position", Integer, nullable=False),
    Column("total", Integer, nullable=False),
    Column("prev_chunk_id", Text),
    Column("next_chunk_id", Text),
    Column("tags", Text, nullable=False),  # JSON list
    Column("blob_sha", Text, nullable=False),
    Column("config_hash", Text, nullable=False),
    ForeignKeyConstraint(
        ["blob_sha", "config_hash"],
        ["retrieval_chunk_sets.blob_sha", "retrieval_chunk_sets.config_hash"],
    ),
    Index("ix_retrieval_manifest_chunks_article", "manifest_id", "article_path", "position"),
    Index("ix_retrieval_manifest_chunks_chunk_id", "chunk_id"),
)

library_settings = Table(
    "retrieval_library_settings",
    metadata,
    # The library ID case-folded: IDs match in any letter case.
    Column("library", Text, primary_key=True),
    Column("mode", Text),  # RetrievalMode value; NULL: the instance's mode applies
    # AI overrides (RET-06): off sends nothing of the library to any provider. `<profile>:<model>`.
    Column("ai_enabled", Integer, nullable=False, server_default="1"),
    Column("llm", Text),
    Column("judge", Text),
    Column("reranker", Text),
    # Its own thinking levels (#421): ThinkingLevel values; NULL: the instance's.
    Column("llm_thinking", Text),
    Column("judge_thinking", Text),
    Column("rerank_top_n", Integer),  # NULL: the instance's top N
    Column("rerank_with", Text),  # RerankWith value (#96); NULL: the instance's choice
    # The library's own budgets (#102); NULL: not limited by the library.
    Column("daily_usd_micros", BigInteger),
    Column("monthly_usd_micros", BigInteger),
    Column("daily_tokens", BigInteger),
    Column("monthly_tokens", BigInteger),
    # What its AGENTS.md / CLAUDE.md do for agentic retrieval (RET-08): RepoGuidance value.
    Column("repo_guidance", Text, nullable=False, server_default="off"),
)
# The instance roles' thinking levels set over the REST API (#421): one row per role
# (`llm`, `judge`); a level set in the environment or the configuration file wins over it.
role_settings = Table(
    "retrieval_role_settings",
    metadata,
    Column("role", Text, primary_key=True),
    Column("thinking", Text),  # ThinkingLevel value
)
# The modes the accounts of a role or the members of a group may use (#731): one row per role
# or group, `modes` a JSON list of RetrievalMode values.
mode_rules = Table(
    "retrieval_mode_rules",
    metadata,
    Column("kind", Text, primary_key=True),  # ModeRuleKind value
    Column("subject", Text, primary_key=True),  # `admin` / `user`, or the stored group name
    Column("modes", Text, nullable=False),
)
# The default mode an account chose for its own searches (#731); no row: none. The account ID is
# held by value (no cross-domain foreign key).
account_modes = Table(
    "retrieval_account_modes",
    metadata,
    Column("account_id", Text, primary_key=True),
    Column("mode", Text, nullable=False),  # RetrievalMode value
)
# Provider profiles managed over the REST API. The key is sealed by the secret box (its own HKDF
# purpose); every other field is JSON in `settings`, as `ProviderProfile` names them.
ai_providers = Table(
    "retrieval_ai_providers",
    metadata,
    Column("name", Text, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("settings", Text, nullable=False),
    Column("sealed_key", Text),
)

# The spend ledger (docs/decisions/ai-retrieval/cost.md, *Cost and budgets*): one row per scope and
# UTC window, added to atomically. US dollars are whole millionths, so additions stay exact; the
# counters are 64-bit, as the budgets they are compared with (PostgreSQL's integer stopped at 2^31).
ai_spend = Table(
    "retrieval_ai_spend",
    metadata,
    Column("scope_kind", Text, primary_key=True),
    Column("scope_id", Text, primary_key=True),
    Column("window_kind", Text, primary_key=True),  # SpendWindow value
    Column("window_start", Text, primary_key=True),  # ISO date, UTC
    Column("input_tokens", BigInteger, nullable=False, server_default="0"),
    Column("output_tokens", BigInteger, nullable=False, server_default="0"),
    Column("requests", BigInteger, nullable=False, server_default="0"),
    Column("usd_micros", BigInteger, nullable=False, server_default="0"),
    Column("unpriced", BigInteger, nullable=False, server_default="0"),  # requests without a price
    # Of the tokens, those of in-process (local) models: no token budget counts them (#284).
    Column("local_tokens", BigInteger, nullable=False, server_default="0"),
)
# HyDE's hypothetical answers (#94), by the searched manifest, the `llm` model and a SHA-256 of
# the normalized query (never its text). A changed version has a new manifest, so a new key; the
# rows of a removed manifest are deleted with its chunks.
hyde_answers = Table(
    "retrieval_hyde_answers",
    metadata,
    Column("manifest_id", Text, primary_key=True),
    Column("model", Text, primary_key=True),  # <profile>:<model>
    Column("query_hash", Text, primary_key=True),
    Column("answer", Text, nullable=False),
    Column("created_at", Text, nullable=False),  # ISO 8601, UTC: the TTL prunes by it
    Index("ix_retrieval_hyde_answers_created_at", "created_at"),
)
# The agentic answer cache (#100), by scope (the searched manifest, the `llm` model and a SHA-256
# fingerprint of the tag filter, the agent's limits and the similarity space) and an HMAC of the
# normalized question. The question is kept only as HMACs of it and of each term, and with an
# embedding model as its embedding (float32, little-endian), never as text.
agentic_answers = Table(
    "retrieval_agentic_answers",
    metadata,
    Column("manifest_id", Text, primary_key=True),
    Column("model", Text, primary_key=True),  # <profile>:<model>
    Column("fingerprint", Text, primary_key=True),
    Column("question_hash", Text, primary_key=True),
    Column("library", Text, nullable=False),  # case folded: a library's settings forget it
    Column("similarity", Text, nullable=False),  # bm25, or the embedding model's identity
    Column("terms", Text, nullable=False),  # JSON list of the terms' HMACs
    Column("guards", Text, nullable=False),  # JSON list of the numbers' and negations' HMACs
    Column("vector", LargeBinary, nullable=True),
    Column("picks", Text, nullable=False),  # JSON: chunk_id, justification, explored_path
    Column("answer_limit", Integer, nullable=False),
    Column("candidates", Integer, nullable=False),
    Column("complete", Integer, nullable=False),
    Column("created_at", Text, nullable=False),  # ISO 8601, UTC: the TTL prunes by it
    Index("ix_retrieval_agentic_answers_created_at", "created_at"),
    Index("ix_retrieval_agentic_answers_library", "library"),
)
# The replay tokens each row has taken (the harness's ``SpendEntry.token``): a response replayed
# after a crash adds to a row once. Dropped once their window is over.
ai_spend_replays = Table(
    "retrieval_ai_spend_replays",
    metadata,
    Column("token", Text, primary_key=True),
    Column("scope_kind", Text, primary_key=True),
    Column("scope_id", Text, primary_key=True),
    Column("window_kind", Text, primary_key=True),
    Column("window_start", Text, primary_key=True),
)
