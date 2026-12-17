"""The use cases of agentic answers: answering a question, and saying whether that can run."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.models import AgentBounds
from exactdocs.retrieval.module._inputs import Agents, CatalogReads, SearchPolicy
from exactdocs.retrieval.module._shared import Foundation
from exactdocs.retrieval.ports.driving import AnswerQuestion, GetAnswerAvailability
from exactdocs.retrieval.use_cases import (
    AnswerQuestionUseCase,
    GetAnswerAvailabilityUseCase,
    UnrecordedAgentReads,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Answers:
    """Agentic answers (#428), the ports of ``RetrievalModule`` with the same names."""

    answer_question: AnswerQuestion
    """An agent answers a question from chosen libraries, with its sources (#428)."""
    get_answer_availability: GetAnswerAvailability
    """Whether agentic answers can run now, and why not."""

    @classmethod
    def build(
        cls, *, catalog: CatalogReads, policy: SearchPolicy, agents: Agents, shared: Foundation
    ) -> Self:
        """Build the answering agent's use cases.

        Args:
            catalog: The versions and articles the agent reads.
            policy: Library roles.
            agents: The answering agent, its limits and its read log.
            shared: The providers, spend, indexes and mode rules.

        Returns:
            The use cases.
        """
        providers, rules = shared.services.providers, shared.modes.policy
        return cls(
            answer_question=AnswerQuestionUseCase(
                defaults=catalog.defaults,
                versions=catalog.searchable,
                access=policy.access,
                providers=providers,
                chunks=shared.backends.chunks,
                search=shared.backends.search,
                spend=shared.services.spend,
                answerer=agents.answerer,
                articles=catalog.version_articles,
                bounds=agents.agent_bounds or AgentBounds(),
                tracer=shared.tracer,
                reads=agents.agent_reads or UnrecordedAgentReads(),
                policy=rules,
            ),
            get_answer_availability=GetAnswerAvailabilityUseCase(
                providers=providers,
                answerer=agents.answerer,
                bounds=agents.agent_bounds or AgentBounds(),
                policy=rules,
            ),
        )
