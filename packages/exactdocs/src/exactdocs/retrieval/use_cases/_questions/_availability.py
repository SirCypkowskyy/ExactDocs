"""Whether answers can run now, and the agent's tool-call limit."""

from dataclasses import dataclass, field

from exactdocs.retrieval.dtos import AnswerAvailabilityOut
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import AgentBounds
from exactdocs.retrieval.ports.driven import Answerer
from exactdocs.retrieval.use_cases._modes import ModePolicy
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._questions._checks import may_use_agent


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAnswerAvailabilityUseCase:
    """Implements ``ports.driving.GetAnswerAvailability``."""

    providers: AiProviders
    """The instance's roles and profiles."""
    answerer: Answerer | None = None
    """Runs the agent; without it no answer can run."""
    bounds: AgentBounds = field(default_factory=AgentBounds)
    """The run's limits."""
    policy: ModePolicy = field(default_factory=ModePolicy)
    """The mode rules: an answer is an agentic search, so it needs the ``agentic`` mode."""

    async def __call__(self) -> AnswerAvailabilityOut:
        """Say whether the instance's ``llm`` role resolves and the caller may use the agent.

        Returns:
            Whether answers can run, why not, and the tool-call limit.
        """
        reason = None
        if self.answerer is None:
            reason = "this build cannot run the agent"
        elif await self.providers.profile_for(ModelRole.LLM, None) is None:
            reason = "no llm role is configured"
        elif not may_use_agent(await self.policy.allowed()):
            reason = "the agentic mode is not allowed for your account"
        return AnswerAvailabilityOut(
            available=reason is None, reason=reason, max_tool_calls=self.bounds.max_tool_calls
        )
