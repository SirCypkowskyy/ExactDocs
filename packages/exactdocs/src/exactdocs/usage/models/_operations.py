"""What a counted request did, and the metric that ranks by it."""

from enum import StrEnum


class Operation(StrEnum):
    """What a counted request did."""

    READ = "read"
    """Read an article or a chunk (MCP, REST, the web reader)."""
    SEARCH = "search"
    """Searched one library, several or all (MCP's search tools and `query-docs`, REST)."""
    ANSWER = "answer"
    """Asked the answering agent a question (REST `/answer`)."""


class Metric(StrEnum):
    """What a leaderboard ranks by: one operation's counts."""

    READS = "reads"
    """Articles and chunks read."""
    SEARCHES = "searches"
    """Searches."""
    ANSWERS = "answers"
    """Agent answers."""

    @property
    def operation(self) -> Operation:
        """The operation this metric counts.

        Returns:
            The operation.
        """
        match self:
            case Metric.READS:
                return Operation.READ
            case Metric.SEARCHES:
                return Operation.SEARCH
            case Metric.ANSWERS:
                return Operation.ANSWER
