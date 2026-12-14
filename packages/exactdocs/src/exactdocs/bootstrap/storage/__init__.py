"""The application database and the files beside it.

- ``database``: data directory, engine and the single Alembic history.
- ``libsql``: the same database on a libSQL server (#474).
- ``instance_lock``: who uses the SQLite file right now.
- ``write_turns``: how long writing transactions wait for the shared write turn.
- ``workdirs``: git work folders when several server processes share one data directory.
- ``executors``: executor IDs for server processes that share a PostgreSQL database.
"""
