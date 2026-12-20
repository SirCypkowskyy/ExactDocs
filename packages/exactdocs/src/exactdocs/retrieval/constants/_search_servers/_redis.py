"""The Redis backend: index names, fields, vector algorithms, options and limits."""

import re
from typing import Final

REDIS_BACKEND: Final[str] = "redis"
"""The registered name of the Redis (Query Engine) search and vector backend (#364)."""
REDIS_DEFAULT_PREFIX: Final[str] = "exactdocs"
"""The ``prefix`` option's default: the search index is ``<prefix>:search`` and each embedding
space's index ``<prefix>:space<id>``, each over the hashes whose keys start with its name."""
REDIS_PREFIX: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_-]{1,64}")
"""What the ``prefix`` option may be: no ``:``, so one instance's keys never fall under another
instance's index (``a:search:`` is never a prefix of ``ab:search:``)."""
REDIS_DEFAULT_PORT: Final[int] = 6379
"""The port of a ``url`` that names none."""
REDIS_DEFAULT_TIMEOUT_SECONDS: Final[int] = 10
"""The ``timeout`` option's default: how long one command may take (also each query's
``TIMEOUT``, so a query that runs out fails instead of answering with part of its results)."""
REDIS_WRITE_BATCH: Final[int] = 256
"""Hashes written per transaction (``MULTI``: ``DEL`` and ``HSET`` of each)."""
REDIS_INDEXING_POLL_SECONDS: Final[float] = 0.01
"""How often a new index is asked whether its first scan of the keys already there is done
(writes wait for it, up to the ``timeout`` option)."""
REDIS_DELETE_BATCH: Final[int] = 1_000
"""Keys found and unlinked per round when a version's entries are deleted."""
REDIS_TAG_SEPARATOR: Final[str] = "\x1f"
"""Between an entry's tags in its ``tags`` field (the unit separator: never inside a tag)."""
REDIS_SCORER: Final[str] = "BM25STD"
"""The Query Engine's scorer of the full-text searches (BM25, as the database's indexes rank)."""
REDIS_TAG_FIELDS: Final[tuple[str, ...]] = ("manifest_id", "library", "version_id", "chunk_id")
"""The ``TAG`` fields of every index, besides ``tags``: every query filters on ``manifest_id``."""
REDIS_SORTABLE: Final[frozenset[str]] = frozenset({"manifest_id", "library", "chunk_id"})
"""The fields queries group or sort on: kept sortable, so no hash is read to do it."""
REDIS_MISSING_INDEX: Final[tuple[str, ...]] = (
    "no such index",
    "unknown index name",
    "index not found",
)
"""What the Query Engine says, in one version or another, about an index that does not exist."""
REDIS_TLS_FILES: Final[tuple[str, ...]] = ("tls_ca_file", "tls_cert_file", "tls_key_file")
"""The TLS options: the CA that signed the server's certificate, and a client certificate."""
REDIS_VECTOR_ALGORITHMS: Final[frozenset[str]] = frozenset({"hnsw", "flat"})
"""The ``vector_algorithm`` option's values: approximate (HNSW, the default) or exact (FLAT)."""
REDIS_OPTIONS: Final[frozenset[str]] = frozenset(
    {
        "url",
        "prefix",
        "username",
        "password",
        "password_file",
        "tls_ca_file",
        "tls_cert_file",
        "tls_key_file",
        "timeout",
        "hybrid",
        "vector_algorithm",
    }
)
"""The options ``[index_backends.redis]`` takes; any other is refused at start."""
REDIS_TRUE: Final[frozenset[str]] = frozenset({"1", "true", "yes", "on"})
"""How a switch option (``hybrid``) given as text is turned on."""
REDIS_FALSE: Final[frozenset[str]] = frozenset({"0", "false", "no", "off", ""})
"""How a switch option given as text is turned off."""
