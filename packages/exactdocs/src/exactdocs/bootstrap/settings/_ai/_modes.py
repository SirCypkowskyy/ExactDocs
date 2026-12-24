"""The retrieval modes' settings: the agent's limits, HyDE, mode rules and the answer cache."""

from datetime import timedelta
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from exactdocs.retrieval.constants import (
    DEFAULT_AGENT_CACHE_TTL_DAYS,
    DEFAULT_AGENT_REPEATED_CALLS,
    DEFAULT_AGENT_REQUESTS,
    DEFAULT_AGENT_TIMEOUT,
    DEFAULT_AGENT_TOKENS,
    DEFAULT_AGENT_TOOL_CALLS,
    DEFAULT_SANDBOX_MEMORY,
    DEFAULT_SANDBOX_SECONDS,
    DEFAULT_SANDBOX_SUSPENSIONS,
    HYDE_CACHE_TTL_DAYS,
    MAX_AGENT_REPEATED_CALLS,
    MAX_AGENT_REQUESTS,
    MAX_AGENT_TIMEOUT,
    MAX_AGENT_TOKENS,
    MAX_AGENT_TOOL_CALLS,
    MAX_SANDBOX_MEMORY,
    MAX_SANDBOX_SECONDS,
    MAX_SANDBOX_SUSPENSIONS,
    MIN_AGENT_REPEATED_CALLS,
    SANDBOX_NOT_BELOW_TIMEOUT,
)
from exactdocs.retrieval.kinds import AgentCacheAudience, ModeRuleKind
from exactdocs.retrieval.models import ModeRule, RetrievalMode


class AgenticSettings(BaseModel):
    """The agentic mode's limits per search (``EXACTDOCS_AI__AGENTIC__*``, ``[ai.agentic]``).

    Passing any of them ends the agent's run, and the search answers with the best mode without an
    LLM step (`fallback_reason` `agent_limit_reached`; `agent_loop_detected` for a repeated
    call). Spend budgets apply on top of them.
    """

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    max_tool_calls: int = Field(default=DEFAULT_AGENT_TOOL_CALLS, ge=1, le=MAX_AGENT_TOOL_CALLS)
    """Read-tool calls per search, `run_code` itself included."""
    max_requests: int = Field(default=DEFAULT_AGENT_REQUESTS, ge=1, le=MAX_AGENT_REQUESTS)
    """Model requests per search."""
    max_tokens: int = Field(default=DEFAULT_AGENT_TOKENS, ge=1, le=MAX_AGENT_TOKENS)
    """Input and output tokens per search."""
    sandbox_seconds: float = Field(default=DEFAULT_SANDBOX_SECONDS, gt=0, le=MAX_SANDBOX_SECONDS)
    """Execution time of each `run_code` snippet in the Monty sandbox (waiting for a tool does not
    count); less than `timeout`."""
    sandbox_memory: int = Field(default=DEFAULT_SANDBOX_MEMORY, ge=1, le=MAX_SANDBOX_MEMORY)
    """Heap of each snippet, in bytes."""
    sandbox_suspensions: int = Field(
        default=DEFAULT_SANDBOX_SUSPENSIONS, ge=1, le=MAX_SANDBOX_SUSPENSIONS
    )
    """Host interactions (tool calls, name lookups) of the sandbox per search."""
    timeout: float = Field(default=DEFAULT_AGENT_TIMEOUT, gt=0, le=MAX_AGENT_TIMEOUT)
    """Seconds one agentic search may take, model calls included, before it falls back. A snippet
    running then stops at its own `sandbox_seconds`, so a search can last up to `timeout` plus
    `sandbox_seconds`."""
    max_repeated_calls: int = Field(
        default=DEFAULT_AGENT_REPEATED_CALLS,
        ge=MIN_AGENT_REPEATED_CALLS,
        le=MAX_AGENT_REPEATED_CALLS,
    )
    """The agent making the same call (tool and arguments) this many times in one search is
    looping: the run ends and the search falls back with `agent_loop_detected`."""

    @model_validator(mode="after")
    def _snippet_shorter_than_run(self) -> Self:
        """Refuse a snippet time as long as the whole run's.

        Returns:
            The settings.

        Raises:
            ValueError: `sandbox_seconds` is not less than `timeout`.
        """
        if self.sandbox_seconds >= self.timeout:
            raise ValueError(SANDBOX_NOT_BELOW_TIMEOUT)
        return self


class HydeSettings(BaseModel):
    """HyDE (``EXACTDOCS_AI__HYDE__<FIELD>`` or ``[ai.hyde]``, #94)."""

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True)

    cache_ttl: timedelta = Field(default=timedelta(days=HYDE_CACHE_TTL_DAYS), gt=timedelta(0))
    """`EXACTDOCS_AI__HYDE__CACHE_TTL`: how long a cached hypothetical answer is kept (seconds or
    an ISO 8601 duration such as `P30D`); the collection job deletes older ones, and those of an
    `llm` model no longer configured."""


class ModeRuleSettings(BaseModel):
    """Which retrieval modes accounts may use (``[ai.mode_rules]``, #731).

    An account that no rule matches may use every mode. One that rules match may use what its
    role's rule and its groups' rules list, together, and always `bm25`. Rules set here show
    read-only in the UI and over REST, and win over a stored rule for the same role or group.
    """

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    roles: dict[Literal["admin", "user"], list[RetrievalMode]] = Field(default_factory=dict)
    """`[ai.mode_rules.roles]` (or `EXACTDOCS_AI__MODE_RULES__ROLES` as JSON): the modes each
    account role may use, e.g. `user = ["bm25", "hybrid"]`. An operator (`admin`) is limited only
    by a rule for `admin` or for one of its groups."""
    groups: dict[str, list[RetrievalMode]] = Field(default_factory=dict)
    """`[ai.mode_rules.groups]` (or `EXACTDOCS_AI__MODE_RULES__GROUPS` as JSON): the modes the
    members of each group may use, e.g. `contractors = ["bm25"]`. A group is named as ExactDocs
    stores it, with the provider's `group_prefix`, as on a library's sharing page."""

    @field_validator("roles", "groups")
    @classmethod
    def _some_mode(cls, value: dict[str, list[RetrievalMode]]) -> dict[str, list[RetrievalMode]]:
        """Refuse a rule that names nobody or lists no mode.

        Args:
            value: The modes by role or group.

        Returns:
            The value unchanged.

        Raises:
            ValueError: A name is blank or padded, or its list is empty.
        """
        for name, modes in value.items():
            if not name or name != name.strip():
                msg = "a mode rule names a role or a group, not blank or padded"
                raise ValueError(msg)
            if not modes:
                msg = f"the mode rule of {name!r} lists no mode; bm25 alone is the least"
                raise ValueError(msg)
        return value

    def rules(self) -> tuple[ModeRule, ...]:
        """Turn the section into read-only mode rules.

        Returns:
            One rule per role, then one per group, each sorted by name.
        """
        return tuple(
            ModeRule(kind=kind, subject=name, modes=frozenset(modes), configured=True)
            for kind, named in ((ModeRuleKind.ROLE, self.roles), (ModeRuleKind.GROUP, self.groups))
            for name, modes in sorted(named.items())
        )


class AgenticCacheSettings(BaseModel):
    """The agentic answer cache (``EXACTDOCS_AI__AGENTIC_CACHE__<FIELD>``, ``[ai.agentic_cache]``).

    A question similar enough to one answered agentically before, for the same version (manifest),
    tag filter, `llm` model and agentic limits, is answered from the earlier answer (`cache_hit`),
    re-checked against the version and the filter. Questions are compared with the embedding
    model when one is configured (hybrid: embeddings and words), else by their words (#100).
    """

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    enabled: bool = False
    """`EXACTDOCS_AI__AGENTIC_CACHE__ENABLED`: `true` turns the cache on. It is opt-in, with an
    embedding model too: it trades exactness for cost, and serves only near-verbatim re-asks.
    While it is off, the nightly upkeep deletes every cached answer."""
    threshold: float | None = Field(default=None, gt=0, le=1)
    """`EXACTDOCS_AI__AGENTIC_CACHE__THRESHOLD`: how similar (0 to 1) a question must be to a cached
    one asked again: the same content words in the same order and the same guards, or it never
    matches. With an embedding model the two questions' cosine must also reach it, as a
    confirmation; with words alone a re-ask scores 1. Unset: 0.8 with an embedding model, 0.9
    with words alone."""
    scope: AgentCacheAudience = AgentCacheAudience.LIBRARY
    """`EXACTDOCS_AI__AGENTIC_CACHE__SCOPE`: `library`, every caller of a library's version shares
    the cached answers (one caller's answer, the model's justifications included, can be served to
    another); `caller`, each caller is answered from their own questions only."""
    ttl: timedelta = Field(default=timedelta(days=DEFAULT_AGENT_CACHE_TTL_DAYS), gt=timedelta(0))
    """`EXACTDOCS_AI__AGENTIC_CACHE__TTL`: how long a cached answer is kept (seconds or an ISO 8601
    duration such as `P7D`); the nightly upkeep deletes older ones."""
