"""The job that prunes HyDE's and the agent's cached answers."""

import logging
from dataclasses import dataclass, field
from datetime import timedelta

from exactdocs.retrieval.constants._cache import DEFAULT_AGENT_CACHE_TTL_DAYS
from exactdocs.retrieval.constants._modes import HYDE_CACHE_TTL_DAYS
from exactdocs.retrieval.dtos import PrunedHypothesesOut
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ModelRef
from exactdocs.retrieval.ports.driven import AgentAnswerCache, HypotheticalAnswerCache
from exactdocs.retrieval.use_cases._caches._agent_answers import AgentAnswerCaching
from exactdocs.retrieval.use_cases._caches._no_agent_answers import NoAgentAnswerCache
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PruneHypothesesUseCase:
    """Implements ``ports.driving.PruneHypotheses``.

    Deletes HyDE's answers older than ``ttl``, and those of an ``llm`` model no longer
    configured (neither the instance's nor any library's override, or its profile is gone).
    Also the agentic answer cache's (``answers``): those older than ``answers_ttl``, of an
    ``llm`` model no longer configured, or compared in another space than the configured
    embedding model's (``caching.similarity_space``); every one while the cache is off
    (``caching`` is ``None``: ``enabled = false``, or no secret key).
    """

    hypotheses: HypotheticalAnswerCache
    """HyDE's cached answers."""
    providers: AiProviders
    """Names the ``llm`` models still configured."""
    clock: Clock
    """Decides the TTL's cutoff."""
    ttl: timedelta = timedelta(days=HYDE_CACHE_TTL_DAYS)
    """How long a cached hypothetical answer is kept (``[ai.hyde] cache_ttl``)."""
    caching: AgentAnswerCaching | None = None
    """Looks up and stores agentic answers; ``None``: the cache is off."""
    answers: AgentAnswerCache = field(default_factory=NoAgentAnswerCache)
    """The agentic answers stored, pruned whether the cache is on or off."""
    answers_ttl: timedelta = timedelta(days=DEFAULT_AGENT_CACHE_TTL_DAYS)
    """How long a cached agentic answer is kept (``[ai.agentic_cache] ttl``)."""

    async def __call__(self) -> PrunedHypothesesOut:
        """Prune the caches.

        Returns:
            How many answers were deleted, of each cache.
        """
        kept = await self._llm_models(self.providers)
        now = self.clock.now()
        deleted = await self.hypotheses.prune(now - self.ttl, kept)
        if deleted:
            logger.info("pruned %d cached hypothetical answers", deleted)
        if self.caching is None:  # off: none of its answers is kept
            answers = await self.answers.prune(now, (), "")
        else:
            space = await self.caching.similarity_space()
            answers = await self.answers.prune(now - self.answers_ttl, kept, space)
        if answers:
            logger.info("pruned %d cached agentic answers", answers)
        return PrunedHypothesesOut(deleted=deleted, agentic_answers=answers)

    @staticmethod
    async def _llm_models(providers: AiProviders) -> set[str]:
        """Name the ``llm`` models a HyDE search may use now.

        Args:
            providers: The profiles, the instance's roles and the libraries' overrides.

        Returns:
            The instance's and every library override's ``<profile>:<model>`` whose profile exists.
        """
        refs = set(await providers.library_modes.llm_overrides())
        if (instance := providers.roles.explicit(ModelRole.LLM)) is not None:
            refs.add(str(instance))
        return {r for r in refs if await providers.profile(ModelRef.parse(r).profile) is not None}
