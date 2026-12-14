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
API_LIBRARY: Final[str] = "/fixture/docs-api"
"""Listing library with the API articles only: hits for ``token``, none for ``snake_case``."""
REFERENCE_LIBRARY: Final[str] = "/fixture/docs-reference"
"""Listing library with the reference articles only: hits for ``snake_case``, none for ``token``."""
LISTING_TEXT: Final[dict[str, tuple[str, str]]] = {
    API_LIBRARY: ("Docs Reference Guide", "Endpoints"),
    # The line break shows whether the listing still flattens untrusted text.
    REFERENCE_LIBRARY: ("Fixture Docs API Notes", "Fictional\n  guide"),
    f"/{REPO_PATH.as_posix()}": ("Fixture Docs API", "Full documentation"),
}
"""Title and description per library, chosen so each name below matches them at different tiers."""
RESOLVE_CASES: Final[dict[str, dict[str, str]]] = {
    f"resolve-library-id-{case}": {"libraryName": name, "query": query}
    for case, name, query in (
        ("none-name", "quasar", ""),
        ("none-query", "quasar", "snake_case"),
        ("one-name", "docsrepo", ""),
        ("one-query", "docsrepo", "snake_case"),
        ("many-name", "docs", ""),
        ("many-query", "docs", "snake_case"),
        # Rules 1 to 6 in order: the better name has fewer hits, or the IDs sort the other way.
        ("id", API_LIBRARY, "snake_case"),
        ("description", "guide", "snake_case"),
        ("part", "docs-api", "snake_case"),
        ("hits", "docs-reference", "token"),
        ("closer", "docs-reference", ""),
        ("closer-with-fewer-hits", "docs-reference", "api"),
        ("count", "docs", "token"),
        # The part tier: words from the ID and the title, then a substring of the full ID only.
        ("words", "guide fixture", ""),
        ("substring", "fixture/docs-ref", ""),
        # Every stop word, in either case, around the one word that matches.
        ("stop-every", "The fictional DOCS doc documentation library lib sdk api", ""),
        ("stop-sdk", "docs-reference sdk", ""),
    )
}
"""Match counts, ranking rules 1 to 6, each name tier, and names that need stop words dropped.

Rule 7, the ID as the last tie-break, has no case: the names reach the ranking sorted by ID.
"""
LINE_WIDTH: Final[int] = 320
"""Longest one-line change the comparison prints whole; longer text is shown as a diff."""
ENUM_NAMES: Final[dict[str, tuple[str, ...]]] = {
    "catalog": ("RefKind", "TagMatch", "VersionOrigin"),
    "ingestion": ("RefKind", "VersionOrigin"),
    "retrieval": ("TagMatch",),
}
"""Enums whose module names disambiguate public schema components."""
