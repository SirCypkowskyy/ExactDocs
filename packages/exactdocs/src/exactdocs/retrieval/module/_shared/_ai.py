"""The AI side every topic shares: the configured providers, what calls spend, embedding runs."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.models import Budgets
from exactdocs.retrieval.module._inputs import CatalogReads, ModelProviders, SearchPolicy, Spending
from exactdocs.retrieval.module._shared._backends import Backends
from exactdocs.retrieval.use_cases import (
    AiProviders,
    AiSpend,
    EmbeddingRuns,
    NoSpendLedger,
    PriceBook,
    provider_configuration,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class AiServices:
    """One instance of each AI service, so searches, jobs and reports see the same state."""

    providers: AiProviders
    """The provider profiles and roles, resolved once for searches and administration."""
    spend: AiSpend
    """Records AI calls and holds them to the budgets and the LLM search rate limit."""
    runs: EmbeddingRuns
    """Embeds chunks and queries with the configured embedding model."""

    @classmethod
    def build(
        cls,
        *,
        providers: ModelProviders,
        spending: Spending,
        catalog: CatalogReads,
        policy: SearchPolicy,
        backends: Backends,
        clock: Clock,
    ) -> Self:
        """Resolve the providers, then the spend and the embedding runs that call them.

        Args:
            providers: The provider profiles, roles and model factory.
            spending: The spend ledger, prices and limits.
            catalog: The manifests and article titles that embedding reads.
            policy: Each library's AI overrides and budgets.
            backends: The chunks and the vector store.
            clock: The time.

        Returns:
            The services.
        """
        configuration = provider_configuration(
            configured=providers.configured_profiles,
            stored=providers.stored_profiles,
            roles=providers.instance_roles,
            library_modes=policy.library_modes,
            factory=providers.models,
            box=providers.secret_box,
            thinking_levels=providers.thinking_levels,
        )
        ai_spend = AiSpend(
            ledger=spending.spend or NoSpendLedger(),
            budgets=spending.budgets or Budgets(),
            rates=spending.call_rates,
            prices=PriceBook(
                listed=spending.prices, overrides=dict(spending.price_overrides or {})
            ),
            clock=clock,
            library_modes=policy.library_modes,
        )
        runs = EmbeddingRuns(
            providers=configuration,
            vectors=backends.vectors,
            chunks=backends.chunks,
            manifests=catalog.manifests,
            models=providers.embedding_models,
            titles=catalog.article_titles,
            spend=ai_spend,
            prices=ai_spend.prices,
            clock=clock,
            dimensions=providers.embedding_dimensions,
            batch_size=providers.embedding_batch_size,
        )
        return cls(providers=configuration, spend=ai_spend, runs=runs)
