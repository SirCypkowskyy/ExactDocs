"""What the answering agent (#428) returns: its answer, its citations and what it used."""

from dataclasses import dataclass, field

from exactdocs.retrieval.models._search._modes import FallbackReason


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerCitation:
    """A source the answering agent cites (#428), as it wrote it: untrusted until checked."""

    library: str
    """The library, as the model wrote it; checked against the question's scope."""
    chunk_id: str
    """The chunk ID, as the model wrote it; checked against that library's version."""
    quote: str | None
    """A passage it says it copied from the chunk; kept only when the chunk holds it verbatim."""
    reason: str
    """Why the chunk is a source, in its words."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerUsage:
    """What one agentic answer used: model requests, tokens and tool calls."""

    requests: int = 0
    """Model requests made."""
    input_tokens: int = 0
    """Tokens sent, as the provider reported them."""
    output_tokens: int = 0
    """Tokens received, as the provider reported them."""
    tool_calls: int = 0
    """Tool calls made: ``run_code`` and every read inside it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerDraft:
    """What the answering agent returned: its answer and citations, or why its run stopped."""

    answer: str = ""
    """Its Markdown answer, model output; empty when the run stopped."""
    citations: tuple[AnswerCitation, ...] = ()
    """The sources it cites, best first, less those its output guardrail rejected."""
    usage: AnswerUsage = field(default_factory=AnswerUsage)
    """What the run used, also when it stopped."""
    stopped: FallbackReason | None = None
    """Why the run ended without an answer (``agent_limit_reached``, ``llm_budget_reached``,
    ``agent_loop_detected``, ``agent_failed``); ``None`` when it answered."""
    rejected: int = 0
    """How many citations the output guardrail rejected (outside the scope, or made up)."""
