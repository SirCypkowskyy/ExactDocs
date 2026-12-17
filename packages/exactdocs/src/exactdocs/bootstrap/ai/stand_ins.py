"""What tests and the eval suite put in place of retrieval's AI adapters, as one record."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.retrieval.models import RetrievalMode
from exactdocs.retrieval.ports.driven import (
    AgentReads,
    EmbeddingModels,
    ModelFactory,
    ModelRoles,
    RetrievalPipeline,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetrievalStandIns:
    """Retrieval's AI adapters a test or the eval suite replaces; each one unset keeps production's.

    ``Container.build`` hands it to ``ReadSide.build``, which hands each field to the record of
    ``RetrievalModule.build`` that takes it (docs/decisions/retrieval-sub-builders.md).
    """

    model_roles: ModelRoles | None = None
    """Stands in for the role resolution over the configured AI profiles (tests)."""
    pipelines: Mapping[RetrievalMode, RetrievalPipeline] | None = None
    """Stand in for the AI retrieval modes: the retrieval modes beside BM25 (tests, until the AI
    modes are built)."""
    model_factory: ModelFactory | None = None
    """Builds the models instead of pydantic-ai, replacing its model construction (tests and the
    eval suite)."""
    embedding_models: EmbeddingModels | None = None
    """Wraps the embedder instead of pydantic-ai, replacing its embedding models (tests and the
    eval suite: an in-process embedding, so no provider is called)."""
    agent_reads: AgentReads | None = None
    """Records the agentic explorer's reads (the eval suite's trace check); by default span
    events when telemetry is on, else nothing."""
