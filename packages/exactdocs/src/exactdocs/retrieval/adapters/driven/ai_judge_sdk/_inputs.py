"""What a judge call sends besides its prompt: a decision model's state and the output cap."""

from collections.abc import Sequence

from exactdocs.retrieval.constants._modes import (
    JUDGE_BASE_TOKENS,
    JUDGE_TOKENS_PER_CANDIDATE,
    MAX_JUDGE_DOCUMENT_CHARS,
    MAX_JUDGE_QUERY_CHARS,
)
from exactdocs.retrieval.models import JudgedCandidate, judge_id


def judge_max_tokens(candidates: int) -> int:
    """Give the output cap of a judge call that rates this many candidates.

    Args:
        candidates: How many it rates.

    Returns:
        ``JUDGE_BASE_TOKENS`` plus ``JUDGE_TOKENS_PER_CANDIDATE`` per candidate.
    """
    return JUDGE_BASE_TOKENS + JUDGE_TOKENS_PER_CANDIDATE * candidates


def decision_state(query: str, candidates: Sequence[JudgedCandidate]) -> dict[str, object]:
    """Build what a decision model judges (#735): the query and each candidate's text.

    The state is sent as JSON, so nothing is escaped; the query and each text are cut to the
    judge's limits. Candidates are named by position (``c1`` ...), as in ``judge_prompt``, and
    ``DECISION_QUESTION`` asks about each by that name. Nothing else is sent: no chunk ID, no
    library, no version.

    Args:
        query: The query text.
        candidates: The candidates, best first as the search found them.

    Returns:
        ``query`` and ``candidates`` (each candidate's text by its positional ID).
    """
    return {
        "query": query[:MAX_JUDGE_QUERY_CHARS],
        "candidates": {
            judge_id(i): c.text[:MAX_JUDGE_DOCUMENT_CHARS] for i, c in enumerate(candidates)
        },
    }
