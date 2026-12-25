"""Small regressions that aggregate retrieval metrics and AST comparisons miss."""

import copy
import importlib
import json
from enum import Enum

import pytest
import yaml

from archcompare import differences
from archcompare.constants import (
    API_LIBRARY,
    ENUM_NAMES,
    REFERENCE_LIBRARY,
    RESOLVE_CASES,
    ROOT,
    TOOL_CALLS,
)
from archcompare.diff import allowance, changed_lines, permits
from archcompare.snapshot import commit, extract, pair, snapshot
from fixture_import import LIBRARY
from fixture_repo import build

LISTINGS = {
    "none-name": [],
    "none-query": [],
    "one-name": [LIBRARY],
    "one-query": [LIBRARY],
    "many-name": [API_LIBRARY, REFERENCE_LIBRARY, LIBRARY],
    "many-query": [REFERENCE_LIBRARY, LIBRARY, API_LIBRARY],
    "id": [API_LIBRARY, LIBRARY, REFERENCE_LIBRARY],
    "description": [API_LIBRARY, REFERENCE_LIBRARY],
    "part": [API_LIBRARY, REFERENCE_LIBRARY, LIBRARY],
    "hits": [API_LIBRARY, REFERENCE_LIBRARY],
    "closer": [REFERENCE_LIBRARY, API_LIBRARY],
    "closer-with-fewer-hits": [REFERENCE_LIBRARY, API_LIBRARY],
    "count": [LIBRARY, API_LIBRARY, REFERENCE_LIBRARY],
    "words": [API_LIBRARY],
    "substring": [REFERENCE_LIBRARY],
    "stop-every": [REFERENCE_LIBRARY],
    "stop-sdk": [API_LIBRARY, REFERENCE_LIBRARY],
}
"""Library IDs each resolve-library-id case lists, best first."""


@pytest.fixture(scope="module")
def fixture_repo(tmp_path_factory: pytest.TempPathFactory):
    return build(tmp_path_factory.mktemp("comparison") / "fixture")


@pytest.fixture(scope="module")
def observed(tmp_path_factory: pytest.TempPathFactory, fixture_repo):
    """Change one constant and the listing separator in a second extraction of the same revision."""
    root = tmp_path_factory.mktemp("comparison")
    sha = commit("HEAD")
    first = extract(sha, root / "base")
    second = extract(sha, root / "head")
    clamped = 'CLAMPED: Final[str] = "'
    for file, original, changed in (
        ("exactdocs-kernel/src/exactdocs_kernel/constants.py", clamped, clamped + "Changed. "),
        ("exactdocs/src/exactdocs/retrieval/adapters/driving/_docs_text.py", "-" * 10, "-" * 9),
    ):
        path = second / "packages" / file
        source = path.read_text()
        assert source.count(original) == 1
        path.write_text(source.replace(original, changed))
    return pair(first, second, fixture_repo)


def test_snapshot_contains_no_fixture_path(observed, fixture_repo) -> None:
    for result in observed:
        payload = json.dumps(result)
        assert fixture_repo.as_uri() not in payload
        assert str(fixture_repo) not in payload


def test_a_kernel_text_change_reaches_named_mcp_tool_definitions(observed) -> None:
    before, after = observed
    # The listings changed by the shorter separator have their own test below.
    changes = [c for c in differences(before, after) if not c.startswith("mcp.calls.")]
    assert changes
    assert all(c.startswith("mcp.definitions.") and "description" in c for c in changes)
    assert any("search_docs" in c and "Changed." in c for c in changes)


def test_changed_packed_text_is_visible_when_rankings_stay_identical(observed) -> None:
    queries = observed[0]["queries"]
    key = next(name for name, row in queries.items() if row["packed"]["sections"])
    original = queries[key]
    changed = copy.deepcopy(original)
    changed["packed"]["sections"][0]["content"] += "!"
    assert original["ranked"] == changed["ranked"]
    (change,) = differences({key: original}, {key: changed})
    assert change.startswith(f"{key}.packed.sections[0].content:")


def test_a_non_enum_component_rename_reaches_the_capture(observed, tmp_path) -> None:
    source = extract(commit("HEAD"), tmp_path / "source")
    adapters = source / "packages/exactdocs/src/exactdocs/retrieval/adapters/driving"
    files = [f for f in adapters.rglob("*.py") if "C7SearchResponse" in f.read_text()]
    for file in files:
        file.write_text(file.read_text().replace("C7SearchResponse", "RenamedSearchResponse"))
    before = observed[0]
    after = snapshot(source, build(tmp_path / "other-fixture"))
    fields = {d.partition(": ")[0] for d in differences(before, after)}
    assert "openapi.components.schemas.C7SearchResponse" in fields
    assert "openapi.components.schemas.RenamedSearchResponse" in fields
    assert all(field.startswith("openapi") for field in fields)
    # An intentional change to the same rendered text must be approvable in both directories.
    approvals = []
    for captured in (before, after):
        call = captured["mcp"]["calls"]["list_libraries"]
        changed = copy.deepcopy(call)
        changed["content"][0]["text"] += "!"
        approvals.append(allowance(differences(call, changed)))
    assert approvals[0]["sha256"] == approvals[1]["sha256"]


def test_only_a_fresh_explanation_of_the_exact_change_can_pass() -> None:
    changes = differences({"x": 1}, {"x": 2})
    request = allowance(changes)
    assert not permits(changes, None, request)
    request["reason"] = "The maximum is now two."
    assert permits(changes, None, request)
    assert not permits(changes, request, request)
    assert not permits(differences({"x": 1}, {"x": 3}), None, request)
    assert not permits([*changes, "y: added"], None, request)
    assert not permits([], None, request)
    assert permits([], request, request)


def test_query_comparison_requires_every_result_in_order() -> None:
    rows = [{"id": "a", "score": 1}, {"id": "b"}]
    for changed in [rows[::-1], rows[:1], rows * 2, [{"id": "a", "score": True}, rows[1]]]:
        assert differences({"queries": rows}, {"queries": changed})


def test_openapi_enum_components_keep_their_public_names() -> None:
    schema = ROOT / "web/openapi.json"
    components = json.loads(schema.read_text())["components"]["schemas"]
    for domain, names in ENUM_NAMES.items():
        module = importlib.import_module(f"exactdocs.{domain}.models")
        for name in names:
            enum = getattr(module, name)
            assert issubclass(enum, Enum)
            assert enum.__module__ == module.__name__
            assert enum.__qualname__ == name
            assert f"exactdocs__{domain}__models__{name}" in components


def test_no_openapi_schema_key_names_a_private_module() -> None:
    components = json.loads((ROOT / "web/openapi.json").read_text())["components"]["schemas"]
    # ``___`` is a private module segment: pin the type's module in ENUM_NAMES, as for TagMatch
    assert [key for key in components if "___" in key] == []


def test_resources_cover_source_relative_locations_and_migration_code(observed) -> None:
    result = observed[0]
    assert set(result["paths"]) == {"migrations", "web", "skill"}
    assert result["paths"]["skill"] in result["resources"]
    directory = result["paths"]["migrations"]
    assert any(
        p.startswith(directory + "/versions/") and p.endswith(".py") for p in result["resources"]
    )


def test_an_import_failure_is_a_named_probe_error(tmp_path) -> None:
    root = extract(commit("HEAD"), tmp_path / "source")
    file = root / "packages/exactdocs/src/exactdocs/bootstrap/container/__init__.py"
    file.write_text('raise ImportError("the container moved")')
    assert snapshot(root, tmp_path) == {"probe_error": "the container moved"}


def test_required_comparison_has_full_history_and_both_pr_revisions() -> None:
    jobs = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())["jobs"]
    assert "lint" in jobs["python"]["needs"]
    steps = jobs["lint"]["steps"]
    checkout = next(s for s in steps if s.get("uses", "").startswith("actions/checkout"))
    assert checkout["with"]["fetch-depth"] == 0
    check = next(s for s in steps if "compare_revisions.py" in s.get("run", ""))
    assert "pull_request" in check["if"]
    assert "github.base_ref != 'main'" in check["if"]
    inputs = set(check["env"].values())
    assert "${{ github.event.pull_request.base.sha }}" in inputs
    assert "${{ github.event.pull_request.head.sha }}" in inputs


def test_resolve_library_listings_come_in_the_ranked_order(observed) -> None:
    calls = observed[0]["mcp"]["calls"]
    cases = {f"resolve-library-id-{case}": ids for case, ids in LISTINGS.items()}
    assert set(cases) == set(RESOLVE_CASES)
    assert set(calls) == set(TOOL_CALLS) | set(cases)
    for case, ids in cases.items():
        result = calls[case]
        assert result["structured"] is None
        notice, listing = result["content"]
        assert notice["type"] == listing["type"] == "text"
        assert notice["text"].startswith("Untrusted external content:")
        entries = listing["text"].split("\n----------\n")
        marker = "- Context7-compatible library ID: "
        assert [
            line.removeprefix(marker)
            for entry in entries
            for line in entry.splitlines()
            if line.startswith(marker)
        ] == ids, case
        if not ids:
            assert listing["text"] == "No libraries found matching the provided name."
            continue
        for library, entry in zip(ids, entries, strict=True):
            # Only the API library has more versions than a listing shows.
            assert entry.endswith("(and 1 more)\n- Source: file:///exactdocs-fixture") == (
                library == API_LIBRARY
            )
            if library == REFERENCE_LIBRARY:
                assert "\n- Description: Fictional guide\n" in entry


def test_a_shorter_separator_changes_exactly_the_multi_match_listings(observed) -> None:
    before, after = observed
    several = sorted(f"resolve-library-id-{case}" for case, ids in LISTINGS.items() if len(ids) > 1)
    shown = [
        change
        for change in differences(before, after, show=changed_lines)
        if not change.startswith("mcp.definitions.")
    ]
    assert [change.partition(":")[0] for change in shown] == [
        f"mcp.calls.{case}.content[1].text" for case in several
    ]
    for case, change in zip(several, shown, strict=True):
        old = before["mcp"]["calls"][case]["content"][1]["text"]
        new = after["mcp"]["calls"][case]["content"][1]["text"]
        assert new == old.replace("\n" + "-" * 10 + "\n", "\n" + "-" * 9 + "\n") != old
        # The printed change is the separator line itself, not the start of a long listing.
        assert f"\n-{'-' * 10 + '\n'!r}\n+{'-' * 9 + '\n'!r}\n" in change


def test_a_change_to_line_endings_alone_is_still_printed() -> None:
    assert changed_lines("a\nb\n", "a\nb").endswith("\n-'b\\n'\n+'b'")
    assert "\n-'a\\r\\n'\n+'a\\n'\n" in changed_lines("a\r\nb", "a\nb")
    assert changed_lines("a", "b") == "'a' -> 'b'"
    assert changed_lines(1, "1") == "1 -> '1'"
    (change,) = differences({"x": "a\nb\n"}, {"x": "a\nb"}, show=changed_lines)
    assert change.startswith("x: \n--- base\n+++ head\n")
