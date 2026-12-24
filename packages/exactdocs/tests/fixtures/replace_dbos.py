"""Put a test double in the place of DBOS in the job worker, which reads it from several modules."""

from types import ModuleType

import pytest

from exactdocs.ingestion.adapters.driving import dbos_worker


def replace_dbos(monkeypatch: pytest.MonkeyPatch, double: object) -> None:
    """Replace ``DBOS`` in every module of the worker that imports it.

    Args:
        monkeypatch: Puts DBOS back after the test.
        double: What stands in for it.
    """
    readers = [
        module
        for module in vars(dbos_worker).values()
        if isinstance(module, ModuleType) and hasattr(module, "DBOS")
    ]
    assert readers
    for module in readers:
        monkeypatch.setattr(module, "DBOS", double)
