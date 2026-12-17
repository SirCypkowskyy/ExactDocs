"""Search tracing and answer progress callbacks."""

from typing import Protocol


class SearchSpan(Protocol):
    """An open search span: it can still learn which mode really answered."""

    def answered_by(self, mode: str) -> None:
        """Record the mode that answered, when a pipeline fell back to a cheaper one.

        Args:
            mode: The mode in the result (``retrieval.mode``).
        """
        ...


class AnswerProgress(Protocol):
    """Hears how far an agentic answer has got (#428), for a progress stream."""

    def tool_call(self, made: int, limit: int) -> None:
        """Hear that the agent made another tool call.

        Args:
            made: Tool calls made so far, ``run_code`` and the reads inside it.
            limit: The most it may make (``max_tool_calls``).
        """
        ...
