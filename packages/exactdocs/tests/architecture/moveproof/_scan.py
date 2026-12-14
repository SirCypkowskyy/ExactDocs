"""Ask the compiler what one statement reads, binds and imports."""

import ast
import symtable
from collections.abc import Iterator
from functools import cache

from archcheck import Module
from archcheck._statements import dotted
from archcheck._statements import imports as resolved
from moveproof.constants import ARGUMENT_READERS, COMPILER_SYMBOLS, NAMESPACE_BUILTINS
from moveproof.models import Imported, Names


def spelled(note: ast.expr) -> Iterator[ast.AST]:
    """Parse what an annotation or a ``cast`` type wrote as a string.

    Args:
        note: An annotation, or an expression standing for a type.

    Yields:
        Every node of each string in it that is an expression.
    """
    for part in ast.walk(note):
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            try:
                yield from ast.walk(ast.parse(part.value, mode="eval"))
            except SyntaxError:
                continue


def _namespace(node: ast.stmt) -> Iterator[str]:
    """Find the builtins a statement uses on the names of its module.

    Args:
        node: A statement.

    Yields:
        ``globals`` and its like wherever they are named, except ``dir`` and ``vars`` where
        they are called with an object to read instead.
    """
    given = [call.func for call in ast.walk(node) if isinstance(call, ast.Call) and call.args]
    for part in ast.walk(node):
        if isinstance(part, ast.Name) and part.id in NAMESPACE_BUILTINS:
            reads_argument = part.id in ARGUMENT_READERS and any(part is func for func in given)
            if not reads_argument:
                yield part.id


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
    notes = [
        getattr(child, field, None)
        for child in ast.walk(node)
        for field in ("annotation", "returns")
    ]
    quoted = [part for note in filter(None, notes) for part in spelled(note)]
    maybe |= {part.id for part in quoted if isinstance(part, ast.Name)}
    return Names(
        read=frozenset(name for name in read if name.isidentifier()) - COMPILER_SYMBOLS,
        maybe=frozenset(maybe),
        written=frozenset(written),
        defined=frozenset(s.get_name() for s in top if s.is_assigned() or s.is_namespace()),
        imported=frozenset(symbol.get_name() for symbol in top if symbol.is_imported()),
        namespace=frozenset(_namespace(node) if NAMESPACE_BUILTINS & read else ()),
        chains=frozenset(
            found
            for part in [*ast.walk(node), *quoted]
            if isinstance(part, ast.Attribute) and (found := dotted(part))
        ),
    )


@cache
def imports(module: Module, node: ast.stmt) -> tuple[Imported, ...]:
    """Resolve every import in a statement against the module it stands in.

    Args:
        module: Module of the statement, which a relative import starts from.
        node: An import, or a statement with imports inside.

    Returns:
        One record per imported name, in source order.
    """
    records = []
    for child in ast.walk(node):
        if not isinstance(child, (ast.Import, ast.ImportFrom)):
            continue
        written = "." * getattr(child, "level", 0) + (getattr(child, "module", None) or "")
        try:
            found = list(resolved(module, child))
        except ImportError:  # the relative import climbs out of the tree
            found = [
                (alias.asname or alias.name, f"{written}.{alias.name}", written)
                for alias in child.names
            ]
        for alias, (local, target, named) in zip(child.names, found, strict=True):
            whole = isinstance(child, ast.Import)
            records.append(
                Imported(
                    text=f"import {alias.name}" if whole else f"from {written} import {alias.name}",
                    local=local,
                    target=named if alias.name == "*" else target,
                    loads=named if whole or alias.name == "*" else target,
                    module=named,
                    line=child.lineno,
                )
            )
    return tuple(records)
