"""Require field docstrings on dataclasses and Pydantic models."""

import ast
from collections.abc import Iterator

from archcheck._context import Context
from archcheck._syntax import followed_by_docstring, name_of
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def check(module: Module, context: Context) -> Iterator[Violation]:
    """Check fields on each data declaration.

    Args:
        module: The parsed source.
        context: Definitions and resolved models for this module.

    Yields:
        Each violation in this module.
    """
    for node, name, _ in context.definitions:
        if isinstance(node, ast.ClassDef) and (
            node in context.dataclasses or node.name in context.models
        ):
            yield from _check_fields(module, node, name)


def _check_fields(module: Module, node: ast.ClassDef, qualname: str) -> Iterator[Violation]:
    """Every field of a dataclass or pydantic model has an attribute docstring.

    Args:
        module: The parsed source.
        node: The class definition.
        qualname: The class's qualified name in the module.

    Yields:
        One violation per undocumented field.
    """
    for statement, documented in followed_by_docstring(node.body):
        match statement:
            case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation):
                if name == "model_config" or name_of(annotation) == "ClassVar" or documented:
                    continue
                yield module.violation(
                    line=statement.lineno,
                    rule=Rule.FIELD_WITHOUT_DOCSTRING,
                    message=f'`{qualname}.{name}`: add a """docstring""" on the line after it',
                )
