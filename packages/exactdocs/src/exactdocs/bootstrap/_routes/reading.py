"""Add the routes that browse, read, search and answer, counted for the usage page."""

from collections.abc import Awaitable, Callable

from fastapi import APIRouter

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.serving.usage_meter import UsageMeter, counted
from exactdocs.catalog.adapters.driving import http as catalog_http
from exactdocs.retrieval.adapters.driving import http as retrieval_http
from exactdocs.usage.adapters.driving import http as usage_http


def include_reading_routers(
    protected: APIRouter, container: Container, *, caller: Callable[..., Awaitable[str]]
) -> None:
    """Add the routes that browse, read, search and answer, and the usage they are counted to.

    Reads, searches and answers are counted per day (#510): the catalog and retrieval routes
    get the counted ports of ``usage_meter``.

    Args:
        protected: The router of the routes that need a caller.
        container: The wired domains.
        caller: The dependency naming the request's account (session or API token).
    """
    reads = counted(
        container.catalog,
        container.retrieval,
        UsageMeter(record_usage=container.usage.record_usage),
    )
    protected.include_router(
        catalog_http.build_router(
            list_libraries=container.list_libraries,
            get_library=container.catalog.get_library,
            resolve_version=container.catalog.resolve_version,
            list_versions=container.list_versions,
            list_articles=container.catalog.list_articles,
            list_tags=container.catalog.list_tags,
            get_article=reads.get_article,
            resolve_renamed_path=container.catalog.resolve_renamed_path,
            get_asset=container.catalog.get_asset,
            update_library=container.catalog.update_library,
            pin_default_version=container.catalog.pin_default_version,
            get_logo=container.catalog.get_logo,
        )
    )
    protected.include_router(
        retrieval_http.build_router(
            search_docs=reads.search_docs,
            search_all_libraries=reads.search_all_libraries,
            read_chunk=reads.read_chunk,
            article_outline=container.retrieval.article_outline,
            resolve_library_id=container.retrieval.resolve_library_id,
            query_docs=reads.query_docs,
            answer_question=reads.answer_question,
            get_answer_availability=container.retrieval.get_answer_availability,
            caller=caller,
        )
    )
    protected.include_router(
        usage_http.build_router(
            get_account_usage=container.usage.get_account_usage,
            get_leaderboard=container.usage.get_leaderboard,
            get_usage_settings=container.usage.get_usage_settings,
            caller=caller,
        )
    )
