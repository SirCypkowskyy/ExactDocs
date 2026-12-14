"""List what one statement asks of the module it stands in."""

import ast
import symtable
from collections.abc import Iterator
from functools import cache
from importlib.util import resolve_name

from moveproof.constants import COMPILER_SYMBOLS, UNRESOLVED
from moveproof.models import Statement


def _chain(node: ast.expr) -> str:
    """Spell an attribute access on a name.

    Args:
        node: An expression.

    Returns:
        ``a.b.c`` for attributes of the name ``a``, or an empty string for anything else.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (parent := _chain(node.value)):
        return f"{parent}.{node.attr}"
    return ""


@cache
def names(statement: Statement) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """Find the module-level names a statement reads and the ones it rebinds through ``global``.

    The statement is compiled on its own, so every scope in the symbol table is its own and
    the compiler tells a module name from a local of the same name.

    Args:
        statement: A top-level statement.

    Returns:
        Names looked up in the module's namespace or the builtins, names assigned there
        from inside a function, then the attribute accesses on the names read.
    """
    table = symtable.symtable(ast.unparse(statement.nodes[0]), statement.path, "exec")
    read = {symbol.get_name() for symbol in table.get_symbols() if symbol.is_referenced()}
    written = set()
    scopes = list(table.get_children())
    while scopes:
        scope = scopes.pop()
        scopes.extend(scope.get_children())
        for symbol in scope.get_symbols():
            if symbol.is_global() and symbol.is_referenced():
                read.add(symbol.get_name())
            if symbol.is_global() and symbol.is_assigned():
                written.add(symbol.get_name())
    known = {name for name in read if name.isidentifier()} - COMPILER_SYMBOLS
    chains = {
        chain
        for node in ast.walk(statement.nodes[0])
        if isinstance(node, ast.Attribute) and (chain := _chain(node))
        if chain.partition(".")[0] in known
    }
    return frozenset(known), frozenset(written), frozenset(chains)


def import_text(node: ast.Import | ast.ImportFrom, alias: ast.alias) -> str:
    """Write an import of one name the way a reviewer would search for it.

    Args:
        node: The import statement.
        alias: One of the names it imports.

    Returns:
        The statement reduced to that name, without its alias.
    """
    if isinstance(node, ast.Import):
        return f"import {alias.name}"
    return f"from {'.' * node.level}{node.module or ''} import {alias.name}"


def inner_imports(statement: Statement, package: str) -> Iterator[tuple[str, str]]:
    """Resolve the ``from`` imports inside a statement against the package it stands in.

    Args:
        statement: A top-level statement.
        package: Package a relative import starts from.

    Yields:
        The import as written for one name, then the absolute path it asks for.
    """
    for node in ast.walk(statement.nodes[0]):
        if not isinstance(node, ast.ImportFrom):
            continue
        written = "." * node.level + (node.module or "")
        try:
            target = resolve_name(written, package) if node.level else written
        except ImportError:
            target = UNRESOLVED
        for alias in node.names:
            wanted = UNRESOLVED if target == UNRESOLVED else f"{target}.{alias.name}"
            yield import_text(node, alias), wanted
