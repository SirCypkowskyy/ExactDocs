"""Facts shared by rules for one module."""

import ast
from dataclasses import dataclass

from archcheck._dataclasses import dataclass_decorator, dataclass_names
from archcheck._syntax import definitions
from archcheck.module import Module


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """Resolved declarations relevant to this module."""

    definitions: list[tuple[ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, str, bool]]
    """Definitions in lexical order with qualified names and method scope."""
    dataclasses: dict[ast.ClassDef, ast.expr]
    """Dataclass definitions and their decorators."""
    models: set[str]
    """Pydantic model names."""
    configured: set[str]
    """Models that enable attribute docstrings."""

    @classmethod
    def resolve(cls, module: Module, models: set[str], configured: set[str]) -> Context:
        """Resolve local declarations once.

        Args:
            module: The parsed source.
            models: Model names in this module.
            configured: Models with attribute docstrings enabled.

        Returns:
            The facts for this module.
        """
        items = list(definitions(module.tree))
        names = dataclass_names(module.tree)
        decorators = {
            node: decorator
            for node, _, _ in items
            if isinstance(node, ast.ClassDef)
            and (decorator := dataclass_decorator(node, names)) is not None
        }
        return cls(definitions=items, dataclasses=decorators, models=models, configured=configured)
