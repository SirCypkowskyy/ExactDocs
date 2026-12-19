"""Who may do what with a library, and how its searches run: modes, rules and ranking."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.models import (
    ModeRule,
    RerankLimits,
    RerankWith,
    RetrievalMode,
)
from exactdocs.retrieval.module._inputs._open_access import OpenAccess
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    CandidateJudge,
    LibraryModes,
    ModeSettings,
    RetrievalPipeline,
    Searchers,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchPolicy:
    """The rules a search follows: the library's roles, the mode it may run, and its ranking."""

    library_modes: LibraryModes
    """Each library's retrieval mode and AI overrides."""
    access: AccessPolicy = field(default_factory=OpenAccess)
    """Library roles: what the caller may do with a library; everything by default."""
    instance_mode: RetrievalMode | None = None
    """The instance's retrieval mode; the best one configured without it."""
    mode_settings: ModeSettings | None = None
    """The stored mode rules and the accounts' own modes (#731); none without it."""
    searchers: Searchers | None = None
    """Who is searching, for the mode rules; without it no rule limits anyone."""
    mode_rules: Sequence[ModeRule] = ()
    """The configuration file's mode rules (``[ai.mode_rules]``), read-only."""
    pipelines: Mapping[RetrievalMode, RetrievalPipeline] | None = None
    """Retrieval modes beside ``bm25``; an entry replaces the built-in pipeline of its mode
    (tests)."""
    rerank_limits: RerankLimits | None = None
    """The instance's reranker top N and timeouts; the defaults without it."""
    rerank_with: RerankWith = RerankWith.CROSS_ENCODER
    """What reranks libraries without their own choice when both are configured."""
    judge: CandidateJudge | None = None
    """Rates candidates with the ``judge`` role; the LLM judge never reranks without it."""
    query_docs_token_budget: int | None = None
    """Size budget of a ``query-docs`` answer and of ``search_docs``' text, in estimated tokens;
    ``None``: 1,000 when a reranker reordered the chunks, else 3,000."""
