"""Follow the module names an unchanged statement reads to where they are defined."""

import ast
import symtable
from collections.abc import Iterable, Iterator

from archcheck import Index, Module
from moveproof._pairing import Pairs
from moveproof.constants import MODULE_ATTRIBUTES, UNBOUND
from moveproof.models import Statement


def _loaded(nodes: Iterable[ast.AST]) -> set[str]:
    """Collect the names an expression evaluated at module scope reads.

    Args:
        nodes: Syntax evaluated where the statement stands.

    Returns:
        Every name read below them, a lambda's or comprehension's own names included.
    """
    return {
        name.id
        for node in nodes
        for name in ast.walk(node)
        if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Load)
    }


def _reads(statement: Statement, scopes: symtable.SymbolTable) -> set[str]:
    """Find the names a statement looks up in its module.

    A definition's decorators, defaults and bases run at module scope. Inside it, the compiler's
    symbol tables tell a module name from a local of the same name.

    Args:
        statement: A top-level statement.
        scopes: The symbol table of its module.

    Returns:
        Names resolved in the module's namespace or the builtins.
    """
    node = statement.nodes[0]
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return _loaded([node])
    names = _loaded(
        child
        for field, value in ast.iter_fields(node)
        if field != "body"
        for child in (value if isinstance(value, list) else [value])
        if isinstance(child, ast.AST)
    )
    first = min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
    last = node.end_lineno or node.lineno
    inner = [scope for scope in scopes.get_children() if first <= scope.get_lineno() <= last]
    while inner:
        scope = inner.pop()
        inner.extend(scope.get_children())
        names.update(symbol.get_name() for symbol in scope.get_symbols() if symbol.is_global())
    return names


def _origin(index: Index, module: str, name: str) -> str:
    """Resolve a module-level name through imports and re-exports.

    Args:
        index: Bindings of every module of one revision.
        module: Dotted name of the reading module.
        name: The name read.

    Returns:
        The dotted path of its definition, a path below the module for the module's own
        identity, or a placeholder when the module does not bind the name.
    """
    target = index.bindings[module].get(name)
    if target is None and name not in MODULE_ATTRIBUTES:
        return UNBOUND
    return index.resolve(target or f"{module}.{name}")


def rebindings(
    same: Pairs, edited: Pairs, before: list[Module], after: list[Module]
) -> Iterator[tuple[Statement, Statement, str]]:
    """Find unchanged statements whose module names now come from somewhere else.

    A name defined by a paired statement counts as the same name in its new module.

    Args:
        same: Pairs with identical trees.
        edited: Pairs with the same name and different trees.
        before: Every module of the base revision.
        after: Every module of the head revision.

    Yields:
        Both sides of a pair and one ``name: origin -> origin`` line per changed binding.
    """
    old_index, new_index = Index(before), Index(after)
    moved = {
        f"{old.module}.{old.name}": f"{new.module}.{new.name}"
        for old, new in same + edited
        if old.name
    }
    tables: dict[str, symtable.SymbolTable] = {}
    sources = {str(module.path): module.source for module in before}
    for old, new in same:
        if old.path not in tables:
            tables[old.path] = symtable.symtable(sources[old.path], old.path, "exec")
        changes = []
        for name in sorted(_reads(old, tables[old.path])):
            was = _origin(old_index, old.module, name)
            parts = was.split(".")
            for end in range(len(parts), 0, -1):
                if target := moved.get(".".join(parts[:end])):
                    was = ".".join([target, *parts[end:]])
                    break
            now = _origin(new_index, new.module, name)
            if was != now:
                changes.append(f"{name}: {was} -> {now}")
        if changes:
            yield old, new, "\n".join(changes)
