"""The packages of ``exactdocs.bootstrap`` import each other in one direction (#922).

A node of the graph is one of bootstrap's top-level modules (``settings``, ``container``...) or
one of its subpackages (``serving``, ``network``...), with everything below it. A subpackage's
``constants`` and ``kinds`` modules are nodes of their own: they hold the values the settings
and the other subpackages read (docs/decisions/bootstrap-constants.md), and the classes those
values are made of, so reading one is not reading the package's code. Imports inside a node do
not count; an edge from a node to another is any import, or a name resolved through a facade.

A cycle means none of its packages can be read, tested or moved without the others, and an
import added to the ``__init__.py`` of one of them can turn it into an import error.
"""

from collections.abc import Iterable
from pathlib import PurePosixPath

from archcheck import Index, Module, parse, read_sources
from archcheck.dependencies import edges

BOOTSTRAP = "exactdocs.bootstrap"
DATA = frozenset({"constants", "kinds"})
"""Modules of a subpackage that are a node of their own: the values others read."""
ROOT = "packages/exactdocs/src/exactdocs/bootstrap"

type Graph = dict[str, dict[str, set[str]]]
"""Each node's edges: the node it imports, with the ``module -> target`` imports behind it."""


def node(name: str) -> str | None:
    """Name the node a module belongs to, or ``None`` outside the subpackages and modules."""
    parts = name.split(".")
    if parts[:2] != BOOTSTRAP.split(".") or len(parts) < 3:
        return None
    if len(parts) > 3 and parts[3] in DATA:
        return ".".join(parts[2:4])
    return parts[2]


def package_graph(modules: list[Module]) -> Graph:
    """Collect the edges between nodes, each with the imports that make it."""
    index = Index(modules)
    graph: Graph = {}
    for module in modules:
        if (source := node(module.name)) is None:
            continue
        direct, resolved, _ = edges(module, index)
        for target in direct | resolved:
            if (other := node(target)) is not None and other != source:
                graph.setdefault(source, {}).setdefault(other, set()).add(
                    f"{module.name} -> {target}"
                )
    return graph


def cycles(graph: Graph) -> list[list[str]]:
    """Find each set of nodes that reach one another (Tarjan's strongly connected components)."""
    order: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    found: list[list[str]] = []

    def visit(name: str) -> None:
        """Number ``name``, visit what it imports and close its component when it is the root."""
        order[name] = low[name] = len(order)
        stack.append(name)
        for other in graph.get(name, {}):
            if other not in order:
                visit(other)
                low[name] = min(low[name], low[other])
            elif other in stack:
                low[name] = min(low[name], order[other])
        if low[name] == order[name]:
            component = [stack.pop()]
            while component[-1] != name:
                component.append(stack.pop())
            if len(component) > 1:
                found.append(sorted(component))

    for name in sorted(graph):
        if name not in order:
            visit(name)
    return sorted(found)


def explain(graph: Graph, loops: Iterable[list[str]]) -> str:
    """List the imports between the nodes of each loop, for the failure message."""
    lines = []
    for loop in loops:
        lines.append("loop: " + ", ".join(loop))
        lines.extend(
            f"  {source} -> {target}: {sorted(graph[source][target])[:3]}"
            for source in loop
            for target in sorted(set(graph.get(source, {})) & set(loop))
        )
    return "\n".join(lines)


def loops_in(files: dict[str, str]) -> list[list[str]]:
    """Find the loops among fixture modules, given by path below bootstrap."""
    return cycles(package_graph([parse(PurePosixPath(f"{ROOT}/{p}"), s) for p, s in files.items()]))


def test_the_bootstrap_packages_import_each_other_in_one_direction() -> None:
    graph = package_graph(read_sources(exclude=frozenset()))
    assert {"container", "settings", "serving", "network", "indexes.constants"} <= set(graph)
    loops = cycles(graph)
    assert not loops, explain(graph, loops)


def test_a_loop_through_any_module_of_two_packages_is_found() -> None:
    files = {
        "__init__.py": "",
        "container.py": "from exactdocs.bootstrap.serving.meter import Meter\n",
        "serving/__init__.py": "",
        "serving/meter.py": "class Meter: ...\n",
        "serving/probes.py": "from exactdocs.bootstrap.container import Container\n",
    }
    assert loops_in(files) == [["container", "serving"]]
    files["serving/probes.py"] = "from exactdocs.bootstrap.serving.meter import Meter\n"
    assert loops_in(files) == []


def test_a_loop_is_found_through_a_third_package_and_a_facade() -> None:
    files = {
        "__init__.py": "",
        "settings.py": "from exactdocs.bootstrap.network import resolve\nclass Settings: ...\n",
        "network/__init__.py": (
            "from exactdocs.bootstrap.network.outbound import resolve\n__all__ = ['resolve']\n"
        ),
        "network/outbound.py": "def resolve() -> None: ...\n",
        "network/clients.py": "from exactdocs.bootstrap.ai.models import Model\n",
        "ai/__init__.py": "",
        "ai/models.py": "from exactdocs.bootstrap.settings import Settings\nclass Model: ...\n",
    }
    assert loops_in(files) == [["ai", "network", "settings"]]


def test_constants_and_kinds_are_nodes_of_their_own() -> None:
    files = {
        "__init__.py": "",
        "settings.py": "from exactdocs.bootstrap.indexes.constants import Kind\n",
        "indexes/__init__.py": "",
        "indexes/kinds.py": "class Kind: ...\n",
        "indexes/constants.py": "from exactdocs.bootstrap.indexes.kinds import Kind\n",
        "indexes/backends.py": "from exactdocs.bootstrap.settings import Settings\n",
    }
    assert loops_in(files) == []
    files["indexes/kinds.py"] = "from exactdocs.bootstrap.indexes.backends import Backends\n"
    assert loops_in(files) == [["indexes", "indexes.constants", "indexes.kinds", "settings"]]
