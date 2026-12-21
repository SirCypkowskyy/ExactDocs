"""The durable result of one parse-and-chunk step of an import: its articles and problems."""

from dataclasses import dataclass

from exactdocs.ingestion.models import ProblemCode
from exactdocs.ingestion.use_cases._imports._articles import BatchArticle


@dataclass(frozen=True, slots=True, kw_only=True)
class Batch:
    """The durable result of one parse-and-chunk step."""

    articles: tuple[BatchArticle, ...]
    """The step's articles."""
    problems: tuple[tuple[str, ProblemCode, str], ...]
    """``(path, code, reason)`` of each file skipped or imported with a note."""
    stored: frozenset[str]
    """Blobs whose chunks an earlier import had stored."""
    used: int
    """Bytes of text taken by this step and the ones before it."""
    taken: int = 0
    """Articles not parsed: taken as an earlier import had stored them."""
