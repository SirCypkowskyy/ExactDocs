"""Aliases of ``str``, and which annotations are text.

An alias is ``type X = str``, ``X: TypeAlias = str``, ``X = str`` or ``NewType("X", str)`` at
module level. A field typed with one is text, whatever module it is in: aliases are matched by
their bare name. An alias that the workspace gives two or more constants is a closed set by
structure, so its constants are reported as its values even when no prose lists them. A value
built at run time (``X(row.kind)``) is a conversion at a boundary and does not make the set
open. In a class body only constants annotated ``Final`` or ``ClassVar``, and unannotated ones,
count: ``a: X = "v"``, ``a: X | None = X("v")`` or ``a: Annotated[X, ...] = ...`` there is a
field's default, not a member of the set.

Known limits. Not read as constants: ``A, B = X("a"), X("b")`` and a value passed by keyword
(``X(value="a")``).
"""

import ast
from collections.abc import Iterable, Iterator

from archcheck.constants import TEXT_COLLECTIONS, TEXT_WRAPPERS
from archcheck.source import Module, followed_by_docstring, name_of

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
            if name_of(outer) in TEXT_WRAPPERS:  # ``Optional[()]`` wraps nothing
                return bool(items) and is_text(items[0], aliases)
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


def _constant(statement: ast.stmt, *, in_class: bool) -> tuple[str, str] | None:
    """Alias and value of a constant declared with an alias of ``str``.

    Args:
        statement: A statement of a module or class body.
        in_class: Whether the statement is in a class body, where an annotation other than
            ``Final`` or ``ClassVar`` makes it a field.

    Returns:
        The alias and the literal for ``A: Final[X] = X("v")``, ``A: Final[X] = "v"`` (or
        ``ClassVar``), ``A: X = ...`` (module only), ``A: Final = X("v")`` and ``A = X("v")``;
        None for anything else.
    """
    match statement:
        case ast.AnnAssign(annotation=annotation, value=ast.expr() as value):
            pass
        case ast.Assign(value=value):
            annotation = None
        case _:
            return None
    match value:
        case ast.Call(func=ast.Name(id=built), args=[ast.Constant(value=str(text))]):
            pass
        case ast.Constant(value=str(text)):
            built = ""
        case _:
            return None
    marked = annotation is not None and name_of(annotation) in {"Final", "ClassVar"}
    if in_class and annotation is not None and not marked:
        return None
    match annotation:
        case ast.Subscript(slice=ast.Name(id=alias)) if marked:
            return alias, text
        case ast.Name(id=alias) if not marked:
            return alias, text
        case _:
            return (built, text) if built else None


def text_aliases(modules: Iterable[Module]) -> dict[str, list[str]]:
    """Aliases of ``str`` anywhere in the workspace, each with its constants.

    Args:
        modules: Every source module of the report.

    Returns:
        Bare alias name to the values that module and class bodies declare with it.
    """
    trees = [module.tree for module in modules]
    found: dict[str, list[str]] = {
        alias[0]: [] for tree in trees for statement in tree.body if (alias := _alias(statement))
    }
    for tree in trees:
        for scope in ast.walk(tree):
            if isinstance(scope, ast.Module | ast.ClassDef):
                in_class = isinstance(scope, ast.ClassDef)
                constants = (_constant(s, in_class=in_class) for s in scope.body)
                for alias, text in filter(None, constants):
                    if alias in found:
                        found[alias].append(text)
    return found


def alias_candidates(module: Module) -> Iterator[Candidate]:
    """Every module-level alias of ``str`` with its docstring and the comments beside it.

    Args:
        module: The parsed source.

    Yields:
        Each alias with what documents it.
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
        yield statement.lineno, found[0], " ".join([text, *comments])
