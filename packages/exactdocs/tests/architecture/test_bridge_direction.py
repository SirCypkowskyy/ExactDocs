"""Bootstrap bridges point one way: see docs/architecture/domains.md.

A bridge class implements the consumer's driven port (it imports the consumer's `models` or
`ports.driven`) by calling the provider's driving port (it imports the provider's `ports.driving`
or `dtos`). The allowed edges, consumer -> provider, follow the dependency order
catalog < retrieval < ingestion, which also rules out cycles.

In the package a bridge is filed under its consumer (`bridges/_retrieval/`, `bridges/_usage.py`).
One that serves several consumers sits beside the groups.
"""

from graphlib import TopologicalSorter
from pathlib import PurePosixPath

import pytest

from archcheck import parse, read_sources
from archcheck.constants import BRIDGE_DIRECTIONS, BRIDGE_ROOT
from archcheck.report import analyze


def bridge_edges(source: str) -> dict[str, set[tuple[str, str]]]:
    """Read the same class-level evidence in fixtures and production."""
    module = parse(PurePosixPath("exactdocs/bootstrap/bridges/_retrieval/_bridge.py"), source)
    return {
        name: {(consumer, provider) for consumer, provider in pairs}
        for name, pairs in analyze([module]).bridges.items()
    }


@pytest.fixture(scope="module")
def observed():
    modules = read_sources()
    package = next(module for module in modules if module.name == BRIDGE_ROOT)
    assert package.exports
    result = analyze(modules)
    assert set(result.bridges) == set(package.exports)
    errors = [
        d
        for d in result.diagnostics
        if d.rule.startswith("bridge-") or d.rule == "duplicate-bridge"
    ]
    assert not errors, errors
    return result.bridges


def test_every_bridge_points_from_a_consumer_to_a_provider_that_is_allowed(observed) -> None:
    actual = {(c, p) for pairs in observed.values() for c, p in pairs}
    assert actual == BRIDGE_DIRECTIONS
    graph = TopologicalSorter()
    for consumer, provider in actual:
        graph.add(consumer, provider)
    graph.prepare()


def test_each_bridge_points_only_where_allowed(observed) -> None:
    for bridge, pairs in observed.items():
        edges = {(consumer, provider) for consumer, provider in pairs}
        assert edges, f"{bridge} names no consumer or no provider"
        assert edges <= BRIDGE_DIRECTIONS, bridge


def test_the_catalog_bridge_is_read_as_retrieval_to_catalog(observed) -> None:
    assert observed["CatalogSearchableVersions"] == [["retrieval", "catalog"]]


@pytest.mark.parametrize(
    ("consumer", "provider"),
    [("catalog", "retrieval"), ("retrieval", "ingestion"), ("catalog", "ingestion")],
)
def test_a_bridge_against_the_direction_is_caught(consumer: str, provider: str) -> None:
    source = (
        f"from exactdocs.{consumer}.models import Wanted\n"
        f"from exactdocs.{provider}.ports.driving import Offered\n\n"
        "class Bridge:\n    wanted: Wanted\n    offered: Offered\n"
    )

    (found,) = bridge_edges(source).values()

    assert found == {(consumer, provider)}
    assert not found <= BRIDGE_DIRECTIONS


@pytest.mark.parametrize(
    ("path", "consumers", "misfiled"),
    [
        ("bridges/_retrieval/_bridge.py", ["retrieval"], False),
        ("bridges/_retrieval.py", ["retrieval"], False),
        ("bridges/_retrieval/_bridge.py", ["ingestion"], True),
        ("bridges/_retrieval/_bridge.py", ["ingestion", "retrieval"], True),
        ("bridges/_bridge.py", ["retrieval"], True),
        ("bridges/_bridge.py", ["ingestion", "retrieval"], False),
    ],
)
def test_a_bridge_is_filed_under_its_only_consumer(
    path: str, consumers: list[str], misfiled: bool
) -> None:
    wanted = "".join(f"from exactdocs.{c}.models import Wanted as {c.title()}\n" for c in consumers)
    fields = "".join(f"    {c}: {c.title()}\n" for c in consumers)
    source = (
        f"{wanted}from exactdocs.catalog.ports.driving import Offered\n\n"
        f"class Bridge:\n{fields}    offered: Offered\n"
    )
    module = parse(PurePosixPath("packages/exactdocs/src/exactdocs/bootstrap") / path, source)

    found = {d.rule for d in analyze([module]).diagnostics if d.rule.startswith("bridge-")}

    assert found == ({"bridge-consumer"} if misfiled else set())


def test_a_new_export_cannot_move_outside_the_bridge_package() -> None:
    root = PurePosixPath("exactdocs/bootstrap")
    package = parse(
        root / "bridges/__init__.py",
        'from exactdocs.bootstrap.other import NewBridge\n__all__ = ["NewBridge"]\n',
    )
    other = parse(root / "other.py", "class NewBridge: pass\n")

    assert any(
        d.rule == "bridge-location" and d.symbol == "NewBridge"
        for d in analyze([package, other]).diagnostics
    )
