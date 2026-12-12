"""Recognize dataclass decorators and their exception markers."""

import ast

from archcheck._syntax import name_of
from archcheck.constants import DATACLASS_MODULES, MARKER


def dataclass_names(tree: ast.Module) -> set[str]:
    """Names a module uses for ``dataclass``, aliases included.

    Args:
        tree: The parsed module.

    Returns:
        ``dataclass`` and every ``from dataclasses import dataclass as <alias>`` (pydantic's too).
    """
    return {"dataclass"} | {
        alias.asname
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module in DATACLASS_MODULES
        for alias in node.names
        if alias.name == "dataclass" and alias.asname
    }


def dataclass_decorator(node: ast.ClassDef, names: set[str]) -> ast.expr | None:
    """Find a class's ``@dataclass`` decorator.

    Args:
        node: The class definition.
        names: What the module calls ``dataclass`` (see ``dataclass_names``).

    Returns:
        The decorator expression, or None for a class that is not a dataclass.
    """
    return next((d for d in node.decorator_list if name_of(d) in names), None)


def markers(lines: list[str], decorator: ast.expr) -> dict[str, str]:
    """Exception markers in the comments of a decorator's lines.

    Args:
        lines: The module's source lines.
        decorator: The decorator expression (may span several lines).

    Returns:
        Marker name (``allow-dict``...) to its reason (empty when missing).
    """
    found: dict[str, str] = {}
    end = decorator.end_lineno or decorator.lineno
    for line in lines[decorator.lineno - 1 : end]:
        if "#" not in line:
            continue
        marker = MARKER.search(line[line.index("#") :])
        if marker:
            reason = (marker["reason"] or "").strip()
            for name in marker["names"].split(","):
                found[name.strip()] = reason
    return found
