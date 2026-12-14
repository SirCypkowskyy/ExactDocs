"""Split a module into statements and ask the compiler what each of them and the module bind."""

import ast
import re
import symtable
from collections import defaultdict
from collections.abc import Iterator
from functools import cache
from importlib.util import resolve_name
from pathlib import PurePosixPath

from archcheck import Module, is_docstring
from moveproof.constants import COMPILER_SYMBOLS, COOKIE, DEFINED, EXPORTS, FUTURE, STAR, UNRESOLVED
from moveproof.models import Imported, Names, Statement, Table


def chain(node: ast.expr) -> str:
    """Spell an attribute access on a name.

    Args:
        node: An expression.

    Returns:
        ``a.b.c`` for attributes of the name ``a``, or an empty string for anything else.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (parent := chain(node.value)):
        return f"{parent}.{node.attr}"
    return ""


def _quoted(node: ast.stmt) -> Iterator[ast.AST]:
    """Parse the annotations a statement wrote as strings.

    Args:
        node: A statement.

    Yields:
        Every node of each quoted annotation that is an expression.
    """
    for child in ast.walk(node):
        notes = [getattr(child, "annotation", None), getattr(child, "returns", None)]
        for note in filter(None, notes):
            for part in ast.walk(note):
                if isinstance(part, ast.Constant) and isinstance(part.value, str):
                    try:
                        yield from ast.walk(ast.parse(part.value, mode="eval"))
                    except SyntaxError:
                        continue


@cache
def scan(node: ast.stmt) -> Names:
    """Read the symbol table of one statement compiled on its own.

    Every scope in the table then belongs to the statement, and the compiler tells a module
    name from a local of the same name.

    Args:
        node: A top-level statement.

    Returns:
        What it reads from its module and what it binds there.
    """
    table = symtable.symtable(ast.unparse(node), "<statement>", "exec")
    top = table.get_symbols()
    read = {symbol.get_name() for symbol in top if symbol.is_referenced()}
    written = {symbol.get_name() for symbol in top if symbol.is_declared_global()}
    maybe: set[str] = set()
    scopes = list(table.get_children())
    while scopes:
        scope = scopes.pop()
        scopes.extend(scope.get_children())
        for symbol in scope.get_symbols():
            if symbol.is_global() and symbol.is_referenced():
                read.add(symbol.get_name())
            elif scope.get_type() == "class" and symbol.is_local() and symbol.is_referenced():
                maybe.add(symbol.get_name())
            if symbol.is_global() and symbol.is_assigned():
                written.add(symbol.get_name())
    quoted = list(_quoted(node))
    maybe |= {part.id for part in quoted if isinstance(part, ast.Name)}
    return Names(
        read=frozenset(name for name in read if name.isidentifier()) - COMPILER_SYMBOLS,
        maybe=frozenset(maybe),
        written=frozenset(written),
        defined=frozenset(s.get_name() for s in top if s.is_assigned() or s.is_namespace()),
        imported=frozenset(symbol.get_name() for symbol in top if symbol.is_imported()),
        chains=frozenset(
            found
            for part in [*ast.walk(node), *quoted]
            if isinstance(part, ast.Attribute) and (found := chain(part))
        ),
    )


def imports(node: ast.stmt, package: str) -> Iterator[Imported]:
    """Resolve every import in a statement against the package it stands in.

    Args:
        node: An import, or a statement with imports inside.
        package: Package a relative import starts from.

    Yields:
        One record per imported name, in source order.
    """
    for child in ast.walk(node):
        if isinstance(child, ast.Import):
            for alias in child.names:
                yield Imported(
                    text=f"import {alias.name}",
                    local=alias.asname or alias.name.partition(".")[0],
                    target=alias.name if alias.asname else alias.name.partition(".")[0],
                    loads=alias.name,
                    line=child.lineno,
                )
        elif isinstance(child, ast.ImportFrom):
            written = "." * child.level + (child.module or "")
            try:
                source = resolve_name(written, package) if child.level else written
            except ImportError:
                source = UNRESOLVED
            for alias in child.names:
                target = source if source == UNRESOLVED or alias.name == STAR else ""
                target = target or f"{source}.{alias.name}"
                yield Imported(
                    text=f"from {written} import {alias.name}",
                    local=alias.asname or alias.name,
                    target=target,
                    loads=target,
                    line=child.lineno,
                )


def package_of(module: Module) -> str:
    """Name the package a module's relative imports start from.

    Args:
        module: A parsed module.

    Returns:
        The module itself for a package, its parent otherwise.
    """
    own = PurePosixPath(module.path).stem == "__init__"
    return module.name if own else module.name.rpartition(".")[0]


def tabulate(module: Module) -> Table:
    """List what a module binds and imports, from the symbol table of each statement.

    A name counts as bound however it is bound: by an import, a definition, an assignment,
    a loop or walrus target, or a ``global`` write inside a function.

    Args:
        module: A parsed module.

    Returns:
        Its table.
    """
    names: defaultdict[str, set[str]] = defaultdict(set)
    body: list[Imported] = []
    plain: set[str] = set()
    for node in module.tree.body:
        found = list(imports(node, package_of(module)))
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            body += found
        plain |= {item.loads for item in found if item.loads != item.target}
        symbols = scan(node)
        for name in symbols.defined | symbols.written:
            names[name].add(DEFINED)
        for name in symbols.imported:
            names[name] |= {item.target for item in found if item.local == name} or {UNRESOLVED}
        names[STAR] |= {item.target for item in found if item.local == STAR}
    cookie = re.search(COOKIE, "\n".join(module.source.splitlines()[:2]), re.MULTILINE)
    return Table(
        names={name: frozenset(targets) for name, targets in names.items() if targets},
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
            package=package_of(module),
            position=position,
            nodes=tuple(nodes),
            tree="\n".join(ast.dump(node) for node in nodes),
            text="\n".join(lines[first - 1 : nodes[-1].end_lineno]),
        )
