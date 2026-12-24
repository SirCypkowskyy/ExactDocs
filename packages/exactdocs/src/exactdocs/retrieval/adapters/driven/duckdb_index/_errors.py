"""Reading DuckDB's lock error."""

import re

import duckdb


def lock_holder(error: duckdb.Error) -> str:
    """Pick the process holding the file out of DuckDB's lock error.

    Args:
        error: DuckDB's error.

    Returns:
        ``<program> (PID <n>)``, or ``another process`` when the message does not say.
    """
    found = re.search(r"Conflicting lock is held in (.+?\(PID \d+\))", str(error))
    return found.group(1) if found else "another process"
