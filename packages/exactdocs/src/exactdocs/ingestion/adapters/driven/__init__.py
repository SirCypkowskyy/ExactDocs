"""Driven adapters of the ingestion domain.

It holds git, the markup converters, the README parser and the chunker, the job queue (DBOS) and
the SQL and in-memory stores.

A driven adapter implements a driven port (``ingestion.ports.driven``) on top of a real
technology. The domain calls it and never imports it; ``exactdocs.bootstrap`` chooses which
adapter to wire. A new store, client or backend for ingestion goes here.
"""
