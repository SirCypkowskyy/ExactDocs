"""The AI model roles: embedding, reranker, ``llm`` and ``judge``."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from exactdocs.retrieval.constants import (
    DEFAULT_EMBEDDING_BATCH,
    DEFAULT_JUDGE_TIMEOUT,
    DEFAULT_RERANK_TOP_N,
    MAX_EMBEDDING_BATCH,
    MAX_EMBEDDING_DIMENSIONS,
    MAX_JUDGE_TIMEOUT,
    MAX_RERANK_TIMEOUT,
    MAX_RERANK_TOP_N,
)
from exactdocs.retrieval.models import ThinkingLevel


class RoleSettings(BaseModel):
    """One model role: ``EXACTDOCS_AI__<ROLE>__MODEL`` or ``[ai.<role>]``.

    Fields a later issue reads are accepted and kept for it; nothing reads them yet.
    """

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="allow")

    model: str | None = None
    """`<profile>:<model>`, e.g. `corp:gpt-4.1-mini`."""


class ChatRoleSettings(RoleSettings):
    """A chat role, ``llm`` or ``judge``: its model and its thinking level (#421)."""

    thinking: ThinkingLevel | None = None
    """`EXACTDOCS_AI__LLM__THINKING`, `EXACTDOCS_AI__JUDGE__THINKING`: how much the model thinks
    before it answers: `minimal`, `low`, `medium`, `high` or `xhigh`, sent as the provider's own
    setting (Google's thinking level or budget, Claude's effort or budget, OpenAI's
    `reasoning_effort`). Thinking tokens are billed as output and several providers default to
    a high level; HyDE, the judge and the agentic mode rarely need more than `low`. Unset: the
    provider's default (a judge that is the LLM thinks as the LLM does). A model that cannot take
    a level gets none, with a warning at start. Set here, it cannot be changed over the REST
    API."""

    @field_validator("thinking", mode="before")
    @classmethod
    def _thinking_any_case(cls, value: object) -> object:
        """Read the level in any letter case; blank counts as unset.

        Args:
            value: The raw setting.

        Returns:
            The level in lower case, or ``None``.
        """
        if isinstance(value, str):
            return value.strip().lower() or None
        return value


class RerankerSettings(RoleSettings):
    """The reranker role: ``EXACTDOCS_AI__RERANKER__<FIELD>`` or ``[ai.reranker]`` (RET-02)."""

    top_n: int = Field(default=DEFAULT_RERANK_TOP_N, ge=1, le=MAX_RERANK_TOP_N)
    """`EXACTDOCS_AI__RERANKER__TOP_N`: how many of a search's best candidates are reranked (a
    library may set its own)."""
    timeout: float | None = Field(default=None, gt=0, le=MAX_RERANK_TIMEOUT)
    """`EXACTDOCS_AI__RERANKER__TIMEOUT`: seconds a search gives the reranker, to be built and to
    answer (reading the candidates' text is not counted). Unset: 2 s, or 5 s when the search's
    reranker runs on a `local` profile, the instance's or a library's own (a CPU is slower); after
    that, or on any reranker error, results keep their order (no `rerank` step,
    `fallback_reason` `reranker_timeout` or `reranker_failed`)."""


class JudgeSettings(ChatRoleSettings):
    """The judge role: ``EXACTDOCS_AI__JUDGE__<FIELD>`` or ``[ai.judge]`` (#96)."""

    timeout: float = Field(default=DEFAULT_JUDGE_TIMEOUT, gt=0, le=MAX_JUDGE_TIMEOUT)
    """`EXACTDOCS_AI__JUDGE__TIMEOUT`: seconds a search gives the judge, to be built and to rate
    every candidate in its one call (10 s by default); after that, or on any error or refused
    ratings, results keep their order (no `judge` step, `fallback_reason` `reranker_timeout` or
    `reranker_failed`)."""


class EmbeddingRoleSettings(RoleSettings):
    """The embedding role (``EXACTDOCS_AI__EMBEDDING__...`` or ``[ai.embedding]``)."""

    dimensions: int | None = Field(default=None, ge=1, le=MAX_EMBEDDING_DIMENSIONS)
    """`EXACTDOCS_AI__EMBEDDING__DIMENSIONS`: ask the model for vectors of this size (models that
    can shorten theirs, such as OpenAI's `text-embedding-3-*`). Unset: the model's own size, asked
    once with a fixed text. A change makes a new embedding space: every version is embedded again.
    """
    batch_size: int = Field(default=DEFAULT_EMBEDDING_BATCH, ge=1, le=MAX_EMBEDDING_BATCH)
    """`EXACTDOCS_AI__EMBEDDING__BATCH_SIZE`: chunks per embedding call, and per durable step of a
    version's background `embed` job."""
