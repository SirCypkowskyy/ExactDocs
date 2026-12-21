"""Retrieval modes: what they are, who may use which, and how a search's mode is chosen."""

from exactdocs.retrieval.models._search._modes._choice import ModeChoice
from exactdocs.retrieval.models._search._modes._fallback import FallbackReason
from exactdocs.retrieval.models._search._modes._kinds import (
    ModeSource,
    RetrievalMode,
    RetrievalStep,
)
from exactdocs.retrieval.models._search._modes._registry import ModeRegistry
from exactdocs.retrieval.models._search._modes._rules import ModeRule, Searcher

__all__ = [
    "FallbackReason",
    "ModeChoice",
    "ModeRegistry",
    "ModeRule",
    "ModeSource",
    "RetrievalMode",
    "RetrievalStep",
    "Searcher",
]
