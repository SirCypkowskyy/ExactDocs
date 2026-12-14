"""Driven adapters of the usage domain: the SQL and in-memory stores.

A driven adapter implements a driven port (``usage.ports.driven``) on top of a real
technology. The domain calls it and never imports it; ``exactdocs.bootstrap`` chooses which
adapter to wire. A new store, client or backend for usage goes here.
"""
