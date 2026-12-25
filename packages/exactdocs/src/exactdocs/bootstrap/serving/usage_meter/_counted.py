"""The meter, and the ports REST and MCP get, wrapped to count with it."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass

from exactdocs.bootstrap.access.caller import current_account_id, current_api_identity
from exactdocs.bootstrap.serving.usage_meter._answers import MeteredAnswer
from exactdocs.bootstrap.serving.usage_meter._ports import CountedPorts
from exactdocs.bootstrap.serving.usage_meter._reads import MeteredGetArticle, MeteredReadChunk
from exactdocs.bootstrap.serving.usage_meter._searches import (
    MeteredQueryDocs,
    MeteredSearchAll,
    MeteredSearchDocs,
    MeteredSearchDocsText,
)
from exactdocs.catalog import CatalogModule
from exactdocs.retrieval import RetrievalModule
from exactdocs.usage.dtos import RecordUsageCommand
from exactdocs.usage.models import Operation
from exactdocs.usage.ports.driving import RecordUsage

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageMeter:
    """Counts a served request to the account and API token of the current request."""

    record_usage: RecordUsage
    """The usage domain's in-memory count."""

    async def count(self, operation: Operation, libraries: Iterable[str]) -> None:
        """Count one request; a failure is logged and never fails the request.

        Args:
            operation: What the request did.
            libraries: The libraries it was about.
        """
        try:
            identity = current_api_identity()
            await self.record_usage(
                RecordUsageCommand(
                    operation=operation,
                    libraries=list(libraries),
                    account_id=current_account_id(),
                    token_id=None if identity is None else identity.token_id,
                )
            )
        except Exception:
            logger.warning("could not count a %s", operation.value, exc_info=True)


def counted(
    catalog: CatalogModule, retrieval: RetrievalModule, meter: UsageMeter | None
) -> CountedPorts:
    """Return the ports the adapters serve reads, searches and answers with.

    Args:
        catalog: The catalog module.
        retrieval: The retrieval module.
        meter: Counts each request; ``None`` counts nothing (a read-only stdio process).

    Returns:
        The ports, wrapped to count when there is a meter.
    """
    if meter is None:
        return CountedPorts(
            get_article=catalog.get_article,
            read_chunk=retrieval.read_chunk,
            search_docs=retrieval.search_docs,
            search_docs_text=retrieval.search_docs_text,
            search_all_libraries=retrieval.search_all_libraries,
            query_docs=retrieval.query_docs,
            answer_question=retrieval.answer_question,
        )
    return CountedPorts(
        get_article=MeteredGetArticle(get_article=catalog.get_article, meter=meter),
        read_chunk=MeteredReadChunk(read_chunk=retrieval.read_chunk, meter=meter),
        search_docs=MeteredSearchDocs(search_docs=retrieval.search_docs, meter=meter),
        search_docs_text=MeteredSearchDocsText(
            search_docs_text=retrieval.search_docs_text, meter=meter
        ),
        search_all_libraries=MeteredSearchAll(
            search_all_libraries=retrieval.search_all_libraries, meter=meter
        ),
        query_docs=MeteredQueryDocs(query_docs=retrieval.query_docs, meter=meter),
        answer_question=MeteredAnswer(answer_question=retrieval.answer_question, meter=meter),
    )
