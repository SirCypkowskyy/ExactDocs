"""The LLM writers behind the agentic modes and HyDE, their limits and their answer caches."""

from dataclasses import dataclass
from datetime import timedelta

from exactdocs.retrieval.constants._cache import DEFAULT_AGENT_CACHE_TTL_DAYS
from exactdocs.retrieval.constants._modes import HYDE_CACHE_TTL_DAYS, HYDE_TIMEOUT
from exactdocs.retrieval.kinds import AgentCacheAudience
from exactdocs.retrieval.models import AgentBounds
from exactdocs.retrieval.ports.driven import (
    AgentAnswerCache,
    AgentReads,
    Answerer,
    Explorer,
    HypotheticalAnswerCache,
    HypotheticalAnswers,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Agents:
    """The agentic explorer, the answering agent and HyDE's writer, with what they cache.

    None by default: ``agentic``, agentic answers and ``hybrid_hyde`` cannot run without them.
    """

    explorer: Explorer | None = None
    """The agent of ``agentic`` (``AgenticPipeline``); the mode cannot run without it."""
    answerer: Answerer | None = None
    """The agent of agentic answers (#428); none can run without it."""
    agent_bounds: AgentBounds | None = None
    """The agent's limits."""
    agent_reads: AgentReads | None = None
    """Records each read of the agent (the runs' trace); none by default."""
    hypotheses: HypotheticalAnswers | None = None
    """HyDE's writer of hypothetical answers; ``hybrid_hyde`` cannot run without it."""
    hyde_timeout: float = HYDE_TIMEOUT
    """Seconds a search waits for HyDE's answer."""
    hypothesis_cache: HypotheticalAnswerCache | None = None
    """Caches HyDE's answers."""
    hyde_cache_key: bytes | None = None
    """The HMAC key of HyDE's cached queries; nothing is cached without it."""
    hyde_cache_ttl: timedelta = timedelta(days=HYDE_CACHE_TTL_DAYS)
    """How long a cached HyDE answer lives; the collection job prunes older ones and those of an
    ``llm`` model no longer configured."""
    agent_answer_cache: AgentAnswerCache | None = None
    """Caches agentic answers (``AgentAnswerCaching``)."""
    agent_cache_key: bytes | None = None
    """The HMAC key of the cached questions; nothing is cached without it."""
    agent_cache_enabled: bool = False
    """Whether the agentic answer cache answers (it is opt-in)."""
    agent_cache_threshold: float | None = None
    """How similar a question must be to one answered before."""
    agent_cache_scope: AgentCacheAudience = AgentCacheAudience.LIBRARY
    """Whether callers share answers (``library``) or each keeps their own (``caller``)."""
    agent_cache_ttl: timedelta = timedelta(days=DEFAULT_AGENT_CACHE_TTL_DAYS)
    """How long a cached agentic answer lives; the nightly prune deletes older ones, and every
    answer while the cache is off."""
