"""What a run reports: each tool call as it is made, and what the run used."""

from collections.abc import Callable, Mapping

from pydantic_ai.usage import RunUsage

from exactdocs.retrieval.models import AnswerUsage
from exactdocs.retrieval.ports.driven import AnswerProgress


def call_listener(progress: AnswerProgress | None, limit: int) -> Callable[[int], None] | None:
    """Pass each call count of a run on to a progress stream.

    Args:
        progress: Hears each tool call, if anyone listens.
        limit: The most calls the run may make.

    Returns:
        What the run calls with the number of calls made so far; ``None`` without a listener.
    """
    if progress is None:
        return None

    def heard(made: int) -> None:
        """Pass a call count on.

        Args:
            made: Calls made so far.
        """
        progress.tool_call(made, limit)

    return heard


def run_usage(usage: RunUsage, calls: Mapping[str, int]) -> AnswerUsage:
    """Read what a run used.

    Args:
        usage: The run's usage, as pydantic-ai counted it (also when it stopped).
        calls: How often the run made each tool call.

    Returns:
        The usage.
    """
    return AnswerUsage(
        requests=usage.requests,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        tool_calls=sum(calls.values()),
    )
