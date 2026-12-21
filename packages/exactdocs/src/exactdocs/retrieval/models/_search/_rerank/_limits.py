"""What reorders a search's best candidates, and how much of a search it may take (#96)."""

from dataclasses import dataclass
from enum import StrEnum

from exactdocs.retrieval.constants._ai import LOCAL_RERANK_TIMEOUT
from exactdocs.retrieval.constants._modes import (
    DEFAULT_JUDGE_TIMEOUT,
    DEFAULT_RERANK_TIMEOUT,
    DEFAULT_RERANK_TOP_N,
)
from exactdocs.retrieval.models._providers import ProviderKind


class RerankWith(StrEnum):
    """What reorders a search's best candidates when both are configured (#96)."""

    CROSS_ENCODER = "cross_encoder"
    """The ``reranker`` role: a cross-encoder behind an endpoint or in process. Cheaper, so the
    default."""
    JUDGE = "judge"
    """The ``judge`` role: an LLM rates every candidate in one call, or a decision model behind
    a ``system-one`` profile gives each a probability in one call."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RerankLimits:
    """How much of a search the reranker may take: the instance's setting (``[ai.reranker]``)."""

    top_n: int = DEFAULT_RERANK_TOP_N
    """How many of the best candidates are reranked; a library may set its own."""
    timeout: float | None = None
    """How long a search gives the reranker to be built and to answer, in seconds, before it keeps
    its order; the candidates' text is read before the clock starts. ``None`` (not set):
    ``local_timeout`` for a reranker on a ``local`` profile, else ``DEFAULT_RERANK_TIMEOUT``."""
    local_timeout: float = LOCAL_RERANK_TIMEOUT
    """The unset timeout of a reranker on a ``local`` profile, whichever role or library override
    names it: a CPU takes longer than an endpoint."""
    judge_timeout: float = DEFAULT_JUDGE_TIMEOUT
    """The same for the judge (``[ai.judge] timeout``): an LLM call takes longer."""

    @property
    def longest(self) -> float:
        """The longest a reranker may take before its profile's kind is known.

        Returns:
            The operator's timeout when set, else the longer of the local and the default one:
            the bound of the read of the reranker's profile.
        """
        if self.timeout is not None:
            return self.timeout
        return max(self.local_timeout, DEFAULT_RERANK_TIMEOUT)

    def timeout_for(self, profile_kind: str | None) -> float:
        """Give the timeout of a reranker on a profile of this kind.

        Args:
            profile_kind: The kind of the profile the search's reranker resolves to (the
                library's override, else the instance's role); ``None`` when it does not resolve.

        Returns:
            The operator's timeout when set, else the local or the default one.
        """
        if self.timeout is not None:
            return self.timeout
        if profile_kind == ProviderKind.LOCAL.value:
            return self.local_timeout
        return DEFAULT_RERANK_TIMEOUT
