"""Builder results: dictated shapes, collection types and wrappers."""

from typing import Final

DICTATED_RESULTS: Final[frozenset[str]] = frozenset(
    {
        # SQLAlchemy calls it and unpacks the ``(args, kwargs)`` pair.
        "exactdocs.bootstrap.storage.libsql._dialect.LibsqlDialect.create_connect_args",
        # ``except`` takes its exception classes as a tuple.
        "exactdocs.bootstrap.ai.models_sdk._checks.call_errors",
    }
)
"""Builders exempt from builder-tuple: a caller they cannot change fixes the result's shape."""
ABSTRACT_COLLECTIONS: Final[frozenset[str]] = frozenset(
    {"Collection", "Container", "Iterable", "Reversible", "Sequence"}
)
"""Return annotations under which a tuple display is a collection, not a positional record."""
RESULT_WRAPPERS: Final[frozenset[str]] = frozenset(
    {"Annotated", "Awaitable", "Coroutine", "Optional"}
)
"""Generic annotations whose first (``Annotated``) or last argument is the result's type."""
TYPING_MODULES: Final[tuple[str, ...]] = ("typing.", "collections.abc.")
"""Prefixes of the standard modules that define the two sets above."""
