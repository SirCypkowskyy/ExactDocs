"""Split a module into the statements a move has to preserve."""

import ast
from collections.abc import Iterator
from pathlib import PurePosixPath

from archcheck import Module, is_docstring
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


def _binds(node: ast.stmt) -> tuple[str, ...]:
    """List the module names a statement can bind.

    Args:
        node: A top-level statement.

    Returns:
        A definition's name, or every stored, imported or defined name below another statement.
    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return (node.name,)
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
            names.add(child.id)
        elif isinstance(child, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).partition(".")[0] for alias in child.names)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(child.name)
    return tuple(sorted(names))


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
    imports: list[tuple[int, str]] = []
    for prior, node in zip([None, *body], body, strict=False):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append((node.lineno, ast.dump(node)))
        elif bound_name(node) == EXPORTS:
            continue
        elif (
            isinstance(prior, (ast.Assign, ast.AnnAssign, ast.TypeAlias))
            and is_docstring(node)
            and groups
            and groups[-1][-1] is prior
        ):
            groups[-1].append(node)
        else:
            groups.append([node])
    lines = module.source.splitlines()
    path = PurePosixPath(module.path)
    for position, nodes in enumerate(groups):
        first = min(node.lineno for node in [nodes[0], *getattr(nodes[0], "decorator_list", [])])
        yield Statement(
            name=bound_name(nodes[0]),
            binds=_binds(nodes[0]),
            path=str(path),
            module=module.name,
            package=module.name if path.stem == "__init__" else module.name.rpartition(".")[0],
            position=position,
            nodes=tuple(nodes),
            tree="\n".join(ast.dump(node) for node in nodes),
            text="\n".join(lines[first - 1 : nodes[-1].end_lineno]),
            later_imports=tuple(dump for line, dump in imports if line > nodes[0].lineno),
        )
