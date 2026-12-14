"""Ask the compiler what one statement reads, binds and imports."""

import ast
import symtable
from collections.abc import Iterator
from functools import cache
from importlib.util import resolve_name

from moveproof.constants import COMPILER_SYMBOLS, STAR, UNRESOLVED
from moveproof.models import Imported, Names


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
