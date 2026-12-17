"""Tracers that record nothing, for builds with telemetry off."""

from exactdocs.retrieval.use_cases._tracing._agent_reads import UnrecordedAgentReads
from exactdocs.retrieval.use_cases._tracing._searches import UntracedSearches

__all__ = ["UnrecordedAgentReads", "UntracedSearches"]
