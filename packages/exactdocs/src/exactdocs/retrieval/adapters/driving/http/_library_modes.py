"""A library's retrieval mode and AI overrides."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from exactdocs.retrieval.constants import (
    MAX_MODEL_REF,
    MAX_RERANK_TOP_N,
    RERANK_TOP_N_DESCRIPTION,
)
from exactdocs.retrieval.dtos import (
    GetLibraryRetrievalQuery,
    LibraryBudgets,
    LibraryRetrievalOut,
    RequestedMode,
    SetLibraryRetrievalCommand,
)
from exactdocs.retrieval.models import (
    RepoGuidance,
    RerankWith,
    ThinkingLevel,
)
from exactdocs.retrieval.ports.driving import (
    GetLibraryRetrieval,
    SetLibraryRetrieval,
)


class LibraryRetrievalIn(BaseModel):
    """A library's retrieval mode, as the admin sets it."""

    model_config = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    mode: RequestedMode | None = None
    """The mode; it must be available with the settings below (422 `mode_unavailable` names the
    missing model role otherwise). Null: the instance's mode."""
    ai_enabled: bool = True
    """False: nothing of the library is ever sent to an AI provider; its searches are BM25."""
    llm: str | None = Field(default=None, max_length=MAX_MODEL_REF)
    """The library's own LLM, `<profile>:<model>`; null: the instance's `llm` role."""
    judge: str | None = Field(default=None, max_length=MAX_MODEL_REF)
    """The library's own judge, `<profile>:<model>`; null: the instance's (else the LLM)."""
    reranker: str | None = Field(default=None, max_length=MAX_MODEL_REF)
    """The library's own reranker, `<profile>:<model>`; null: the instance's. The embedding model
    is instance-wide only and cannot be set here.
    """
    llm_thinking: ThinkingLevel | None = None
    """How much its `llm` role's model (its own or the instance's) thinks before it answers:
    `minimal`, `low`, `medium`, `high` or `xhigh`. Thinking tokens are billed as output, and
    several providers default to a high level; HyDE and the agentic mode rarely need more than
    `low`. Null: the instance's level (`EXACTDOCS_AI__LLM__THINKING`). A level the model cannot
    take is refused (422 `thinking_unsupported`, naming the role and the model)."""
    judge_thinking: ThinkingLevel | None = None
    """The same for its `judge` role; null: the instance's (the `llm` role's when the judge is
    the LLM)."""
    rerank_top_n: int | None = Field(
        default=None, ge=1, le=MAX_RERANK_TOP_N, description=RERANK_TOP_N_DESCRIPTION
    )
    """How many candidates the reranker reorders; its schema description is
    ``RERANK_TOP_N_DESCRIPTION``."""
    rerank_with: RerankWith | None = None
    """What reranks its searches when both are configured: `cross_encoder` (the `reranker`
    role, cheaper) or `judge` (the `judge` role, an LLM that rates every candidate in one call);
    null: the instance's choice (`EXACTDOCS_AI__RERANK_WITH`, `cross_encoder` by default). The
    judge reranks only when chosen here or by the instance.
    """
    budgets: LibraryBudgets = Field(default_factory=LibraryBudgets)
    """The library's own spend limits per UTC day and month. Each may be at most the instance's
    (`budget_ceilings` of the response; 422 `budget_above_instance` otherwise); the tighter of
    the two applies. None by default.
    """
    repo_guidance: RepoGuidance = RepoGuidance.OFF
    """What the repository's `AGENTS.md` / `CLAUDE.md` do for agentic retrieval. `off` (the
    default): imports keep none. `notes`: each version keeps the root's and the selected
    folders' files, even outside the selected paths, and a folder's file reaches the agent as an
    untrusted user-channel note when it opens that folder. `trusted`: as `notes`, and the root's
    file is also part of the agent's system instructions; only for a repository whose content you
    trust as much as your own instructions. Turning it on queues a `reprocess` of the library
    (every version re-imported at its commit, so it keeps its files); the other changes apply at
    the next search.
    """


def build_library_retrieval_router(
    *, get_library_retrieval: GetLibraryRetrieval, set_library_retrieval: SetLibraryRetrieval
) -> APIRouter:
    """Build the routes of a library's retrieval mode (RET-06).

    Args:
        get_library_retrieval: Reads a library's mode.
        set_library_retrieval: Sets or clears it.

    Returns:
        The router.
    """
    router = APIRouter(tags=["retrieval"])

    @router.get("/libraries/{owner}/{repo}/retrieval", name="get_library_retrieval")
    async def get_retrieval(owner: str, repo: str) -> LibraryRetrievalOut:
        """Read the library's retrieval mode and the mode a search without `mode` runs in now.

        Args:
            owner: The library's owner.
            repo: The library's repository name.

        Returns:
            The setting, the effective mode and the modes available.
        """
        return await get_library_retrieval(GetLibraryRetrievalQuery(library=f"/{owner}/{repo}"))

    @router.put("/libraries/{owner}/{repo}/retrieval", name="set_library_retrieval")
    async def set_retrieval(owner: str, repo: str, body: LibraryRetrievalIn) -> LibraryRetrievalOut:
        """Set the library's retrieval mode and AI overrides (RET-06), replacing what it had.

        A call's `mode` still wins; the instance's mode (`EXACTDOCS_AI__MODE`) applies to
        libraries without one. A mode set here that later cannot run (a model role was removed)
        does not fail searches: they fall back with `fallback_reason` `mode_unavailable`. With
        `ai_enabled` false, nothing of the library is sent to any AI provider. A mode new to
        the library that your own account may not use is refused (403 `mode_not_allowed`); the
        mode it already has can stay. Admins only.

        Args:
            owner: The library's owner.
            repo: The library's repository name.
            body: The mode, or null to clear it.

        Returns:
            The setting, the effective mode and the modes available.
        """
        return await set_library_retrieval(
            SetLibraryRetrievalCommand(library=f"/{owner}/{repo}", **body.model_dump())
        )

    return router
