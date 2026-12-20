"""Pruning the caches of HyDE hypotheses and agentic answers."""

from exactdocs.retrieval.dtos._base import Dto


class PrunedHypothesesOut(Dto):
    """What a prune of HyDE's cache deleted."""

    deleted: int
    """Answers older than the TTL, or of an ``llm`` model no longer configured."""
    agentic_answers: int = 0
    """Cached agentic answers older than their TTL, of an ``llm`` model no longer configured, or
    compared in another embedding space than the configured one."""
