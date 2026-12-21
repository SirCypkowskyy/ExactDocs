"""A library's retrieval setting: its mode, its own models and budgets, read and set."""

from pydantic import ConfigDict, Field, field_validator

from exactdocs.retrieval.constants._ai import MAX_MODEL_REF
from exactdocs.retrieval.constants._modes import MAX_RERANK_TOP_N
from exactdocs.retrieval.constants._queries import RERANK_TOP_N_DESCRIPTION
from exactdocs.retrieval.dtos._base import Dto, RequestedMode
from exactdocs.retrieval.dtos._settings._budgets import LibraryBudgets
from exactdocs.retrieval.dtos._settings._modes import ModeStatusOut
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    FallbackReason,
    RepoGuidance,
    RerankWith,
    RetrievalMode,
    ThinkingLevel,
)
from exactdocs_kernel import LIBRARY_ID_PATTERN, MAX_NAME


class GetLibraryRetrievalQuery(Dto):
    """Which library's retrieval setting to read."""

    library: str = Field(pattern=LIBRARY_ID_PATTERN, max_length=MAX_NAME)
    """`/owner/repo`, any letter case."""


class SetLibraryRetrievalCommand(Dto):
    """Set (or clear, with no ``mode``) the retrieval mode a library's searches use by default."""

    library: str = Field(pattern=LIBRARY_ID_PATTERN, max_length=MAX_NAME)
    """`/owner/repo`, any letter case."""
    mode: RequestedMode | None = None
    """The retrieval mode; it must be available now. Empty: use the instance's mode."""

    ai_enabled: bool = True
    """False: nothing of the library is ever sent to an AI provider, and its searches are BM25."""
    llm: str | None = Field(default=None, max_length=MAX_MODEL_REF)
    """The library's own LLM, `<profile>:<model>`; empty: the instance's `llm` role."""
    judge: str | None = Field(default=None, max_length=MAX_MODEL_REF)
    """The library's own judge, `<profile>:<model>`; empty: the instance's (else the LLM)."""
    reranker: str | None = Field(default=None, max_length=MAX_MODEL_REF)
    """The library's own reranker, `<profile>:<model>`; empty: the instance's `reranker` role."""
    llm_thinking: ThinkingLevel | None = None
    """The library's own thinking level for its `llm` role (its own LLM or the instance's):
    `minimal`, `low`, `medium`, `high` or `xhigh`; empty: the instance's
    (`EXACTDOCS_AI__LLM__THINKING`). Thinking tokens are billed as output; a level the model
    cannot take is refused (422 `thinking_unsupported`)."""
    judge_thinking: ThinkingLevel | None = None
    """The library's own thinking level for its `judge` role, as `llm_thinking`; empty: the
    instance's (the `llm` role's when the judge is the LLM)."""
    rerank_top_n: int | None = Field(
        default=None, ge=1, le=MAX_RERANK_TOP_N, description=RERANK_TOP_N_DESCRIPTION
    )
    """How many candidates the reranker reorders; its schema description is
    ``RERANK_TOP_N_DESCRIPTION``."""
    rerank_with: RerankWith | None = None
    """What reranks its searches: `cross_encoder` (the `reranker` role) or `judge` (the `judge`
    role, an LLM); empty: the instance's choice (`EXACTDOCS_AI__RERANK_WITH`)."""
    budgets: LibraryBudgets = Field(default_factory=LibraryBudgets)
    """The library's own spend limits, no higher than the instance's; none by default."""
    repo_guidance: RepoGuidance = RepoGuidance.OFF
    """What the repository's `AGENTS.md` / `CLAUDE.md` do for agentic retrieval: `off`, `notes`
    (user-channel notes) or `trusted` (the root's file also becomes system instructions)."""

    @field_validator("mode", "llm", "judge", "reranker", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        """Treat a blank mode or model as none.

        Args:
            value: The raw mode or model.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value


class LibraryRetrievalOut(Dto):
    """A library's retrieval setting and the mode its searches use now when a call names none."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    library: str
    """`/owner/repo` as the catalog spells it."""
    mode: RetrievalMode | None
    """The library's own setting; null: the instance's mode applies."""
    instance_mode: RetrievalMode | None
    """The instance's setting (`EXACTDOCS_AI__MODE`); null: the best mode configured."""
    effective_mode: RetrievalMode
    """The mode a search without `mode` runs in now."""
    fallback_reason: FallbackReason | None = Field(default=None)
    """Set when a setting cannot run now and was skipped: a role it needs is not configured
    (`mode_unavailable`), or the vector store cannot be loaded (`vector_store_unavailable`)."""
    available_modes: list[RetrievalMode]
    """The modes a call or a setting may name now."""
    modes: list[ModeStatusOut] = Field(default_factory=list)
    """Every mode: whether it can run for this library now (and which model role it lacks), and
    whether the calling account may use it (#731)."""
    configured_roles: list[ModelRole]
    """The model roles this library's searches may use now (none with AI off)."""
    ai_enabled: bool = True
    """False: nothing of the library is sent to an AI provider; its searches are BM25."""
    llm: str | None = None
    """The library's own LLM (`<profile>:<model>`); null: the instance's."""
    judge: str | None = None
    """The library's own judge (`<profile>:<model>`); null: the instance's, else the LLM."""
    reranker: str | None = None
    """The library's own reranker (`<profile>:<model>`); null: the instance's."""
    llm_thinking: ThinkingLevel | None = None
    """The library's own thinking level for the `llm` role; null: the instance's."""
    judge_thinking: ThinkingLevel | None = None
    """The library's own thinking level for the `judge` role; null: the instance's."""
    rerank_top_n: int | None = None
    """How many of its best candidates the reranker reorders; null: the instance's."""
    effective_rerank_top_n: int
    """How many candidates its searches rerank now: its own number, else the instance's."""
    rerank_with: RerankWith | None = None
    """The library's own choice of reranker; null: the instance's."""
    instance_rerank_with: RerankWith = RerankWith.CROSS_ENCODER
    """The instance's choice (`EXACTDOCS_AI__RERANK_WITH`)."""
    effective_reranker: RerankWith | None = None
    """What reranks its searches now: `cross_encoder`, `judge` (only when chosen and its role is
    configured), or null when nothing does."""
    budgets: LibraryBudgets = Field(default_factory=LibraryBudgets)
    """The library's own spend limits; the tighter of these and the instance's applies."""
    budget_ceilings: LibraryBudgets = Field(default_factory=LibraryBudgets)
    """The most each of the library's own limits may be (the instance's limits); null: any."""
    repo_guidance: RepoGuidance = RepoGuidance.OFF
    """What the repository's `AGENTS.md` / `CLAUDE.md` do for agentic retrieval: `off` (kept by
    no import), `notes` (each version keeps them; a folder's file reaches the agent as a
    user-channel note when it opens the folder) or `trusted` (also the root's file as system
    instructions). Turning it on re-imports the library's versions (a `reprocess` job) so they
    keep their files; the other changes apply at the next search."""


class ForgetLibraryCommand(Dto):
    """A library was removed: drop what retrieval stores for it (its mode and AI overrides)."""

    library: str = Field(pattern=LIBRARY_ID_PATTERN, max_length=MAX_NAME)
    """`/owner/repo`, any letter case."""
