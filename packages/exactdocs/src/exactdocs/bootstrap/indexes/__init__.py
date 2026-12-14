"""Search and vector indexes: which engine and backend answer, chosen at start.

- ``selection``: the database search and vector adapters for this deployment.
- ``search_engine``: which search engine answers on PostgreSQL.
- ``backends`` and ``kinds``: external search and vector backends (#352) and what registers one.
- ``text``: the database's text index and its startup work.
"""
