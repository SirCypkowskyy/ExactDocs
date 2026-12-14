"""Split a module into the statements a move has to preserve."""

import ast
from collections.abc import Iterator
from pathlib import PurePosixPath

from archcheck import Module, is_docstring
from moveproof._scan import scan
from moveproof._table import package_of
from moveproof.constants import EXPORTS
from moveproof.models import Statement


def bound_name(node: ast.stmt) -> str:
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


def statements(module: Module) -> Iterator[Statement]:
    """List what a move must carry over unchanged.

    Imports, the module docstring and the export list are left out here and checked for the
    module as a whole. The docstring after an assignment belongs to that assignment.

    Args:
        module: A parsed module.

    Yields:
        Its other top-level statements in source order.
    """
    body = module.tree.body
    if body and is_docstring(body[0]):
        body = body[1:]
    groups: list[list[ast.stmt]] = []
    for prior, node in zip([None, *body], body, strict=False):
        if isinstance(node, (ast.Import, ast.ImportFrom)) or bound_name(node) == EXPORTS:
            continue
        if (
            isinstance(prior, (ast.Assign, ast.AnnAssign, ast.TypeAlias))
            and is_docstring(node)
            and groups
            and groups[-1][-1] is prior
        ):
            groups[-1].append(node)
        else:
            groups.append([node])
    lines = module.source.splitlines()
    for position, nodes in enumerate(groups):
        first = min(node.lineno for node in [nodes[0], *getattr(nodes[0], "decorator_list", [])])
        yield Statement(
            name=bound_name(nodes[0]),
            binds=scan(nodes[0]).defined,
            path=str(PurePosixPath(module.path)),
            module=module.name,
            package=package_of(module),
            position=position,
            nodes=tuple(nodes),
            tree="\n".join(ast.dump(node) for node in nodes),
            text="\n".join(lines[first - 1 : nodes[-1].end_lineno]),
        )
