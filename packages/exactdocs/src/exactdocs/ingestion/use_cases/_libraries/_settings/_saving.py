"""Save a library's settings, and restore them if the job that applies them is not queued."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from exactdocs.ingestion.models import ImportSource, SettingsChange
from exactdocs.ingestion.ports.driven import LibrarySettingsStore

log = logging.getLogger(__name__)


@asynccontextmanager
async def saving_settings(
    store: LibrarySettingsStore, library: str, old: ImportSource, new: ImportSource
) -> AsyncGenerator[SettingsChange | None]:
    """Save under the caller's lock and restore on failed or cancelled enqueue.

    Args:
        store: The library's settings writer.
        library: Library ID.
        old: The locked snapshot.
        new: The settings the job will read.

    Yields:
        The widest change, or None for unchanged settings.
    """
    if old.selection != new.selection:
        change = SettingsChange.PATHS
    elif old.chunking != new.chunking:
        change = SettingsChange.CHUNKING
    elif old.tag_rules != new.tag_rules:
        change = SettingsChange.TAGS
    else:
        yield None
        return
    await store.save(library, new.selection, new.tag_rules, new.chunking)
    try:
        yield change
    except BaseException:
        try:
            await store.save(library, old.selection, old.tag_rules, old.chunking)
        except Exception:
            log.exception("could not restore the settings of %s", library)
        raise
