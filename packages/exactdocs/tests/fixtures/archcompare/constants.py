"""Contracts shared by the snapshot process, comparison and compatibility tests."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from fixture_repo import REPO_PATH

FIXTURES: Final[Path] = Path(__file__).resolve().parents[1]
"""Test tooling shared by both revisions."""
PACKAGE: Final[Path] = FIXTURES.parents[1]
"""Application package containing the retrieval dataset."""
ROOT: Final[Path] = PACKAGE.parents[1]
"""Checkout from which to read committed objects."""
FIXTURE_URI: Final[str] = "file:///exactdocs-fixture"
"""Stable source URL in structured responses and their rendered text."""
SNAPSHOT: Final[str] = "snapshot.json"
"""Output filename within each isolated run."""
ALLOWANCE: Final[str] = "packages/exactdocs/tests/fixtures/archcompare/intentional-change.json"
"""A reviewed explanation and exact digest of the differences introduced by one PR."""
EPOCH: Final[datetime] = datetime(2026, 1, 1, tzinfo=UTC)
"""First instant of the deterministic import clock."""
TOOL_CALLS: Final[dict[str, dict[str, str]]] = {
    "list_libraries": {},
    "search_docs": {"library": f"/{REPO_PATH.as_posix()}", "query": "snake_case"},
    "query-docs": {"libraryId": f"/{REPO_PATH.as_posix()}/v1.3.0", "query": "snake_case"},
}
"""Representative model-free calls against one local fixture."""
RESOLVE_CASES: Final[dict[str, dict[str, str]]] = {
    f"resolve-library-id-{case}-{mode}": {"libraryName": name, "query": query}
    for case, name in (("none", "quasar"), ("one", "docs-reference"), ("many", "docs"))
    for mode, query in (("name", ""), ("query", "snake_case"))
}
"""Match counts with name ranking alone and with default-version hits."""
ENUM_NAMES: Final[dict[str, tuple[str, ...]]] = {
    "catalog": ("RefKind", "TagMatch", "VersionOrigin"),
    "ingestion": ("RefKind", "VersionOrigin"),
    "retrieval": ("TagMatch",),
}
"""Enums whose module names disambiguate public schema components."""
