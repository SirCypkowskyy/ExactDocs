"""Walk Python bindings without treating nested scopes as module globals."""

import ast
from collections.abc import Iterator
from importlib.util import resolve_name

from archcheck.module import Module


def statements(tree: ast.AST) -> Iterator[ast.stmt]:
    """Traverse control flow, including loops, match, except* and finally.

    Args:
        tree: Enclosing syntax node.

    Yields:
        Statements in the same lexical scope.
    """
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.stmt):
            yield node
        if isinstance(node, (ast.stmt, ast.ExceptHandler, ast.match_case)) and not isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            yield from statements(node)


def assignments(node: ast.stmt) -> Iterator[tuple[str, ast.expr]]:
    """Unpack named and chained assignments.

    Args:
        node: One statement.

    Yields:
        Binding names and the assigned expression.
    """
    if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            for name in ast.walk(target):
                if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store):
                    yield name.id, node.value


def imports(module: Module, node: ast.AST) -> Iterator[tuple[str, str, str]]:
    """Resolve Python import syntax without importing application code.

    Args:
        module: Enclosing module.
        node: Potential import.

    Yields:
        Local binding, fully qualified binding and directly named module.
    """
    if isinstance(node, ast.Import):
        for alias in node.names:
            name = alias.name if alias.asname else alias.name.partition(".")[0]
            yield alias.asname or name, name, alias.name
    elif isinstance(node, ast.ImportFrom):
        target = node.module or ""
        if node.level:
            package = (
                module.name if module.path.stem == "__init__" else module.name.rpartition(".")[0]
            )
            target = resolve_name("." * node.level + target, package)
        for alias in node.names:
            yield alias.asname or alias.name, f"{target}.{alias.name}", target


def dotted(node: ast.AST) -> str:
    """Extract a dotted path without executing an expression.

    Args:
        node: A possible attribute chain.

    Returns:
        The path or an empty string.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (parent := dotted(node.value)):
        return parent + "." + node.attr
    if isinstance(node, ast.Subscript):
        return dotted(node.value)
    return ""
