"""Driven adapters of the retrieval domain.

It holds the search indexes and vector stores, AI model clients, rerankers, price tables and the
SQL and in-memory stores.

A driven adapter implements a driven port (``retrieval.ports.driven``) on top of a real
technology. The domain calls it and never imports it; ``exactdocs.bootstrap`` chooses which
adapter to wire. A new store, client or backend for retrieval goes here.
"""
