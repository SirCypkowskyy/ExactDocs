"""Driven adapters of the catalog domain: the SQL and in-memory stores.

A driven adapter implements a driven port (``catalog.ports.driven``) on top of a real
technology. The domain calls it and never imports it; ``exactdocs.bootstrap`` chooses which
adapter to wire. A new store, client or backend for catalog goes here.
"""
