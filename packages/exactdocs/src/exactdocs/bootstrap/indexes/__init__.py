"""Search and vector indexes: which engine and backend answer, chosen at start.

- ``search_engine``: which search engine answers on PostgreSQL.
- ``backends`` and ``kinds``: external search and vector backends (#352) and what registers one.
- ``text``: the database's text index and its startup work.

The pick of the database's own search and vector adapters stays in ``bootstrap/_indexes.py``,
private to the one module that wires the read side.
"""
