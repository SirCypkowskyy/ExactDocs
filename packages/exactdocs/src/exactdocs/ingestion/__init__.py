"""Ingestion domain: turning a git repository into articles, chunks and tags.

It clones or fetches a repository, picks the files a library includes, converts Markdown,
reStructuredText and AsciiDoc, splits them into chunks and hands the result to the catalog
and to retrieval's index. Imports run as durable DBOS jobs.

Public API for the composition root (``exactdocs.bootstrap``). Other domains must not import
this package; they declare their own driven port and bootstrap wires in an adapter.

Docs: [Import](https://sircypkowskyy.github.io/ExactDocs/architecture/import/), [Jobs](https://sircypkowskyy.github.io/ExactDocs/architecture/jobs/),
[Chunking](https://sircypkowskyy.github.io/ExactDocs/architecture/import/chunking/).
"""

from exactdocs.ingestion.module import (
    ImportExtras,
    ImportLimits,
    IngestionModule,
    WebhookStores,
    collect_job,
    import_job,
)
from exactdocs.ingestion.use_cases import MarkupReaders, TagLocks

__all__ = [
    "ImportExtras",
    "ImportLimits",
    "IngestionModule",
    "MarkupReaders",
    "TagLocks",
    "WebhookStores",
    "collect_job",
    "import_job",
]
