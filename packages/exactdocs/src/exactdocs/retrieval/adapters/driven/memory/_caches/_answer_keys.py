"""How the in-memory agent answer cache keys and compares cached answers."""

from exactdocs.retrieval.models import AgentCacheScope, CachedAgentAnswer

type AnswerKey = tuple[str, str, str, str]
"""A cached agentic answer's key: manifest, model, fingerprint, question hash."""


def answer_key(answer: CachedAgentAnswer) -> AnswerKey:
    """Key a cached agentic answer.

    Args:
        answer: The answer.

    Returns:
        Its scope's manifest, model and fingerprint, and its question's hash.
    """
    scope = answer.scope
    return (scope.manifest_id, scope.model, scope.fingerprint, answer.question.question_hash)


def same_scope(first: AgentCacheScope, second: AgentCacheScope) -> bool:
    """Say whether two scopes are the same (the library and space follow from the rest).

    Args:
        first: One scope.
        second: The other.

    Returns:
        True for the same manifest, model and fingerprint.
    """
    return (first.manifest_id, first.model, first.fingerprint) == (
        second.manifest_id,
        second.model,
        second.fingerprint,
    )
