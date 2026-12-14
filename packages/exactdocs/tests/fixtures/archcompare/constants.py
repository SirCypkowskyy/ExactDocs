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
API: Final[str] = "/fixture/docs-api"
"""Listing library with the API articles only: hits for ``token``, none for ``snake_case``."""
REFERENCE: Final[str] = "/fixture/docs-reference"
"""Listing library with the reference articles only: hits for ``snake_case``, none for ``token``."""
RESOLVE_CASES: Final[dict[str, dict[str, str]]] = {
    f"resolve-library-id-{case}": {"libraryName": name, "query": query}
    for case, name, query in (
        ("none-name", "quasar", ""),
        ("none-query", "quasar", "snake_case"),
        ("one-name", "docs-reference", ""),
        ("one-query", "docs-reference", "snake_case"),
        ("many-name", "docs", ""),
        ("many-query", "docs", "snake_case"),
        # One pair per ranking rule: the better name has no hits, or the IDs sort the other way.
        ("id", API, "snake_case"),
        ("description", "guide", "snake_case"),
        ("part", "docs-api", "snake_case"),
        ("hits", "atlas", "token"),
        ("closer", "atlas", ""),
        ("count", "docs", "token"),
        ("words", "guide atlas", ""),
        ("substring", "refer", ""),
        # Each matches only once its stop words are dropped.
        ("stop-docs", "fictional docs", ""),
        ("stop-sdk", "docs-reference sdk", ""),
    )
}
"""Match counts, one case per ranking rule and name tier, and names that need stop words dropped."""
LINE_WIDTH: Final[int] = 320
"""Longest one-line change the comparison prints whole; longer text is shown as a diff."""
ENUM_NAMES: Final[dict[str, tuple[str, ...]]] = {
    "catalog": ("RefKind", "TagMatch", "VersionOrigin"),
    "ingestion": ("RefKind", "VersionOrigin"),
    "retrieval": ("TagMatch",),
}
"""Enums whose module names disambiguate public schema components."""
