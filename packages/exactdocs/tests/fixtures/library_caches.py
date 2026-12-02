# ruff: file-ignore[private-member-access]  (the caches have no public name)
"""Empty the library caches that keep every app a test builds alive (#672).

fastapi, fastmcp and uncalled_for cache what they work out about an endpoint or tool function,
keyed by the function. Ours close over the app's ``Container``, so without this every app of the
session stays reachable: 890 Containers and 12.4 million objects after ``tests/bootstrap``,
which each full collection walks. Production builds one app per process and keeps its caches.

The lru_caches are cleared with ``cache_clear()``. fastapi's are private names: if a release
renames them, importing this module fails. test_library_caches.py checks that nothing else
holds an app.
"""

from importlib.metadata import version

# First: it turns off FastMCP's update check, which fastmcp reads once, on import.
import exactdocs.bootstrap  # ruff: ignore[unused-import]

# isort: split
from fastapi.dependencies import models as fastapi_models
from fastmcp.server import dependencies as fastmcp_dependencies
from fastmcp.server import sessions as fastmcp_sessions
from fastmcp.utilities import types as fastmcp_types
from uncalled_for import introspection

LRU_CACHES = (
    fastapi_models._is_gen_callable_cached,
    fastapi_models._is_async_gen_callable_cached,
    fastapi_models._is_coroutine_callable_cached,
    fastmcp_dependencies.without_injected_parameters,
    fastmcp_sessions.session_id_parameter_names,
    fastmcp_types.get_cached_typeadapter,
)
# Before 0.6.2 uncalled_for keeps these two as plain dicts that hold every function for good
# (chrisguidry/uncalled-for#21); from 0.6.2 on it holds them weakly and they need no clearing.
DICTS = (
    (introspection._signature_cache, introspection._parameter_cache)
    if tuple(map(int, version("uncalled-for").split(".")[:3])) < (0, 6, 2)
    else ()
)


def clear() -> None:
    """Forget every function the caches hold; they fill again on the next app's first use."""
    for cache in LRU_CACHES:
        cache.cache_clear()
    for entries in DICTS:
        entries.clear()
