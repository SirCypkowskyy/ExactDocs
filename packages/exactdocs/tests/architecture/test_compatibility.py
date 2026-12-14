"""Small regressions that aggregate retrieval metrics and AST comparisons miss."""

import copy
import importlib
import json
from enum import Enum

import pytest
import yaml

from archcompare import differences
from archcompare.constants import ENUM_NAMES, ROOT
from archcompare.diff import allowance, permits
from archcompare.snapshot import commit, extract, pair, snapshot
from fixture_repo import build


@pytest.fixture(scope="module")
def fixture_repo(tmp_path_factory: pytest.TempPathFactory):
    return build(tmp_path_factory.mktemp("comparison") / "fixture")


@pytest.fixture(scope="module")
def observed(tmp_path_factory: pytest.TempPathFactory, fixture_repo):
    """Change one constant in a second extraction of the same revision."""
    root = tmp_path_factory.mktemp("comparison")
    sha = commit("HEAD")
    first = extract(sha, root / "base")
    second = extract(sha, root / "head")
    path = second / "packages/exactdocs-kernel/src/exactdocs_kernel/constants.py"
    source = path.read_text()
    original = 'CLAMPED: Final[str] = "'
    assert source.count(original) == 1
    path.write_text(source.replace(original, original + "Changed. "))
    return pair(first, second, fixture_repo)


def test_snapshot_contains_no_fixture_path(observed, fixture_repo) -> None:
    for result in observed:
        payload = json.dumps(result)
        assert fixture_repo.as_uri() not in payload
        assert str(fixture_repo) not in payload


def test_a_kernel_text_change_reaches_named_mcp_tool_definitions(observed) -> None:
    before, after = observed
    changes = differences(before, after)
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
    (file,) = (f for f in adapters.rglob("*.py") if "class C7SearchResponse(" in f.read_text())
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
    file = root / "packages/exactdocs/src/exactdocs/bootstrap/container.py"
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


def test_resolve_library_listings_cover_name_and_query_ranking(observed) -> None:
    calls = observed[0]["mcp"]["calls"]
    assert len(observed[0]["queries"]) == 57
    assert len(calls) == 9
    api, reference = "/fixture/docs-api", "/fixture/docs-reference"
    for mode, ranked in (("name", [api, reference]), ("query", [reference, api])):
        for case, ids in (("none", []), ("one", [reference]), ("many", ranked)):
            result = calls[f"resolve-library-id-{case}-{mode}"]
            assert result["structured"] is None
            notice, listing = result["content"]
            assert notice["type"] == listing["type"] == "text"
            assert notice["text"].startswith("Untrusted external content:")
            assert [
                line.removeprefix("- Context7-compatible library ID: ")
                for line in listing["text"].splitlines()
                if line.startswith("- Context7-compatible library ID: ")
            ] == ids
            if not ids:
                assert listing["text"] == "No libraries found matching the provided name."


def test_a_shorter_separator_changes_only_the_two_multi_match_listings(
    observed, fixture_repo, tmp_path
) -> None:
    source = extract(commit("HEAD"), tmp_path / "source")
    file = source / "packages/exactdocs/src/exactdocs/retrieval/adapters/driving/_docs_text.py"
    original = file.read_text()
    assert original.count("----------") == 1
    file.write_text(original.replace("----------", "---------"))
    changes = differences(observed[0], snapshot(source, fixture_repo))
    assert [change.partition(": ")[0] for change in changes] == [
        "mcp.calls.resolve-library-id-many-name.content[1].text",
        "mcp.calls.resolve-library-id-many-query.content[1].text",
    ]
    assert not permits(changes, None, None)
