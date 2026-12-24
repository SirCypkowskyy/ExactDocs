"""Usage counting where REST and MCP serve reads, searches and answers (#510).

The usage domain counts; which served request is a read, a search or an answer is decided here,
where bootstrap hands the driving ports to the REST and MCP adapters. Each counted port is
wrapped: the request is served first, then counted in memory (it never waits for the database)
with the account and API token of the request (``bootstrap.access.caller``). A request that fails is
not counted. Calls made inside the server (the answering agent's own reads, the jobs) use the
unwrapped ports and count nothing; so does a stdio MCP process, which opens the database
read-only. A background loop writes the counts every ``USAGE_FLUSH_SECONDS``.

- ``_counted``: the meter, and the ports wrapped to count with it.
- ``_ports``: what the adapters get.
- ``_reads``, ``_searches``, ``_answers``: the wrapped ports. ``_meter``: what they count with.
- ``_flushing``: the background loop.
"""

from exactdocs.bootstrap.serving.usage_meter._answers import MeteredAnswer
from exactdocs.bootstrap.serving.usage_meter._counted import UsageMeter, counted
from exactdocs.bootstrap.serving.usage_meter._flushing import flushing
from exactdocs.bootstrap.serving.usage_meter._ports import CountedPorts
from exactdocs.bootstrap.serving.usage_meter._reads import MeteredGetArticle, MeteredReadChunk
from exactdocs.bootstrap.serving.usage_meter._searches import (
    MeteredQueryDocs,
    MeteredSearchAll,
    MeteredSearchDocs,
    MeteredSearchDocsText,
)

__all__ = [
    "CountedPorts",
    "MeteredAnswer",
    "MeteredGetArticle",
    "MeteredQueryDocs",
    "MeteredReadChunk",
    "MeteredSearchAll",
    "MeteredSearchDocs",
    "MeteredSearchDocsText",
    "UsageMeter",
    "counted",
    "flushing",
]
