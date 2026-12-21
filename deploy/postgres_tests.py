"""The PostgreSQL pytest tests CI runs on a change to ``packages/`` (#986, ci.yml ``postgres``).

A pytest plugin: ``PYTHONPATH=deploy uv run pytest --integration -m "integration and not eval"
-p postgres_tests``. Of the integration tests (``tests/fixtures/integration.py``) it keeps those
whose ``integration`` marker names only ``SERVICES``. That is every test of PostgreSQL alone or
with ParadeDB's ``pg_search``: the adapter contract suites' PostgreSQL cases, the move to
PostgreSQL, DBOS, the API tests on PostgreSQL. It deselects the rest: other servers, PgBouncer,
Supabase, and tests that name no variable (Docker, the network). Every variable in ``SERVICES`` must
be set, so none of the kept tests can be skipped for want of its service, and a run that keeps no
test is an error. See docs/decisions/postgres-on-prs.md.
"""

import os
from collections.abc import Iterable

import pytest

MARKER = "integration"
SERVICES = frozenset({"EXACTDOCS_TEST_POSTGRES_URL", "EXACTDOCS_TEST_PG_SEARCH"})
"""What the job's ParadeDB service container provides (``EXACTDOCS_TEST_PG_SEARCH=1``)."""
KEPT = pytest.StashKey[int]()
"""How many tests the run kept, for the summary."""


def needs(item: pytest.Item) -> frozenset[str]:
    """The variables an integration test's markers name.

    Args:
        item: A collected test.

    Returns:
        Their names; empty for a test that is not an integration test or names none.
    """
    return frozenset(name for mark in item.iter_markers(MARKER) for name in mark.args)


def wanted(variables: Iterable[str]) -> bool:
    """Whether an integration test that needs ``variables`` runs on the job's ParadeDB alone.

    Args:
        variables: What its markers name.

    Returns:
        ``True`` when it names at least one variable, and only ``SERVICES``.
    """
    names = frozenset(variables)
    return bool(names) and names <= SERVICES


def pytest_configure(config: pytest.Config) -> None:
    """Refuse to start without every service variable: a kept test would be skipped.

    Raises:
        pytest.UsageError: A variable of ``SERVICES`` is unset or empty.
    """
    if unset := sorted(name for name in SERVICES if not os.environ.get(name)):
        message = f"postgres_tests: set {', '.join(unset)}"
        raise pytest.UsageError(message)
    config.stash[KEPT] = 0


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Deselect every test but the PostgreSQL integration tests.

    Raises:
        pytest.UsageError: No test is left.
    """
    kept = [item for item in items if wanted(needs(item))]
    if dropped := [item for item in items if not wanted(needs(item))]:
        config.hook.pytest_deselected(items=dropped)
    items[:] = kept
    if not kept:
        message = "postgres_tests: no PostgreSQL integration test was selected"
        raise pytest.UsageError(message)
    config.stash[KEPT] = len(kept)


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter, config: pytest.Config
) -> None:
    """Say how many tests the plugin kept."""
    terminalreporter.write_sep(
        "=", f"{config.stash.get(KEPT, 0)} PostgreSQL integration tests selected (postgres_tests)"
    )
