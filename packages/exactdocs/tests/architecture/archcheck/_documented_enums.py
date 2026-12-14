"""Find text fields, parameters, results and aliases whose documentation lists their values.

A ``str`` described as "`import`, `refresh` or `push`" has a closed set of values that only the
prose states. The type should state it: an ``enum.StrEnum``, or a ``Literal`` for a set local
to one function or module. ``_value_lists`` says which lists count.

What is read, for ``str``, ``str | None``, ``Annotated``/``Final`` of it, a collection of it
and a name that is an alias of it anywhere in the workspace:

- a class field: its attribute docstring and the ``description=`` or ``help=`` of any call in
  its annotation or default (``Field``, ``Query``, ``Path``, ``Header``, ``Body``,
  ``Parameter``);
- a parameter: its ``Args:`` entry and the same calls in its annotation or default;
- a result: the ``Returns:`` section, or the whole docstring of a property;
- ``self.x: str`` in a method, from the docstring after it;
- an alias: ``type X = str``, ``X: TypeAlias = str``, ``X = str`` and ``NewType("X", str)``,
  from the docstring after it or the comments beside it.

A description may be a literal, an f-string, a concatenation or a constant of the same module.
Known limits. Not read: ``dict`` and ``Mapping`` keys, ``*args`` and ``**kwargs`` and a
description held in a constant of another module. An alias is matched by its bare name.
``DOCUMENTED_ENUM_EXCEPTIONS`` holds the reviewed false positives.
"""

import ast
from collections.abc import Iterable, Iterator

from archcheck._statements import assignments
from archcheck._syntax import arg_entries, definitions, followed_by_docstring, name_of, sections
from archcheck._value_lists import listed_values
from archcheck.constants import (
    ARGS_SECTIONS,
    DESCRIPTION_KEYWORDS,
    DOCUMENTED_ENUM_EXCEPTIONS,
    PROPERTY_DECORATORS,
    RETURNS_SECTIONS,
    TEXT_COLLECTIONS,
    TEXT_WRAPPERS,
)
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule

type Candidate = tuple[int, str, str]
"""One documented text value: its line, its qualified name and what documents it."""


def _is_text(annotation: ast.expr | None, aliases: frozenset[str]) -> bool:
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
            return _is_text(left, aliases) or _is_text(right, aliases)
        case ast.Subscript(value=outer, slice=inner):
            items = inner.elts if isinstance(inner, ast.Tuple) else [inner]
            if name_of(outer) in TEXT_WRAPPERS:
                return _is_text(items[0], aliases)
            return name_of(outer) in TEXT_COLLECTIONS and any(_is_text(i, aliases) for i in items)
        case _:
            return False


def _folded(expr: ast.expr, strings: dict[str, ast.expr]) -> str:
    """Text of a literal, an f-string, a concatenation or a string constant of the module.

    Args:
        expr: Value of a ``description=`` or ``help=`` keyword.
        strings: Module-level assignments by name.

    Returns:
        The text that can be read without running code; empty for anything else.
    """
    match expr:
        case ast.Constant(value=str(text)):
            return text
        case ast.JoinedStr(values=parts):
            return "".join(_folded(part, strings) for part in parts)
        case ast.BinOp(op=ast.Add(), left=left, right=right):
            return _folded(left, strings) + _folded(right, strings)
        case ast.Name(id=name) if name in strings:
            return _folded(strings.pop(name), strings)  # popped: a cycle ends here
        case _:
            return ""


def _described(strings: dict[str, ast.expr], *nodes: ast.AST | None) -> str:
    """Descriptions given to any call inside an annotation or a default.

    Args:
        strings: Module-level assignments by name.
        *nodes: Annotation and default of one field or parameter; None for a missing one.

    Returns:
        Every ``description=`` and ``help=`` text, joined by spaces.
    """
    return " ".join(
        _folded(keyword.value, dict(strings))
        for node in nodes
        if node is not None
        for call in ast.walk(node)
        if isinstance(call, ast.Call)
        for keyword in call.keywords
        if keyword.arg in DESCRIPTION_KEYWORDS
    )


def _alias_value(statement: ast.stmt) -> tuple[str, ast.expr] | None:
    """Name and aliased type of a module-level alias statement.

    Args:
        statement: Any module-level statement.

    Returns:
        The name and what it stands for, or None when the statement binds no alias.
    """
    match statement:
        case ast.TypeAlias(name=ast.Name(id=name), value=value):
            return name, value
        case ast.AnnAssign(target=ast.Name(id=name), annotation=kind, value=ast.expr() as value):
            return (name, value) if name_of(kind) == "TypeAlias" else None
        case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=func, args=[_, base])):
            return (name, base) if name_of(func) == "NewType" else None
        case ast.Assign(targets=[ast.Name(id=name)], value=ast.Name() as value):
            return name, value
        case _:
            return None


def alias_names(modules: Iterable[Module]) -> frozenset[str]:
    """Names bound to ``str`` at module level anywhere in the workspace.

    Args:
        modules: Every source module of the report.

    Returns:
        Bare alias names. A field typed with one is read as text, whatever module it is in.
    """
    return frozenset(
        found[0]
        for module in modules
        for statement in module.tree.body
        if (found := _alias_value(statement)) and _is_text(found[1], frozenset())
    )


def _aliases(module: Module) -> Iterator[Candidate]:
    """Every module-level alias of ``str`` with its docstring and the comments beside it.

    Args:
        module: The parsed source.

    Yields:
        Each alias with what documents it.
    """
    lines = module.source.splitlines()
    for statement, text in followed_by_docstring(module.tree.body):
        found = _alias_value(statement)
        if not found or not _is_text(found[1], frozenset()):
            continue
        start = statement.lineno - 1
        while start and lines[start - 1].lstrip().startswith("#"):
            start -= 1
        comments = [line.partition("#")[2] for line in lines[start : statement.end_lineno]]
        yield statement.lineno, found[0], " ".join([text, *comments])


def _fields(
    body: list[ast.stmt], owner: str, strings: dict[str, ast.expr], aliases: frozenset[str]
) -> Iterator[Candidate]:
    """Annotated text fields of a class body, and ``self.x: str`` of a method body.

    Args:
        body: Statements of a class or a function.
        owner: Qualified name of the class the fields belong to.
        strings: Module-level assignments by name.
        aliases: Names bound to ``str`` somewhere in the workspace.

    Yields:
        Each field with its docstring and descriptions.
    """
    for statement, text in followed_by_docstring(body):
        match statement:
            case ast.AnnAssign(
                target=ast.Name(id=name) | ast.Attribute(value=ast.Name(id="self"), attr=name),
                annotation=annotation,
                value=value,
            ) if _is_text(annotation, aliases):
                described = _described(strings, annotation, value)
                yield statement.lineno, f"{owner}.{name}", f"{text} {described}"


def _signature(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    name: str,
    strings: dict[str, ast.expr],
    aliases: frozenset[str],
) -> Iterator[Candidate]:
    """Text parameters and the text result of one function.

    Args:
        node: The function definition.
        name: Its qualified name.
        strings: Module-level assignments by name.
        aliases: Names bound to ``str`` somewhere in the workspace.

    Yields:
        Each parameter, then the result (a property is documented by its whole docstring).
    """
    docstring = ast.get_docstring(node) or ""
    found = sections(docstring)
    entries = {k: v for s in ARGS_SECTIONS for k, v in arg_entries(found.get(s, [])).items()}
    spec = node.args
    positional = [*spec.posonlyargs, *spec.args]
    defaults = [*[None] * (len(positional) - len(spec.defaults)), *spec.defaults]
    for arg, default in zip(
        [*positional, *spec.kwonlyargs], [*defaults, *spec.kw_defaults], strict=True
    ):
        if _is_text(arg.annotation, aliases):
            described = _described(strings, arg.annotation, default)
            text = f"{entries.get(arg.arg, '')} {described}"
            yield arg.lineno, f"{name}.{arg.arg}", text
    if _is_text(node.returns, aliases):
        if PROPERTY_DECORATORS & {name_of(d) for d in node.decorator_list}:
            yield node.lineno, name, docstring
        else:
            lines = [line for s in RETURNS_SECTIONS for line in found.get(s, [])]
            yield node.lineno, f"{name}.return", " ".join(lines)


def candidates(module: Module, aliases: frozenset[str]) -> Iterator[Candidate]:
    """Every documented text value of a module.

    Args:
        module: The parsed source.
        aliases: Names bound to ``str`` somewhere in the workspace.

    Yields:
        Fields, parameters, results and aliases, each with what documents it.
    """
    strings = {name: value for node in module.tree.body for name, value in assignments(node)}
    for node, name, _ in definitions(module.tree):
        if isinstance(node, ast.ClassDef):
            yield from _fields(node.body, name, strings, aliases)
        else:
            yield from _signature(node, name, strings, aliases)
            yield from _fields(node.body, name.rpartition(".")[0], strings, aliases)
    yield from _aliases(module)


def exception_key(module: Module, symbol: str) -> str:
    """Key of a finding in ``DOCUMENTED_ENUM_EXCEPTIONS``.

    Args:
        module: The module that declares it.
        symbol: Its qualified name in the module.

    Returns:
        ``domain/module:Owner.field``, the module path without the ``exactdocs.`` root.
    """
    return f"{module.name.removeprefix('exactdocs.').replace('.', '/')}:{symbol}"


def documented_enums(module: Module, aliases: frozenset[str]) -> Iterator[Violation]:
    """Report each text value whose documentation lists a closed set of values.

    Args:
        module: The parsed source.
        aliases: Names bound to ``str`` somewhere in the workspace.

    Yields:
        One ``documented-enum`` finding per field, parameter, result or alias.
    """
    for line, symbol, text in candidates(module, aliases):
        values = listed_values(text)
        if values and exception_key(module, symbol) not in DOCUMENTED_ENUM_EXCEPTIONS:
            listed = ", ".join(values)
            yield module.violation(
                line,
                rule=Rule.DOCUMENTED_ENUM,
                symbol=symbol,
                message=f"`{symbol}` is a str documented as {listed}: use a StrEnum, "
                "or a Literal for a set local to one function or module",
            )
