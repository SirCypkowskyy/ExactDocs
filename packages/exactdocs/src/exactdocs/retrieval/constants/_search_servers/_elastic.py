"""The Elasticsearch and OpenSearch backends: names, boosts, options and minimum versions."""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal

from exactdocs.retrieval.constants._indexes._postgres import PG_SEARCH_BOOSTS

type ElasticFlavour = Literal["elasticsearch", "opensearch"]
"""The engine of an Elastic backend, and the name the backend is registered under: the values of
``ELASTICSEARCH_BACKEND`` and ``OPENSEARCH_BACKEND``."""
ELASTICSEARCH_BACKEND: Final[ElasticFlavour] = "elasticsearch"
"""The registered name of the Elasticsearch backend (#354)."""
OPENSEARCH_BACKEND: Final[ElasticFlavour] = "opensearch"
"""The registered name of the OpenSearch backend (#354)."""
ELASTIC_INDEX_PREFIX: Final[str] = "exactdocs"
"""Default ``index_prefix``: the search index is ``<prefix>-search``, each embedding space's
``<prefix>-vectors-<space ID>``. Instances sharing a cluster need different prefixes."""
ELASTIC_PREFIX_PATTERN: Final[re.Pattern[str]] = re.compile(r"[a-z0-9][a-z0-9_-]{0,99}")
"""What an ``index_prefix`` may be: lower case, digits, ``_`` and ``-``, as index names allow
(no wildcard, no ``.``-hidden or ``-``/``_``-leading name), short enough for every suffix."""
ELASTIC_WORDS_PATTERN: Final[str] = r"[\p{L}\p{N}\p{M}_.\-]+"
"""What a word is to the heading, path and text fields (a Java regular expression, the pattern
tokenizer's ``group: 0`` keeps the matches): letters, digits, marks and ``-_.``, as
``identifier_tokens`` cuts words and FTS5's ``unicode61 tokenchars '-_.'`` does, so
``retry_policy``, ``v1.4.0`` and ``--dry-run`` stay whole. Nothing is trimmed from a word, as
FTS5 and pg_search trim nothing: a sentence's last word keeps its full stop (``tokens.``) and
is found by the ``identifiers`` field only, as on the database (#472: trimming it let a short
parent section that only mentions the word outrank the child section that answers)."""
ELASTIC_FIELD_BOOSTS: Final[Mapping[str, float]] = MappingProxyType(
    dict(zip(("heading", "path", "body", "identifiers"), PG_SEARCH_BOOSTS, strict=True))
)
"""Boost of each text field: pg_search's boosts (FTS5's column weights, saturated). Each field's
BM25 score is multiplied by its boost; how the fields' scores of one term combine is
``ELASTIC_TIE_BREAKER``'s."""
ELASTIC_TIE_BREAKER: Final[float] = 0.0
"""How much a term's other fields add to its best field's score (``dis_max``). FTS5 adds a term's
weighted counts over the columns *before* BM25 saturates them, so a term found in a heading
(weight 20) is already near its ceiling and finding it in the text as well adds little. Summing
each field's own saturated score instead (a ``bool`` of one ``match`` per field) counts it again
in each field: a parent section whose heading and text both say ``retry policy`` outranked the
child ``retry_policy`` that answers (#472). So each term scores in its best field only, and the
terms' scores add up, as FTS5's do."""
ELASTIC_OPTIONS: Final[frozenset[str]] = frozenset(
    {
        "url",
        "index_prefix",
        "username",
        "ca_certs",
        "verify_certs",
        "request_timeout",
        "number_of_shards",
        "number_of_replicas",
        "num_candidates",
        "refresh",
    }
)
"""The options both engines take, secrets apart."""
ELASTICSEARCH_SECRETS: Final[tuple[str, ...]] = ("api_key", "password", "token")
"""Elasticsearch's secret options (each also as ``<secret>_file``)."""
OPENSEARCH_SECRETS: Final[tuple[str, ...]] = ("password", "token")
"""OpenSearch's secret options (each also as ``<secret>_file``): it has no API keys."""
ELASTIC_PAGE: Final[int] = 1000
"""Versions per page of the ``held`` composite aggregation, and IDs per delete request."""
ELASTIC_REQUEST_TIMEOUT: Final[float] = 30.0
"""Default ``request_timeout``: seconds before a request to the cluster gives up."""
ELASTIC_MAX_RETRIES: Final[int] = 1
"""Retries of a request the client could not send (another node, a timeout); the domain retries a
write that still fails (``EXTERNAL_WRITE_ATTEMPTS``)."""
ELASTIC_NUM_CANDIDATES: Final[int] = 100
"""Default ``num_candidates``: the fewest HNSW candidates a kNN search considers per shard (at
least ``k``); more is slower and closer to an exact search."""
ELASTIC_MAX_CANDIDATES: Final[int] = 10_000
"""The most candidates (and ``k``) a kNN search may ask for, as both engines cap them."""
ELASTIC_REFRESH: Final[frozenset[str]] = frozenset({"wait_for", "true"})
"""``refresh`` values: ``wait_for`` (the default) returns a write once the next refresh made it
searchable; ``true`` refreshes at once (tests, small instances)."""
ELASTIC_MIN_MAJOR: Final[Mapping[ElasticFlavour, int]] = MappingProxyType(
    {ELASTICSEARCH_BACKEND: 8, OPENSEARCH_BACKEND: 2}
)
"""The oldest major version of each engine the adapter works with (dense vectors with cosine
similarity and filtered kNN)."""
ELASTIC_ERROR_CHARS: Final[int] = 300
"""Characters of a cluster's error reason kept in a message (never a credential: the cluster does
not echo them)."""
ELASTIC_DISTANCE_DECIMALS: Final[int] = 6
"""Decimals of a cosine distance compared when breaking ties by chunk ID: engines compute scores
in float32, so two vectors of the same direction may differ in the last bits."""
OPENSEARCH_HYBRID_WEIGHTS: Final[tuple[float, float]] = (0.5, 0.5)
"""Weights of the keyword and vector halves in OpenSearch's normalisation pipeline."""
OPENSEARCH_NORMALIZATION: Final[str] = "min_max"
"""How OpenSearch's normalisation pipeline brings each half's scores to 0..1."""
OPENSEARCH_COMBINATION: Final[str] = "arithmetic_mean"
"""How OpenSearch's normalisation pipeline combines the normalised halves."""
