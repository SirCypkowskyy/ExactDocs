"""Apply conventions to a set of parsed modules."""

import ast
from collections.abc import Iterator

from archcheck._bindings import _check_constants
from archcheck._fields import (
    _check_dataclass,
    _check_fields,
    _dataclass_decorator,
    _dataclass_names,
)
from archcheck._functions import _check_function, _functions
from archcheck._pydantic import _models
from archcheck.models import Module, Violation


def check(modules: list[Module]) -> list[Violation]:
    """Run every rule over a code base.

    Args:
        modules: Every parsed module of the code base (pydantic models are resolved across them).

    Returns:
        The violations, ordered by path and line.
    """
    models, configured = _models(modules)
    found: list[Violation] = []
    for module in modules:
        lines = module.source.splitlines()
        found.extend(_check_constants(module.path, module.tree))
        dataclass_names = _dataclass_names(module.tree)
        for function, method, qualname in _functions(module.tree, in_class=False, prefix=""):
            found.extend(_check_function(module.path, function, method=method, qualname=qualname))
        dotted = module.name
        for node, qualname in _classes(module.tree, prefix=""):
            key = (dotted, node.name)
            decorator = _dataclass_decorator(node, dataclass_names)
            if decorator is not None:
                found.extend(_check_dataclass(module.path, lines, node, decorator))
            if decorator is not None or key in models:
                found.extend(_check_fields(module.path, node, qualname))
            if key in models and key not in configured:
                found.append(
                    Violation(
                        path=str(module.path),
                        line=node.lineno,
                        rule="model-without-attribute-docstrings",
                        message=(
                            f"`{node.name}`: set `use_attribute_docstrings=True` in its "
                            "`model_config` (or inherit it) so field docstrings reach the schemas"
                        ),
                    )
                )
    return sorted(found, key=lambda v: (v.path, v.line, v.rule))


def _classes(node: ast.AST, *, prefix: str) -> Iterator[tuple[ast.ClassDef, str]]:
    """Every class defined under a node, at any depth.

    Args:
        node: A module, class, function or statement.
        prefix: Qualified name of ``node``'s scope plus ``.`` (empty for the module).

    Yields:
        Each class and its qualified name.
    """
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            yield child, prefix + child.name
            yield from _classes(child, prefix=f"{prefix}{child.name}.")
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield from _classes(child, prefix=f"{prefix}{child.name}.")
        else:
            yield from _classes(child, prefix=prefix)
