"""Require constants to be located, typed and documented."""

from collections.abc import Iterator

from archcheck.conventions._context import Context
from archcheck.rules import Rule
from archcheck.source import Index, Module, Violation, constants_in


def check(module: Module, context: Context) -> Iterator[Violation]:
    """Require constants to be located, typed and documented.

    Args:
        module: The parsed source.
        context: Definitions and resolved models for this module.

    Yields:
        Each violation in this module.
    """
    del context
    names = Index.scope(module, module.tree)
    for node, name, documented, typed, enforced in constants_in(module, names):
        if not enforced:
            continue
        if not module.is_constants and not module.is_kinds:
            yield module.violation(
                node.lineno,
                symbol=name,
                rule=Rule.CONSTANT_OUTSIDE_CONSTANTS,
                message=f"move `{name}` to the package's `constants.py` (or `constants/`)",
            )
        if not typed:
            yield module.violation(
                node.lineno,
                symbol=name,
                rule=Rule.CONSTANT_NOT_FINAL,
                message=f"annotate `{name}` as `Final[<type>]`",
            )
        if not documented:
            yield module.violation(
                node.lineno,
                symbol=name,
                rule=Rule.CONSTANT_WITHOUT_DOCSTRING,
                message=f'add a """docstring""" on the line after `{name}`',
            )
