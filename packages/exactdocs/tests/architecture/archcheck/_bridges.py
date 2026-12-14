"""Bridge evidence belongs to a class, even when several share one file."""

import ast
from collections.abc import Iterator

from archcheck._index import Index
from archcheck._layout import Layout
from archcheck._statements import statements
from archcheck.constants import BRIDGE_DIRECTIONS, BRIDGE_ROOT
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def _side(target: str) -> tuple[str, str] | None:
    """Identify consumer or provider evidence.

    Args:
        target: Qualified reference at its public boundary or its resolved definition.

    Returns:
        The domain and side for a recognized reference.
    """
    location = Layout.parse(target)
    if location.root != "exactdocs" or location.domain == "bootstrap":
        return None
    if location.layer == "models" or (location.layer == "ports" and location.side == "driven"):
        return location.domain, "consumer"
    if location.layer == "dtos" or (location.layer == "ports" and location.side == "driving"):
        return location.domain, "provider"
    return None


def bridges(module: Module, index: Index) -> Iterator[tuple[str, list[list[str]], list[Violation]]]:
    """Group each bridge's referenced roles and report prohibited directions.

    Args:
        module: Bootstrap source.
        index: Imports of all modules.

    Yields:
        Bridge class, edges and diagnostics.
    """
    if module.domain != "bootstrap":
        return
    package = index.files.get(BRIDGE_ROOT)
    registered = (package.exports or ()) if package else ()
    inside = module.name.startswith(BRIDGE_ROOT + ".")
    for node in statements(module.tree):
        if not isinstance(node, ast.ClassDef):
            continue
        # Outside the registry, require both sides on fields. Provider decorators
        # often use unrelated domain enums inside their methods.
        scopes = (
            [node]
            if inside or node.name in registered
            else [field.annotation for field in node.body if isinstance(field, ast.AnnAssign)]
        )
        evidence = {
            _side(ref) or _side(index.resolve(ref))
            for scope in scopes
            for _, ref in index.uses(module, scope)
        }
        consumers = {item[0] for item in evidence if item and item[1] == "consumer"}
        providers = {item[0] for item in evidence if item and item[1] == "provider"}
        edges = {(c, p) for c in consumers for p in providers if c != p}
        if (
            not inside
            and node.name not in registered
            and (
                not edges
                or node.name == "Container"
                or _wraps_provider(node, module, index, providers)
            )
        ):
            continue
        findings = []
        if not inside or not edges:
            findings.append(
                Violation(
                    path=str(module.path),
                    line=node.lineno,
                    rule=Rule.BRIDGE_LOCATION if not inside else "bridge-unresolved",
                    symbol=node.name,
                )
            )
        if inside and edges and _misfiled(module, consumers):
            findings.append(
                Violation(
                    path=str(module.path),
                    line=node.lineno,
                    rule=Rule.BRIDGE_CONSUMER,
                    symbol=f"{node.name}:{'+'.join(sorted(consumers))}",
                )
            )
        for consumer, provider in edges - BRIDGE_DIRECTIONS:
            findings.append(
                Violation(
                    path=str(module.path),
                    line=node.lineno,
                    rule=Rule.BRIDGE_DIRECTION,
                    symbol=f"{node.name}:{consumer}->{provider}",
                )
            )
        yield node.name, [list(edge) for edge in sorted(edges)], findings


def _misfiled(module: Module, consumers: set[str]) -> bool:
    """Compare a packaged bridge's group with the domains it serves.

    Args:
        module: Source inside the bridge package.
        consumers: Domains whose driven ports the bridge implements.

    Returns:
        True for a bridge under another consumer, or one with a single consumer outside its group.
    """
    group = module.name.removeprefix(BRIDGE_ROOT).lstrip(".").partition(".")[0].lstrip("_")
    if group in {consumer for consumer, _ in BRIDGE_DIRECTIONS}:
        return consumers != {group}
    return len(consumers) == 1


def _wraps_provider(node: ast.ClassDef, module: Module, index: Index, providers: set[str]) -> bool:
    """Identify callable decorators accepting their wrapped provider's own DTO.

    Args:
        node: Unregistered composition-root class.
        module: Enclosing module.
        index: Import bindings.
        providers: Domains supplying the driving ports.

    Returns:
        True for a decorator of the provider's interface.
    """
    for method in node.body:
        if (
            isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
            and method.name == "__call__"
        ):
            for _, target in index.uses(module, method.args):
                layout = Layout.parse(target)
                if layout.domain in providers and layout.layer == "dtos":
                    return True
    return False
