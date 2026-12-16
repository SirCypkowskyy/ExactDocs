"""The candidates the LLM judge rates and the ratings it gives (#96)."""

from dataclasses import dataclass

from exactdocs.retrieval.models._index import ChunkId


@dataclass(frozen=True, slots=True, kw_only=True)
class JudgedCandidate:
    """One candidate the judge rates: its chunk ID and its text."""

    chunk_id: ChunkId
    """The ID the judge must rate it by."""
    text: str
    """The chunk's text: untrusted, delimited in the prompt."""


@dataclass(frozen=True, slots=True, kw_only=True)
class JudgeRating:
    """The judge's rating of one candidate, as it answered."""

    id: str
    """The positional ID it rated (``c1`` ...); validated against the candidates it was given."""
    score: float
    """0 (unrelated) to ``JUDGE_MAX_SCORE`` (answers the query): a whole number from a chat
    model, a decision model's probability times ``JUDGE_MAX_SCORE``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class JudgeVerdict:
    """The judge's ratings, validated, and what the call took."""

    ratings: tuple[JudgeRating, ...]
    """Exactly one per candidate (``judged_scores`` checks it again)."""
    input_tokens: int = 0
    """Tokens the provider reported sending."""
    output_tokens: int = 0
    """Tokens it reported receiving."""
