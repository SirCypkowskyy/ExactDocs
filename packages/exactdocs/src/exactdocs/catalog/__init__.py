"""Catalog domain: which libraries and versions ExactDocs knows about.

It owns libraries, their versions, the articles of each version and their tags, and the
default version a search uses when none is named. Ingestion publishes new versions into it;
retrieval reads it to know what a search may cover.

Public API for the composition root (``exactdocs.bootstrap``). Other domains must not import
this package; they declare their own driven port and bootstrap wires in an adapter.

Docs: [Domains and boundaries](https://sircypkowskyy.github.io/ExactDocs/architecture/domains/),
[Versions](https://sircypkowskyy.github.io/ExactDocs/architecture/versions/).
"""

from exactdocs.catalog.module import CatalogModule

__all__ = ["CatalogModule"]
