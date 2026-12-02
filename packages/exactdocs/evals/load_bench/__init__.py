"""The search load benchmark (#699): requests per second and latency of search under load.

``corpus`` writes a deterministic synthetic corpus (libraries, versions, articles, sections) as
git repositories and imports it with the real importer into a database; ``servers`` starts
``exactdocs serve`` on it, on SQLite (one process) or on PostgreSQL (``WEB_CONCURRENCY``
processes behind one address); ``load`` drives REST and MCP ``search_docs`` traffic at a fixed
concurrency and measures it; ``report`` holds the report and renders it; ``cli`` is
``just load-bench``. BM25 only: no model is involved. See docs/evals/load.md.

Development only: nothing here ships in the wheel.
"""
