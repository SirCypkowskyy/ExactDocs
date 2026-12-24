"""What the probes ask the database."""

import asyncio

from sqlalchemy.exc import SQLAlchemyError

from exactdocs import __version__
from exactdocs.bootstrap.serving.constants import READINESS_UNREACHABLE
from exactdocs.bootstrap.serving.probed import ProbedInstance
from exactdocs.bootstrap.serving.probes._health import Health
from exactdocs.bootstrap.storage import database


def unknown_health() -> Health:
    """Liveness when the database gave no details in time, or none at all.

    Returns:
        The payload with the database fields null.
    """
    return Health(
        status="ok",
        version=__version__,
        database_reachable=False,
        schema_revision=None,
        search_index_format=None,
        reindex_required=None,
        search_engine=None,
    )


async def database_details(container: ProbedInstance) -> Health:
    """Liveness with what the database says about its schema, search index and vector store.

    Args:
        container: The instance to describe.

    Returns:
        The liveness payload, unknown details when the database cannot be asked.
    """
    try:
        # A thread: even a stat must not hold up the event loop liveness stands for.
        if await asyncio.to_thread(database.database_file_missing, container.engine):
            return unknown_health()
        revision = await database.current_revision(container.engine)
        index = await container.retrieval.get_search_index_state()
        vectors = await container.retrieval.get_vector_store_state()
    except SQLAlchemyError, OSError:
        return unknown_health()
    search_backend, vector_backend = container.index_backends.names
    return Health(
        status="ok",
        version=__version__,
        database_reachable=True,
        schema_revision=revision,
        search_index_format=index.stored_format,
        reindex_required=index.needs_rebuild,
        search_engine=index.engine,
        vector_store_missing=vectors.missing,
        search_backend=search_backend,
        vector_backend=vector_backend,
        index_versions_missing=None if container.drift is None else container.drift.missing,
    )


async def not_ready_because(container: ProbedInstance, head: str | None) -> str | None:
    """Say why the instance cannot serve, or ``None`` when it can.

    Args:
        container: The instance to check.
        head: The schema revision this build needs.

    Returns:
        A fixed sentence (no paths or error text: the probe needs no sign-in), or ``None``.
    """
    try:
        if await asyncio.to_thread(database.database_file_missing, container.engine):
            return "the database file is missing"
        revision = await database.current_revision(container.engine)
    except SQLAlchemyError, OSError:
        return READINESS_UNREACHABLE
    if revision != head:
        return "the database is not at this version's schema"
    return None
