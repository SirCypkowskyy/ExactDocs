"""An agent read log that records nothing."""

from dataclasses import dataclass

from exactdocs.retrieval.models import AgentRead


@dataclass(frozen=True, slots=True, kw_only=True)
class UnrecordedAgentReads:
    """Implements ``ports.driven.AgentReads`` by recording nothing (no trace is kept)."""

    def record(self, read: AgentRead) -> None:
        """Record nothing.

        Args:
            read: The read.
        """
        del read
