"""Check dataclass options and documented fields."""

import ast
from collections.abc import Iterator
from pathlib import PurePosixPath

from archcheck._syntax import _followed_by_docstring, _name
from archcheck.constants import DATACLASS_MODULES, FLAG_MARKERS, MARKER
from archcheck.models import Location, Violation


def _dataclass_names(tree: ast.Module) -> set[str]:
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


def _dataclass_decorator(node: ast.ClassDef, names: set[str]) -> ast.expr | None:
    """Find a class's ``@dataclass`` decorator.

    Args:
        node: The class definition.
        names: What the module calls ``dataclass`` (see ``_dataclass_names``).

    Returns:
        The decorator expression, or None for a class that is not a dataclass.
    """
    return next((d for d in node.decorator_list if _name(d) in names), None)


def _markers(lines: list[str], decorator: ast.expr) -> dict[str, str]:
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


def _check_dataclass(
    path: PurePosixPath, lines: list[str], node: ast.ClassDef, decorator: ast.expr
) -> Iterator[Violation]:
    """A dataclass is frozen, slotted and keyword-only, or says why not.

    Args:
        path: The module's path.
        lines: The module's source lines.
        node: The class definition.
        decorator: Its ``@dataclass`` decorator.

    Yields:
        Every broken dataclass rule.
    """
    flags = {
        keyword.arg: isinstance(keyword.value, ast.Constant) and keyword.value.value is True
        for keyword in (decorator.keywords if isinstance(decorator, ast.Call) else [])
    }
    markers = _markers(lines, decorator)
    where: Location = {"path": str(path), "line": decorator.lineno}
    for name, reason in markers.items():
        if not reason:
            yield Violation(
                **where,
                rule="exception-marker-without-reason",
                message=f"`{name}` on `{node.name}` needs a reason: `# conventions: {name} -- why`",
            )
    missing = [
        f"{flag}=True"
        for flag, marker in FLAG_MARKERS.items()
        if not flags.get(flag) and marker not in markers
    ]
    if missing:
        yield Violation(
            **where,
            rule="dataclass-flags",
            message=(
                f"`{node.name}`: add {', '.join(missing)}, or mark the decorator line with "
                "`# conventions: allow-mutable-dataclass|allow-dict|allow-positional -- <reason>`"
            ),
        )


def _check_fields(path: PurePosixPath, node: ast.ClassDef, qualname: str) -> Iterator[Violation]:
    """Every field of a dataclass or pydantic model has an attribute docstring.

    Args:
        path: The module's path.
        node: The class definition.
        qualname: The class's qualified name in the module.

    Yields:
        One violation per undocumented field.
    """
    for statement, documented in _followed_by_docstring(node.body):
        match statement:
            case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation):
                if name == "model_config" or _name(annotation) == "ClassVar" or documented:
                    continue
                yield Violation(
                    path=str(path),
                    line=statement.lineno,
                    rule="field-without-docstring",
                    message=f'`{qualname}.{name}`: add a """docstring""" on the line after it',
                )
