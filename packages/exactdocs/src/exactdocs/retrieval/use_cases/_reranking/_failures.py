"""What a reranker that fails leaves: an error of its kind only, and the mode's own order."""

from collections.abc import Sequence
from dataclasses import replace

from exactdocs.retrieval.errors import RerankerError
from exactdocs.retrieval.models import FallbackReason, PipelineAnswer
from exactdocs.retrieval.ports.driven import Reranker


async def called(reranker: Reranker, query: str, texts: Sequence[str]) -> Sequence[float]:
    """Call the reranker; whatever it raises becomes a ``RerankerError``.

    An adapter should raise only ``RerankerError``, but an HTTP client closed under a call (its
    profile was edited or deleted meanwhile) raises ``RuntimeError``, and a ``TaskGroup`` wraps
    errors in an ``ExceptionGroup``: none of it may fail the search. Cancellation (the timeout)
    is not an ``Exception`` and passes through.

    Args:
        reranker: The library's reranker.
        query: The query text.
        texts: The candidates' text.

    Returns:
        Its scores.

    Raises:
        RerankerError: The call failed, however; its text names only the kind of failure.
    """
    try:
        return await reranker.rerank(query, texts)
    except RerankerError:
        raise
    except Exception as error:  # a reranker problem never fails a search; re-raised as ours
        reason = f"it failed ({error_kind(error)})"
        raise RerankerError(reason) from error


def error_kind(error: Exception) -> str:
    """Name what went wrong without its text: the class, or the first one an exception group holds.

    Args:
        error: The error.

    Returns:
        Its class name (``RuntimeError``), never its message.
    """
    while isinstance(error, ExceptionGroup) and error.exceptions:
        first = error.exceptions[0]
        if not isinstance(first, Exception):
            break
        error = first
    return type(error).__name__


def fallen_back(answer: PipelineAnswer, reason: FallbackReason) -> PipelineAnswer:
    """Keep the answer's order and say why it was not reranked, unless a reason is given already.

    Args:
        answer: The pipeline's answer.
        reason: Why reranking did not happen.

    Returns:
        The answer, not reranked, with the first fallback reason.
    """
    return replace(answer, reranked=0, fallback_reason=answer.fallback_reason or reason)
