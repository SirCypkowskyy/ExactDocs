"""What embedding would cost and how far it got, and what AI calls spent."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from exactdocs.retrieval.adapters.driving.http._commands import build_command
from exactdocs.retrieval.dtos import (
    AiUsageOut,
    EmbeddingEstimateOut,
    EmbeddingProgressOut,
    SpendHistoryOut,
    SpendHistoryQuery,
)
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import (
    SpendWindow,
)
from exactdocs.retrieval.ports.driving import (
    EstimateEmbedding,
    GetAiUsage,
    GetEmbeddingProgress,
    GetSpendHistory,
)
from exactdocs_kernel import MAX_NAME


def embedding_routes(
    router: APIRouter,
    estimate_embedding: EstimateEmbedding,
    get_embedding_progress: GetEmbeddingProgress,
) -> None:
    """Add the embedding routes to the AI router: the estimate and the progress per space.

    Args:
        router: The AI router.
        estimate_embedding: Estimates what embedding the versions not embedded yet costs.
        get_embedding_progress: Shows how far each embedding space has got.
    """

    @router.get("/embedding/estimate", name="estimate_embedding")
    async def estimate() -> EmbeddingEstimateOut:
        """Estimate the chunks, tokens and US dollars of embedding what is not embedded yet.

        Counts the distinct chunks of every active version (of libraries with AI on) that have no
        vector from the configured embedding model, counting tokens from characters, priced
        with the bundled price list. Calls no model and no tokenizer: an estimate, as `note` says.
        The REST form of `exactdocs ai estimate`.

        Returns:
            The estimate; `model` is null when no embedding model is configured.
        """
        return await estimate_embedding()

    @router.get("/embedding", name="get_embedding_progress")
    async def embedding_progress() -> EmbeddingProgressOut:
        """Show the configured embedding model and how far each embedding space has got.

        One entry per space that is not retired, oldest first: the active versions (of
        libraries with AI on) and their chunks, and how many of each it has vectors for. While
        a new model embeds, its space is `building` and the old one still answers searches.

        Returns:
            The progress; no space without a vector store.
        """
        return await get_embedding_progress()


def usage_routes(
    router: APIRouter, get_ai_usage: GetAiUsage, get_spend_history: GetSpendHistory
) -> None:
    """Add the spend routes to the AI router: the usage and budgets now, and the history.

    Args:
        router: The AI router.
        get_ai_usage: Shows spend and budget left per scope.
        get_spend_history: Shows one scope's spend per UTC day or month.
    """

    @router.get("/usage", name="get_ai_usage")
    async def usage() -> AiUsageOut:
        """Show what AI calls spent today and this month, and the budget left, per scope.

        Scopes: the instance, embedding runs (instance-wide), then every library and account
        that spent something this month. Windows are UTC days and months. Tokens and requests
        are what the providers reported; `unpriced_requests` were calls to a model without a
        known price.

        Returns:
            The usage.
        """
        return await get_ai_usage()

    @router.get("/usage/history", name="get_ai_spend_history")
    async def usage_history(
        scope: SpendScope = SpendScope.INSTANCE,
        scope_id: Annotated[
            str,
            Query(alias="id", max_length=MAX_NAME, description="Library or account ID."),
        ] = "",
        window: SpendWindow = SpendWindow.DAY,
        first: Annotated[
            date | None, Query(alias="from", description="A day of the first window (UTC).")
        ] = None,
        last: Annotated[
            date | None, Query(alias="to", description="A day of the last window (UTC).")
        ] = None,
    ) -> SpendHistoryOut:
        """Show what one scope spent per UTC day or month: one entry per window, zero-filled.

        `scope` and `id` name a scope as `GET /ai/usage` does (`library` and `user` need an
        `id`; `instance` and `embedding` take none). Any day of a month stands for the month.
        Without `to` the range ends today; without `from` it holds 30 days or 12 months. At
        most 366 days or 60 months (422 `invalid_spend_history`, also when `to` is before
        `from` or the `id` does not fit the scope).

        Args:
            scope: The scope kind.
            scope_id: The library or account ID.
            window: `day` or `month`.
            first: A day of the first window.
            last: A day of the last window.

        Returns:
            The entries, oldest first.
        """
        query = build_command(
            lambda: SpendHistoryQuery(
                scope=scope, id=scope_id, window=window, first=first, last=last
            )
        )
        return await get_spend_history(query)
