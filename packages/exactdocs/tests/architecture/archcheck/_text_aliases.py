"""Aliases of ``str``, and which annotations are text.

An alias is ``type X = str``, ``X: TypeAlias = str``, ``X = str`` or ``NewType("X", str)`` at
module level. A field typed with one is text, whatever module it is in: aliases are matched by
their bare name. A ``NewType`` that the workspace gives two or more ``Final[X]`` constants is a
closed set by structure, so its constants are reported as its values even when no prose lists
them. A value built at run time (``X(row.kind)``) is a conversion at a boundary and does not
make the set open.
"""

import ast
from collections.abc import Iterable, Iterator, Mapping

from archcheck._syntax import followed_by_docstring, name_of
from archcheck.constants import TEXT_COLLECTIONS, TEXT_WRAPPERS
from archcheck.module import Module

type Candidate = tuple[int, str, str]
"""One documented text value: its line, its qualified name and what documents it."""


def is_text(annotation: ast.expr | None, aliases: Iterable[str]) -> bool:
    """Whether an annotation is ``str``, an alias of it, or wraps or collects one of them.

    Args:
        annotation: Annotation of a field, parameter or result, or the value of an alias.
        aliases: Names bound to ``str`` somewhere in the workspace.

    Returns:
        True for ``str``, ``str | None``, ``Annotated[str, ...]``, ``list[str]`` and the like.
    """
    match annotation:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name == "str" or name in aliases
        case ast.BinOp(op=ast.BitOr(), left=left, right=right):
            return is_text(left, aliases) or is_text(right, aliases)
        case ast.Subscript(value=outer, slice=inner):
            items = inner.elts if isinstance(inner, ast.Tuple) else [inner]
            if name_of(outer) in TEXT_WRAPPERS:
                return is_text(items[0], aliases)
            return name_of(outer) in TEXT_COLLECTIONS and any(is_text(i, aliases) for i in items)
        case _:
            return False


def _alias(statement: ast.stmt) -> tuple[str, ast.expr] | None:
    """Name and aliased type of a module-level alias statement.

    Args:
        statement: Any module-level statement.

    Returns:
        The name and what it stands for, or None when the statement binds no alias of ``str``.
    """
    match statement:
        case ast.TypeAlias(name=ast.Name(id=name), value=value):
            found = name, value
        case ast.AnnAssign(target=ast.Name(id=name), annotation=kind, value=ast.expr() as value):
            found = (name, value) if name_of(kind) == "TypeAlias" else None
        case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=func, args=[_, base])):
            found = (name, base) if name_of(func) == "NewType" else None
        case ast.Assign(targets=[ast.Name(id=name)], value=ast.Name() as value):
            found = name, value
        case _:
            found = None
    return found if found and is_text(found[1], ()) else None


def _constant(statement: ast.stmt) -> tuple[str, str] | None:
    """Alias and value of a module-level ``NAME: Final[X] = X("value")``.

    Args:
        statement: Any module-level statement.

    Returns:
        The name in ``Final[...]`` and the literal given to it, or None for anything else.
    """
    match statement:
        case ast.AnnAssign(
            annotation=ast.Subscript(value=wrapper, slice=ast.Name(id=alias)),
            value=ast.Call(args=[ast.Constant(value=str(text))]) | ast.Constant(value=str(text)),
        ) if name_of(wrapper) == "Final":
            return alias, text
        case _:
            return None


def text_aliases(modules: Iterable[Module]) -> dict[str, list[str]]:
    """Aliases of ``str`` anywhere in the workspace, each with its ``Final`` constants.

    Args:
        modules: Every source module of the report.

    Returns:
        Bare alias name to the values the workspace declares as ``Final[<alias>]``.
    """
    bodies = [module.tree.body for module in modules]
    found: dict[str, list[str]] = {
        alias[0]: [] for body in bodies for statement in body if (alias := _alias(statement))
    }
    for body in bodies:
        for constant in filter(None, map(_constant, body)):
            if constant[0] in found:
                found[constant[0]].append(constant[1])
    return found


def alias_candidates(module: Module, aliases: Mapping[str, list[str]]) -> Iterator[Candidate]:
    """Every module-level alias of ``str`` with its docstring and the comments beside it.

    Args:
        module: The parsed source.
        aliases: Aliases of ``str`` in the workspace (``text_aliases``).

    Yields:
        Each alias with what documents it. One with two or more constants is documented by
        them, written as a list of alternatives.
    """
    lines = module.source.splitlines()
    for statement, text in followed_by_docstring(module.tree.body):
        found = _alias(statement)
        if not found:
            continue
        start = statement.lineno - 1
        while start and lines[start - 1].lstrip().startswith("#"):
            start -= 1
        comments = [line.partition("#")[2] for line in lines[start : statement.end_lineno]]
        values = aliases.get(found[0], [])
        closed = len(values) > 1 and isinstance(statement, ast.Assign)
        listed = " or ".join(f"`{value}`" for value in values) if closed else text
        yield statement.lineno, found[0], " ".join([listed, *comments])
