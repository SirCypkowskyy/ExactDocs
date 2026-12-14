"""Require Pydantic attribute documentation to reach schemas."""

import ast
from collections.abc import Iterator

from archcheck._context import Context
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def check(module: Module, context: Context) -> Iterator[Violation]:
    """Find models without inherited or explicit attribute docstrings.

    Args:
        module: The parsed source.
        context: Definitions and resolved models for this module.

    Yields:
        Each violation in this module.
    """
    for node, _, _ in context.definitions:
        if isinstance(node, ast.ClassDef) and node.name in context.models - context.configured:
            yield module.violation(
                node.lineno,
                rule=Rule.MODEL_WITHOUT_ATTRIBUTE_DOCSTRINGS,
                message=(
                    f"`{node.name}`: set `use_attribute_docstrings=True` in its "
                    "`model_config` (or inherit it) so field docstrings reach the schemas"
                ),
            )
