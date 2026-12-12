"""Bridge evidence belongs to a class, even when several share one file."""

import ast
from collections.abc import Iterator

from archcheck._finding import Finding
from archcheck._index import Index
from archcheck._statements import statements
from archcheck.constants import BRIDGE_CLASSES, BRIDGE_DIRECTIONS, BRIDGE_ROOT
from archcheck.module import Module


def _side(target: str) -> tuple[str, str] | None:
    """Identify consumer or provider evidence.

    Args:
        target: Qualified reference at its public boundary or its resolved definition.

    Returns:
        The domain and side for a recognized reference.
    """
    match target.split("."):
        case ["exactdocs", domain, "ports", "driven", *_] | ["exactdocs", domain, "models", *_]:
            return domain, "consumer"
        case ["exactdocs", domain, "ports", "driving", *_] | ["exactdocs", domain, "dtos", *_]:
            return domain, "provider"
    return None


def bridges(module: Module, index: Index) -> Iterator[tuple[str, list[list[str]], list[Finding]]]:
    """Group each bridge's referenced roles and report prohibited directions.

    Args:
        module: Bootstrap source.
        index: Imports of all modules.

    Yields:
        Bridge class, edges and diagnostics.
    """
    if not module.name.startswith("exactdocs.bootstrap."):
        return
    inside = module.name == BRIDGE_ROOT or module.name.startswith(BRIDGE_ROOT + ".")
    for node in statements(module.tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if not inside and not _implements_port(node):
            continue
        evidence = {_side(ref) or _side(index.resolve(ref)) for _, ref in index.uses(module, node)}
        consumers = {item[0] for item in evidence if item and item[1] == "consumer"}
        providers = {item[0] for item in evidence if item and item[1] == "provider"}
        edges = {(c, p) for c in consumers for p in providers if c != p}
        if not inside and not edges and node.name not in BRIDGE_CLASSES:
            continue
        findings = []
        if not inside or not edges:
            findings.append(
                Finding(
                    path=str(module.path),
                    line=node.lineno,
                    rule="bridge-location" if not inside else "bridge-unresolved",
                    symbol=node.name,
                )
            )
        for consumer, provider in edges - BRIDGE_DIRECTIONS:
            findings.append(
                Finding(
                    path=str(module.path),
                    line=node.lineno,
                    rule="bridge-direction",
                    symbol=f"{node.name}:{consumer}->{provider}",
                )
            )
        yield node.name, [list(edge) for edge in sorted(edges)], findings


def _implements_port(node: ast.ClassDef) -> bool:
    """Distinguish a registered implementation from incidental type references.

    Args:
        node: Candidate implementation.

    Returns:
        Whether the class is registered or documents a driven implementation.
    """
    return node.name in BRIDGE_CLASSES or ".ports.driven." in (ast.get_docstring(node) or "")
