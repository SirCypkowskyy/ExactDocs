"""Split a module into the statements a move has to preserve."""

import ast
from collections.abc import Iterator

from archcheck import Module
from moveproof.constants import EXPORTS
from moveproof.models import Statement


def _name(node: ast.stmt) -> str:
    """Name the binding a statement exists for.

    Args:
        node: A top-level statement.

    Returns:
        The defined or assigned name, or an empty string when there is not exactly one.
    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    targets: list[ast.expr] = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.TypeAlias)):
        targets = [node.target if isinstance(node, ast.AnnAssign) else node.name]
    return targets[0].id if len(targets) == 1 and isinstance(targets[0], ast.Name) else ""


def _is_text(node: ast.stmt) -> bool:
    """Recognize a docstring.

    Args:
        node: A top-level statement.

    Returns:
        Whether it is a bare string.
    """
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def statements(module: Module) -> Iterator[Statement]:
    """List what a move must carry over unchanged.

    Imports, the module docstring and the export list are left out: a move rewrites them.
    The docstring after an assignment belongs to that assignment.

    Args:
        module: A parsed module.

    Yields:
        Its other top-level statements in source order.
    """
    body = module.tree.body
    if body and _is_text(body[0]):
        body = body[1:]
    groups: list[tuple[str, list[ast.stmt]]] = []
    for prior, node in zip([None, *body], body, strict=False):
        name = _name(node)
        if isinstance(node, (ast.Import, ast.ImportFrom)) or name == EXPORTS:
            continue
        documents = isinstance(prior, (ast.Assign, ast.AnnAssign, ast.TypeAlias)) and _is_text(node)
        if documents and groups and groups[-1][1][-1] is prior:
            groups[-1][1].append(node)
        else:
            groups.append((name, [node]))
    lines = module.source.splitlines()
    for name, nodes in groups:
        first = min(node.lineno for node in [nodes[0], *getattr(nodes[0], "decorator_list", [])])
        yield Statement(
            name=name,
            path=str(module.path),
            module=module.name,
            nodes=tuple(nodes),
            tree="\n".join(ast.dump(node) for node in nodes),
            text="\n".join(lines[first - 1 : nodes[-1].end_lineno]),
        )
