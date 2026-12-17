"""The caches of HyDE's and the agent's answers, and the job that prunes them."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.module._inputs import Agents, ModelProviders
from exactdocs.retrieval.module._shared._ai import AiServices
from exactdocs.retrieval.ports.driven import AgentAnswerCache
from exactdocs.retrieval.use_cases import (
    AgentAnswerCaching,
    NoAgentAnswerCache,
    NoHypothesisCache,
    PruneHypothesesUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class Caches:
    """The answer caches. The stores are always wired, so removals and prunes reach them."""

    answers: AgentAnswerCache
    """The agentic answer store: rows are forgotten and pruned even with the cache off."""
    caching: AgentAnswerCaching | None
    """Looks up and stores agentic answers; only with the cache on and a key."""
    prune: PruneHypothesesUseCase
    """Deletes cached answers past their TTL or of models no longer configured."""

    @classmethod
    def build(
        cls, *, agents: Agents, providers: ModelProviders, services: AiServices, clock: Clock
    ) -> Self:
        """Wire the caches, and the agentic answer cache when it is on and has a key.

        Args:
            agents: The cache stores, keys and lifetimes.
            providers: How long a question's embedding may take.
            services: The providers and the embedding runs.
            clock: The time.

        Returns:
            The caches.
        """
        # The store is always wired, so its rows are forgotten and pruned even with the cache
        # off; only looking up and storing need it on and a key.
        answers: AgentAnswerCache = agents.agent_answer_cache or NoAgentAnswerCache()
        caching = None
        if (
            agents.agent_answer_cache is not None
            and agents.agent_cache_key is not None
            and agents.agent_cache_enabled
        ):
            caching = AgentAnswerCaching(
                cache=answers,
                key=agents.agent_cache_key,
                clock=clock,
                runs=services.runs,
                threshold=agents.agent_cache_threshold,
                audience=agents.agent_cache_scope,
                timeout=providers.query_embedding_timeout,
            )
        prune = PruneHypothesesUseCase(
            hypotheses=agents.hypothesis_cache or NoHypothesisCache(),
            providers=services.providers,
            clock=clock,
            ttl=agents.hyde_cache_ttl,
            caching=caching,
            answers=answers,
            answers_ttl=agents.agent_cache_ttl,
        )
        return cls(answers=answers, caching=caching, prune=prune)
