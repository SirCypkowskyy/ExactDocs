"""Split a module into statements and list what the module binds."""

import ast
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import PurePosixPath

from archcheck import Module, is_docstring
from archcheck._statements import dotted
from moveproof._scan import imports, scan
from moveproof.constants import BINDINGS, COOKIE, EXPORTS, FUTURE, TYPING_FLAG
from moveproof.models import Imported, Lead, Origin, Statement, Table


def _steps(module: Module) -> Iterator[tuple[ast.stmt, bool, Lead]]:
    """Tell the statements that always bind their names from the ones that may not.

    Args:
        module: A parsed module.

    Yields:
        Each statement of the body, whether it stands there directly and binds without a
        condition, and what its bindings are: paths, or paths for a type checker alone. What
        ``if TYPE_CHECKING:`` guards is given statement by statement.
    """
    for node in module.tree.body:
        if isinstance(node, ast.If) and dotted(node.test).rpartition(".")[2] == TYPING_FLAG:
            yield from ((inner, False, Lead.TYPING) for inner in node.body)
            yield from ((inner, False, Lead.PATH) for inner in node.orelse)
        else:
            certain = isinstance(node, (ast.Import, ast.ImportFrom, *BINDINGS))
            yield node, certain, Lead.PATH


def tabulate(module: Module) -> Table:
    """List what a module binds and imports, from the symbol table of each statement.

    A name counts as bound however it is bound: by an import, a definition, an assignment,
    a loop or walrus target, or a ``global`` write inside a function. A binding that stands
    directly in the body replaces the ones above it; one under a branch is added to them.

    Args:
        module: A parsed module.

    Returns:
        Its table.
    """
    names: dict[str, list[Origin]] = {}
    body: list[Imported] = []
    plain: set[str] = set()
    whole: set[str] = set()
    starred = False
    for node, certain, kind in _steps(module):
        found = list(imports(module, node))
        if isinstance(node, (ast.Import, ast.ImportFrom)) and kind is Lead.PATH and certain:
            body += found
        plain |= {item.loads for item in found if item.loads != item.target}
        whole |= {i.local for i in found if i.loads == i.module and i.local != "*"}
        starred |= any(item.local == "*" for item in found)
        symbols = scan(node)
        own = Origin(kind=kind, path=module.name)
        bound = {name: [replace(own, path=f"{own.path}.{name}")] for name in symbols.defined}
        for name in symbols.imported:
            targets = [Origin(kind=kind, path=item.target) for item in found if item.local == name]
            bound[name] = bound.get(name, []) + (targets or [Origin()])
        for name, origins in sorted(bound.items()):
            names[name] = origins if certain else names.get(name, []) + origins
        for name in sorted(symbols.written):  # the function that writes it may not have run
            names[name] = [*names.get(name, []), replace(own, path=f"{own.path}.{name}")]
    cookie = re.search(COOKIE, "\n".join(module.source.splitlines()[:2]), re.MULTILINE)
    return Table(
        names={name: tuple(dict.fromkeys(origins)) for name, origins in names.items()},
        starred=starred,
        modules=frozenset(whole),
        imports=tuple(body),
        plain=frozenset(plain),
        futures=", ".join(sorted(i.local for i in body if i.loads.startswith(f"{FUTURE}.")))
        or "nothing",
        coding=cookie[1].lower() if cookie else "none",
        documented=ast.get_docstring(module.tree) is not None,
    )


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
            position=position,
            nodes=tuple(nodes),
            tree="\n".join(ast.dump(node) for node in nodes),
            text="\n".join(lines[first - 1 : nodes[-1].end_lineno]),
        )
