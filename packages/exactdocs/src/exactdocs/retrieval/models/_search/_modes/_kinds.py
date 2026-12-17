"""The retrieval modes, the steps a search runs and who chose its mode (#730)."""

from enum import StrEnum

from exactdocs.retrieval.models._providers import ModelRole


class RetrievalStep(StrEnum):
    """One thing a search did to find or order its results; a result lists those that ran (#730)."""

    FULL_TEXT = "full_text"
    """The full-text index ranked the version's chunks (BM25)."""
    VECTORS = "vectors"
    """The vector store ranked them by the embedding of the query (or of HyDE's answer)."""
    FUSION = "fusion"
    """The full-text and the vector ranking were fused into one."""
    HYDE = "hyde"
    """An LLM wrote a hypothetical answer whose embedding searched the vectors."""
    EXPLORER = "explorer"
    """An LLM agent browsed the version and picked the chunks."""
    ANSWER_CACHE = "answer_cache"
    """The agentic answer cache answered a question asked before: no agent ran."""
    RERANK = "rerank"
    """A cross-encoder reordered the best candidates."""
    JUDGE = "judge"
    """An LLM judge rated the best candidates and reordered them."""

    @property
    def role(self) -> ModelRole | None:
        """Name the model role that runs this step.

        Returns:
            The role, or ``None`` for a step no model runs.
        """
        match self:
            case RetrievalStep.VECTORS:
                return ModelRole.EMBEDDING
            case RetrievalStep.HYDE | RetrievalStep.EXPLORER:
                return ModelRole.LLM
            case RetrievalStep.RERANK:
                return ModelRole.RERANKER
            case RetrievalStep.JUDGE:
                return ModelRole.JUDGE
            case _:
                return None


class ModeSource(StrEnum):
    """Who chose the mode a search set out to run (#730); #731 adds the account and its policy."""

    CALL = "call"
    """The call named it (the ``mode`` argument)."""
    ACCOUNT = "account"
    """The default the account searching chose for itself (#731)."""
    LIBRARY = "library"
    """The library's setting."""
    INSTANCE = "instance"
    """The instance's setting (``EXACTDOCS_AI__MODE``)."""
    DEFAULT = "default"
    """Nobody: the best mode that can run now."""


class RetrievalMode(StrEnum):
    """How a search found its results. One result shape serves every mode."""

    BM25 = "bm25"
    VECTOR = "vector"
    HYBRID = "hybrid"
    HYBRID_HYDE = "hybrid_hyde"
    AGENTIC = "agentic"

    @property
    def roles(self) -> frozenset[ModelRole]:
        """The model roles this mode cannot run without (BM25 needs none).

        Returns:
            The roles that must all be configured.
        """
        match self:
            case RetrievalMode.BM25:
                return frozenset()
            case RetrievalMode.VECTOR | RetrievalMode.HYBRID:
                return frozenset({ModelRole.EMBEDDING})
            case RetrievalMode.HYBRID_HYDE:
                return frozenset({ModelRole.EMBEDDING, ModelRole.LLM})
            case RetrievalMode.AGENTIC:
                return frozenset({ModelRole.LLM})

    @property
    def steps(self) -> tuple[RetrievalStep, ...]:
        """List what this mode's pipeline does, in order; a rerank comes after, on any mode.

        Returns:
            The steps.
        """
        hybrid = (RetrievalStep.FULL_TEXT, RetrievalStep.VECTORS, RetrievalStep.FUSION)
        match self:
            case RetrievalMode.BM25:
                return (RetrievalStep.FULL_TEXT,)
            case RetrievalMode.VECTOR:
                return (RetrievalStep.VECTORS,)
            case RetrievalMode.HYBRID:
                return hybrid
            case RetrievalMode.HYBRID_HYDE:
                return (RetrievalStep.HYDE, *hybrid)
            case RetrievalMode.AGENTIC:
                return (RetrievalStep.EXPLORER,)

    @property
    def needs_vectors(self) -> bool:
        """Say whether this mode searches the vector store (``vector`` and the hybrid ones do).

        Returns:
            True when the mode cannot run without the vector store.
        """
        return self in {RetrievalMode.VECTOR, RetrievalMode.HYBRID, RetrievalMode.HYBRID_HYDE}

    @property
    def needs_llm(self) -> bool:
        """Say whether this mode has an LLM step (HyDE, the agentic explorer).

        Returns:
            True when budgets and the LLM search rate limit apply to it.
        """
        return ModelRole.LLM in self.roles
