"""Require dataclass flags or a documented exception."""

import ast
from collections.abc import Iterator

from archcheck._context import Context
from archcheck._dataclasses import markers as exception_markers
from archcheck._syntax import literal_true
from archcheck.constants import FLAG_MARKERS
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def check(module: Module, context: Context) -> Iterator[Violation]:
    """Check the flags on each dataclass decorator.

    Args:
        module: The parsed source.
        context: Definitions and resolved models for this module.

    Yields:
        Each violation in this module.
    """
    lines = module.source.splitlines()
    for node, decorator in context.dataclasses.items():
        yield from _check_dataclass(module, lines, node, decorator)


def _check_dataclass(
    module: Module, lines: list[str], node: ast.ClassDef, decorator: ast.expr
) -> Iterator[Violation]:
    """A dataclass is frozen, slotted and keyword-only, or says why not.

    Args:
        module: The parsed source.
        lines: The module's source lines.
        node: The class definition.
        decorator: Its ``@dataclass`` decorator.

    Yields:
        Every broken dataclass rule.
    """
    flags = {
        keyword.arg: literal_true(keyword.value)
        for keyword in (decorator.keywords if isinstance(decorator, ast.Call) else [])
    }
    markers = exception_markers(lines, decorator)
    for name, reason in markers.items():
        if not reason:
            yield module.violation(
                decorator.lineno,
                rule=Rule.EXCEPTION_MARKER_WITHOUT_REASON,
                message=f"`{name}` on `{node.name}` needs a reason: `# conventions: {name} -- why`",
            )
    missing = [
        f"{flag}=True"
        for flag, marker in FLAG_MARKERS.items()
        if not flags.get(flag) and marker not in markers
    ]
    if missing:
        yield module.violation(
            decorator.lineno,
            rule=Rule.DATACLASS_FLAGS,
            message=(
                f"`{node.name}`: add {', '.join(missing)}, or mark the decorator line with "
                "`# conventions: allow-mutable-dataclass|allow-dict|allow-positional -- <reason>`"
            ),
        )
