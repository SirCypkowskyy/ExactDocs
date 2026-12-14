"""Collect direct imports and resolved origins without executing source."""

import ast
from collections.abc import Iterator

from archcheck._index import Index
from archcheck._layers import forbidden
from archcheck._privacy import privacy
from archcheck._statements import dotted, imports
from archcheck._syntax import definitions
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def edges(module: Module, index: Index) -> tuple[set[str], set[str], list[Violation]]:
    """Collect each dependency once while retaining each offending import.

    Args:
        module: Importing module.
        index: Workspace bindings.

    Returns:
        Direct destinations, resolved owners and violations.
    """
    direct: set[str] = set()
    resolved: set[str] = set()
    findings = []
    for line, target, named in _imports_and_uses(module, index):
        origin = index.resolve(target)
        if named:
            destination = (
                target
                if target in index.files and target == origin and target.startswith(named + ".")
                else named
            )
            if destination in index.files and destination != module.name:
                direct.add(destination)
        if (owner := index.owner(origin)) and owner != module.name:
            resolved.add(owner)
        issues = _issues(module, index, target, named, origin)
        findings.extend(
            Violation(path=str(module.path), line=line, rule=issue, symbol=target or named)
            for issue in set(issues)
        )
    return direct, resolved, findings


def _issues(module: Module, index: Index, target: str, named: str, origin: str) -> Iterator[str]:
    """Check the public path once and layer directions on both sides of a facade.

    Args:
        module: Importing module.
        index: Workspace bindings.
        target: Named symbol or attribute.
        named: Module in the import statement.
        origin: Fully resolved reference.

    Yields:
        Rule names broken by this binding.
    """
    if not target:
        yield Rule.DYNAMIC_IMPORT
        return
    if target.endswith(".*"):
        yield Rule.WILDCARD_IMPORT
    if _deep(module, named):
        yield Rule.DEEP_REEXPORT
    if reason := privacy(module, target, index):
        yield reason
    for candidate in {named or target, origin}:
        if issue := forbidden(module, candidate):
            yield issue


def _references(module: Module, index: Index) -> Iterator[tuple[int, str, str]]:
    """Collect import statements and supported dynamic forms.

    Args:
        module: Parsed module.
        index: Imports and literal string constants.

    Yields:
        Line, target or empty string for dynamic, and direct import.
    """
    for node in ast.walk(module.tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for _, target, named in imports(module, node):
                yield node.lineno, named if isinstance(node, ast.Import) else target, named
        if isinstance(node, ast.Call) and dotted(node.func) in {
            "__import__",
            "importlib.import_module",
            "import_module",
        }:
            target, name = _dynamic(module, index, node)
            yield node.lineno, target, name


def _dynamic(module: Module, index: Index, node: ast.Call) -> tuple[str, str]:
    """Resolve literal and imported Final string module names without evaluating code.

    Args:
        module: Caller.
        index: Imports and constants across the workspace.
        node: Dynamic import call.

    Returns:
        Target and origin, or an empty target with the qualified call for review.
    """
    argument = node.args[0] if node.args else None
    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
        return argument.value, argument.value
    scope = ""
    bindings = index.bindings[module.name]
    for owner, name, _ in definitions(module.tree):
        if owner.lineno <= node.lineno <= (owner.end_lineno or owner.lineno):
            scope = name + "."
            bindings = {**bindings, **index.scope(module, owner)}
    if isinstance(argument, (ast.Name, ast.Attribute)):
        root, _, suffix = dotted(argument).partition(".")
        if binding := bindings.get(root):
            target = index.resolve(".".join(filter(None, (binding, suffix))))
            if path := index.final_strings.get(target):
                return path, path
    return "", scope + ast.unparse(node)


def _deep(module: Module, named: str) -> bool:
    """Detect re-exports skipping the direct child interface.

    Args:
        module: Importer.
        named: Imported module.

    Returns:
        Whether an initializer reaches past a direct child.
    """
    return (
        module.path.stem == "__init__"
        and named.startswith(module.name + ".")
        and "." in named[len(module.name) + 1 :]
    )


def _imports_and_uses(module: Module, index: Index) -> Iterator[tuple[int, str, str]]:
    """Include explicit imports and paths reached via module attributes.

    Args:
        module: Importer.
        index: All registered modules.

    Yields:
        Line, target and direct module for each occurrence.
    """
    visited = set()
    for line, target, named in _references(module, index):
        visited.add(target)
        yield line, target, named
    for line, target in index.uses(module, module.tree):
        owner = index.owner(target)
        # A method on an imported type adds no second import of that type.
        first = target.removeprefix(owner + ".").partition(".")[0]
        if owner and target not in visited and f"{owner}.{first}" not in visited:
            visited.add(target)
            yield line, target, ""
