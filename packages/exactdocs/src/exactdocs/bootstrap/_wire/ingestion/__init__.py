"""The import pipeline, sharing its library locks with ingestion, and the markups it reads.

- ``_pipeline``: ingestion connected to the database, git and the import queue.
- ``_inputs``: the limits, extras and default chunker every import gets.
- ``_locks``: the locks that order the changes to one library.
- ``_markup``: the converters of other markups and the README parser every import uses.
- ``_triggers``: the stores of schedules, webhooks and credentials.
"""

from exactdocs.bootstrap._wire.ingestion._pipeline import (
    build_ingestion,
    check_shared_key,
    credential_vault,
)

__all__ = ["build_ingestion", "check_shared_key", "credential_vault"]
