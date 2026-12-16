"""Errors raised by AI providers, spending limits and agentic retrieval."""

from datetime import datetime

from exactdocs.retrieval.errors._quoting import data
from exactdocs_kernel import DomainError, ForbiddenError, ValidationError


class EmbeddingFailedError(DomainError):
    """The embedding model did not answer as expected; the embedding job stops and can be rerun."""

    code = "embedding_failed"

    def __init__(self, model: str, reason: str, *, transient: bool = False) -> None:
        """Name the model and what went wrong.

        Args:
            model: ``<profile>:<model>``.
            reason: A short reason (an error type and its HTTP status), never a key.
            transient: The provider may answer if asked again later (a timeout, a 429 or a
                5xx); the job retries the batch a few times before it fails.
        """
        super().__init__(f"embedding with {data(model)} failed: {data(reason)}")
        self.model = model
        self.transient = transient


class LlmFailedError(DomainError):
    """The LLM did not answer as expected (an error, a refusal, an empty answer).

    Never fails a search: HyDE answers with plain hybrid search (``llm_unavailable``).
    """

    code = "llm_failed"

    def __init__(self, model: str, reason: str) -> None:
        """Name the model and what went wrong.

        Args:
            model: ``<profile>:<model>``.
            reason: A short reason (an error type), never a key, a prompt or an answer.
        """
        super().__init__(f"the LLM {data(model)} failed: {data(reason)}")
        self.model = model
        self.reason = reason


class LlmBudgetReachedError(DomainError):
    """A budget refused the LLM step while it ran (the harness ``SpendLimits``).

    Never fails a search: HyDE answers with plain hybrid search (``llm_budget_reached``).
    """

    code = "llm_budget_reached"

    def __init__(self, model: str) -> None:
        """Name the model whose step was refused.

        Args:
            model: ``<profile>:<model>``.
        """
        super().__init__(f"a budget stopped the LLM {data(model)}")
        self.model = model


class HypothesisCacheError(DomainError):
    """HyDE's cache could not be read or written; never fails a search (a miss, or no entry)."""

    code = "hypothesis_cache_failed"

    def __init__(self, reason: str) -> None:
        """Say what went wrong.

        Args:
            reason: The error's class name, never its message (it may hold the stored text).
        """
        super().__init__(f"the HyDE cache failed: {data(reason)}")


class AgentCacheError(DomainError):
    """The agentic answer cache could not be read or written; never fails a search."""

    code = "agent_cache_failed"

    def __init__(self, reason: str) -> None:
        """Say what went wrong.

        Args:
            reason: The error's class name, never its message (it may hold stored text).
        """
        super().__init__(f"the agentic answer cache failed: {data(reason)}")


class AiBudgetReachedError(DomainError):
    """A spend limit is used up: nothing more is sent to a provider until its window resets."""

    code = "ai_budget_reached"

    def __init__(self, what: str, resets_at: datetime) -> None:
        """Say which budget stopped the call and when it resets.

        Args:
            what: The budget, e.g. ``the embedding budget``.
            resets_at: When its window (a UTC day or month) ends.
        """
        super().__init__(f"{what} is used up until {resets_at.isoformat()}")
        self.resets_at = resets_at


class UnknownSpendKeyError(ValidationError):
    """A spend key is not in the ledger's format, so it cannot be told which row it counts to."""

    def __init__(self, key: str) -> None:
        """Name the key.

        Args:
            key: The key as it was handed over.
        """
        super().__init__(f"not a spend ledger key: {data(key)}")


class InvalidSpendHistoryError(ValidationError):
    """A spend history that cannot be shown as asked.

    A scope ID that does not fit its kind, a range that ends before it starts, or one longer
    than the most windows a history shows.
    """

    code = "invalid_spend_history"

    def __init__(self, reason: str) -> None:
        """Say what is wrong with it.

        Args:
            reason: A text naming the problem (no caller input but dates and counts).
        """
        super().__init__(f"invalid spend history: {reason}")


class InvalidBudgetError(ValidationError):
    """A spend limit or rate limit that cannot be enforced as written."""

    def __init__(self, reason: str) -> None:
        """Say what is wrong with it.

        Args:
            reason: A fixed text naming the problem.
        """
        super().__init__(f"invalid AI budget: {reason}")


class LibraryBudgetAboveInstanceError(ValidationError):
    """A library's own budget is higher than what the instance allows a library to spend."""

    code = "budget_above_instance"

    def __init__(self, what: str, ceiling: str) -> None:
        """Say which ceiling the budget goes over.

        Args:
            what: The budget, e.g. ``daily_usd``.
            ceiling: The instance's ceiling for it, as text.
        """
        super().__init__(f"the library's {what} may be at most the instance's {ceiling}")


class RerankerError(DomainError):
    """A reranker call failed: the endpoint answered with an error, or with something unusable.

    Searches never fail with it: they keep the order their mode found (``reranker_failed``).
    The message names the failure, never a key, the query or a document.
    """

    code = "reranker_failed"

    def __init__(self, reason: str) -> None:
        """Say what went wrong.

        Args:
            reason: A fixed text, or an HTTP status; nothing from the request.
        """
        super().__init__(f"reranker failed: {reason}")


class AgentStoppedError(DomainError):
    """The agentic explorer ended without an answer: a cheaper mode answers instead.

    Searches never fail with it: ``reason`` is the ``fallback_reason`` the result shows
    (``agent_limit_reached``, ``agent_failed``, ``llm_budget_reached``). The message names the
    kind of stop, never the query, a prompt or what the agent read.
    """

    code = "agent_stopped"

    def __init__(self, reason: str, detail: str) -> None:
        """Say why the run ended.

        Args:
            reason: The ``FallbackReason`` value the search shows.
            detail: A fixed text or an exception's class name; nothing from the run.
        """
        super().__init__(f"the agentic search stopped ({reason}): {data(detail)}")
        self.reason = reason
        self.detail = detail


class InvalidAgentBoundsError(ValidationError):
    """A limit of the agentic explorer that cannot be enforced as written."""

    def __init__(self, problem: str) -> None:
        """Say what is wrong.

        Args:
            problem: A fixed text naming the limit and the rule it breaks.
        """
        super().__init__(f"invalid agentic limit: {problem}")


class InvalidJudgmentError(DomainError):
    """The judge's ratings are not exactly one bounded score per candidate it was given.

    Searches never fail with it: they keep the order their mode found (``reranker_failed``).
    The message names the fault only, never an ID or any text from the answer, which may carry
    what a candidate injected.
    """

    code = "judge_invalid_output"

    def __init__(self, fault: str) -> None:
        """Say what is wrong with the ratings.

        Args:
            fault: A fixed text from the validator.
        """
        super().__init__(f"the judge's ratings were refused: {fault}")
        self.fault = fault


class LibraryAccessDeniedError(ForbiddenError):
    """The caller's role on the library is too low for what they asked."""

    def __init__(self, library_id: str, needed: str) -> None:
        """Name the library and the role it takes.

        Args:
            library_id: The library asked about.
            needed: The lowest library role that may do it.
        """
        super().__init__(f"library {library_id!r}: this needs the {needed} role")
        self.library_id = library_id


for _error in (
    EmbeddingFailedError,
    LlmFailedError,
    LlmBudgetReachedError,
    HypothesisCacheError,
    AgentCacheError,
    AiBudgetReachedError,
    UnknownSpendKeyError,
    InvalidSpendHistoryError,
    InvalidBudgetError,
    LibraryBudgetAboveInstanceError,
    RerankerError,
    AgentStoppedError,
    InvalidAgentBoundsError,
    InvalidJudgmentError,
    LibraryAccessDeniedError,
):
    _error.__module__ = "exactdocs.retrieval.errors"
