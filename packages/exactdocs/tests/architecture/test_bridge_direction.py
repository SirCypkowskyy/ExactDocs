"""Flat or packaged bootstrap bridges point one way: see docs/architecture/domains.md.

A bridge class implements the consumer's driven port (it imports the consumer's `models` or
`ports.driven`) by calling the provider's driving port (it imports the provider's `ports.driving`
or `dtos`). The allowed edges, consumer -> provider, follow the dependency order
catalog < retrieval < ingestion, which also rules out cycles.
"""

from graphlib import TopologicalSorter
from pathlib import PurePosixPath

import pytest

from archcheck import parse, read_sources
from archcheck.constants import BRIDGE_CLASSES, BRIDGE_DIRECTIONS
from archcheck.report import analyze


def bridge_edges(source: str) -> dict[str, set[tuple[str, str]]]:
    """Read the same class-level evidence in fixtures and production."""
    module = parse(PurePosixPath("exactdocs/bootstrap/bridges.py"), source)
    return {
        name: {(consumer, provider) for consumer, provider in pairs}
        for name, pairs in analyze([module]).bridges.items()
    }


@pytest.fixture(scope="module")
def observed():
    result = analyze(read_sources())
    errors = [
        d
        for d in result.diagnostics
        if d.rule.startswith("bridge-") or d.rule == "duplicate-bridge"
    ]
    assert not errors, errors
    return result.bridges


def test_every_bridge_points_from_a_consumer_to_a_provider_that_is_allowed(observed) -> None:
    assert set(observed) == BRIDGE_CLASSES
    actual = {(c, p) for pairs in observed.values() for c, p in pairs}
    assert actual == BRIDGE_DIRECTIONS
    graph = TopologicalSorter()
    for consumer, provider in actual:
        graph.add(consumer, provider)
    graph.prepare()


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
