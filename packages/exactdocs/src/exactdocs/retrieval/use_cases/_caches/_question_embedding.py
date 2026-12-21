"""The question embedding of the agentic answer cache, within the budgets it counts to."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.constants._modes import QUERY_EMBEDDING_TIMEOUT
from exactdocs.retrieval.constants._spending import FREE_PROFILE_KINDS
from exactdocs.retrieval.errors import EmbeddingFailedError, ProviderUnsupportedError
from exactdocs.retrieval.models import AiCaller, BudgetLimit, EmbeddedTexts, SearchableVersion
from exactdocs.retrieval.use_cases._embedding import ConfiguredEmbedding, EmbeddingRuns

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class QuestionEmbedding:
    """Embeds a question for the agentic answer cache (``AgentAnswerCaching``), as a query.

    A paid model is checked against the budgets first and its use recorded, as a hybrid search's
    query embedding is. One that fails, times out or that a budget refuses gives no embedding:
    the cache then compares words only, and the search never fails for it.
    """

    runs: EmbeddingRuns | None = None
    """The instance's embedding model, which embeds the question; ``None``: lexical only."""
    timeout: float = QUERY_EMBEDDING_TIMEOUT
    """Seconds to wait for the question's embedding before comparing words only."""

    async def embedded(
        self,
        version: SearchableVersion,
        query: str,
        configured: ConfiguredEmbedding,
        caller: str | None,
        own: Sequence[BudgetLimit] = (),
    ) -> tuple[float, ...] | None:
        """Embed the question with the instance's embedding model, as a query.

        A paid model is checked against the budgets first (the embedding budget, and the
        instance's, the library's and the caller's, as the LLM step is) and its use recorded,
        as a hybrid search's query embedding is.

        Args:
            version: The version searched (its library's budgets apply).
            query: The query text.
            configured: The embedding role.
            caller: The account searching.
            own: The library's own budgets.

        Returns:
            The embedding, or ``None`` when a budget refuses it, the model fails or it does not
            answer within ``timeout`` (only the error's class is logged).
        """
        if self.runs is None:
            return None
        who = AiCaller(library=version.library.casefold(), user=caller)
        scopes = tuple(dict.fromkeys([*who.embedding_scopes(), *who.scopes()]))
        spend = self.runs.spend
        paid = configured.target.profile_kind not in FREE_PROFILE_KINDS
        if spend is not None and paid and await spend.reached(scopes, own) is not None:
            return None
        try:
            async with asyncio.timeout(self.timeout):
                embedded = await self._embed(query, configured)
        except EmbeddingFailedError, ProviderUnsupportedError, TimeoutError:
            return None  # never a failed search: words only
        if spend is not None:
            await spend.record(
                scopes,
                ref=configured.ref,
                profile_kind=configured.target.profile_kind,
                input_tokens=embedded.input_tokens,
                requests=embedded.requests,
            )
        return embedded.vectors[0] if len(embedded.vectors) == 1 else None

    async def _embed(self, query: str, configured: ConfiguredEmbedding) -> EmbeddedTexts:
        """Build the embedding model and embed the question.

        Args:
            query: The query text.
            configured: The embedding role.

        Returns:
            The question's vector and usage.

        Raises:
            EmbeddingFailedError: The model failed, or anything else went wrong building or
                calling it; only the error's type is logged, never its message, which may echo
                a request, a key or the query. ``CancelledError`` is no ``Exception``, so
                cancelling a search still propagates.
            ProviderUnsupportedError: This process cannot call the model.
        """
        if self.runs is None:
            raise ProviderUnsupportedError(configured.ref.profile, "this process embeds nothing")
        try:
            model = await self.runs.model(configured)
            return await model.embed_query(query)
        except EmbeddingFailedError, ProviderUnsupportedError:
            raise
        except Exception as error:
            logger.warning(
                "the agentic answer cache compares words only: the question embedding raised %s",
                type(error).__name__,
            )
            raise EmbeddingFailedError(str(configured.ref), type(error).__name__) from error
