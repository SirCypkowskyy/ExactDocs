"""How far one agentic search may go, and the run the explorer makes within those bounds."""

from dataclasses import dataclass

from exactdocs.retrieval.constants import (
    DEFAULT_AGENT_REPEATED_CALLS,
    DEFAULT_AGENT_REQUESTS,
    DEFAULT_AGENT_TIMEOUT,
    DEFAULT_AGENT_TOKENS,
    DEFAULT_AGENT_TOOL_CALLS,
    DEFAULT_SANDBOX_MEMORY,
    DEFAULT_SANDBOX_SECONDS,
    DEFAULT_SANDBOX_SUSPENSIONS,
    MIN_AGENT_REPEATED_CALLS,
    REPEATED_CALLS_TOO_LOW,
    SANDBOX_NOT_BELOW_TIMEOUT,
)
from exactdocs.retrieval.errors import InvalidAgentBoundsError
from exactdocs.retrieval.models._search._agent._guidance import GuidanceFiles
from exactdocs.retrieval.models._search._spend import AiCaller, Budgets, ModelPrice


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentBounds:
    """How far one agentic search may go (docs/decisions/ai-retrieval/cost.md, *Cost and budgets*).

    Each limit ends the run when it is passed, and the search answers with the best mode without
    an LLM step (``agent_limit_reached``). The spend budgets (#95) apply on top of these.
    """

    max_tool_calls: int = DEFAULT_AGENT_TOOL_CALLS
    """Read-tool calls per run, ``run_code`` itself included (``UsageLimits.tool_calls_limit``);
    also Code Mode's ``max_tool_calls`` per snippet."""
    max_requests: int = DEFAULT_AGENT_REQUESTS
    """Model requests per run (``UsageLimits.request_limit``)."""
    max_tokens: int = DEFAULT_AGENT_TOKENS
    """Input and output tokens per run (``UsageLimits.total_tokens_limit``)."""
    sandbox_seconds: float = DEFAULT_SANDBOX_SECONDS
    """Monty's execution time per ``run_code`` snippet."""
    sandbox_memory: int = DEFAULT_SANDBOX_MEMORY
    """Monty's heap per snippet, in bytes."""
    sandbox_suspensions: int = DEFAULT_SANDBOX_SUSPENSIONS
    """Monty's host interactions per sandbox session."""
    timeout: float = DEFAULT_AGENT_TIMEOUT
    """Seconds the whole run may take before it falls back; a ``run_code`` snippet running then
    is stopped by its own ``sandbox_seconds`` only, so the run can last up to
    ``timeout + sandbox_seconds``. Must be more than ``sandbox_seconds``."""
    max_repeated_calls: int = DEFAULT_AGENT_REPEATED_CALLS
    """The same call (tool and arguments, ``run_code`` or a read inside it) made this many times
    in one run is a loop: the run ends (``agent_loop_detected``). At least 2."""

    def __post_init__(self) -> None:
        """Refuse a limit that is not positive, or a loop threshold of one call.

        Raises:
            InvalidAgentBoundsError: One is zero or less, or ``max_repeated_calls`` is 1.
        """
        for name in (
            "max_tool_calls",
            "max_requests",
            "max_tokens",
            "sandbox_seconds",
            "sandbox_memory",
            "sandbox_suspensions",
            "timeout",
        ):
            if getattr(self, name) <= 0:
                problem = f"{name} must be positive"
                raise InvalidAgentBoundsError(problem)
        if self.max_repeated_calls < MIN_AGENT_REPEATED_CALLS:
            raise InvalidAgentBoundsError(REPEATED_CALLS_TOO_LOW)
        if self.sandbox_seconds >= self.timeout:
            # A run can last its timeout plus the snippet running then: a snippet is stopped by
            # Monty's own limit only, never by the run's timeout.
            raise InvalidAgentBoundsError(SANDBOX_NOT_BELOW_TIMEOUT)


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentRun:
    """One agentic search as the explorer runs it: the question, its limits and who pays."""

    question: str
    """The query text: the only part of the search the model receives (no library or user)."""
    limit: int
    """How many chunks the answer may hold at most."""
    bounds: AgentBounds
    """The run's limits."""
    budgets: Budgets
    """The spend limits that apply to the library searched (``AiSpend.budgets_for``)."""
    caller: AiCaller
    """The library and the account the run counts to."""
    price: ModelPrice | None = None
    """The model's price from the price book; ``None``: the bundled price data."""
    guidance: GuidanceFiles | None = None
    """The version's instruction files, when the library's repo guidance is on (RET-08)."""
