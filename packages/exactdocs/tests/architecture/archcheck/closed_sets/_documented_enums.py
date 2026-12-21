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
- a result: the ``Returns:`` or ``Yields:`` section, or the whole docstring of a property;
- ``self.x: str`` in a method, from the docstring after it;
- an alias: ``type X = str``, ``X: TypeAlias = str``, ``X = str`` and ``NewType("X", str)``,
  from the docstring after it or the comments beside it (``_text_aliases``). An alias with
  two or more constants declared with it is a closed set whatever its documentation says.

A description may be a literal, an f-string, a concatenation or a constant of the same module.
An f-string that joins a tuple constant (``{', '.join(SORT_FIELDS)}``) reads as the constant's
values in code quotes, wherever the constant is declared (``_text_tuples``).
Known limits. Not read: ``dict`` and ``Mapping`` keys, ``*args`` and ``**kwargs`` and a
description held in a constant of another module. An alias is matched by its bare name.
``DOCUMENTED_ENUM_EXCEPTIONS`` holds the reviewed false positives.
"""

import ast
from collections.abc import Iterator, Mapping

from archcheck.closed_sets._text_aliases import Candidate, alias_candidates, is_text
from archcheck.closed_sets._value_lists import listed_values
from archcheck.constants import (
    ARGS_SECTIONS,
    DESCRIPTION_KEYWORDS,
    DOCUMENTED_ENUM_EXCEPTIONS,
    PROPERTY_DECORATORS,
    RETURNS_SECTIONS,
    YIELDS_SECTIONS,
)
from archcheck.rules import Rule
from archcheck.source import (
    Module,
    Violation,
    arg_entries,
    assignments,
    definitions,
    followed_by_docstring,
    name_of,
    sections,
)


def _items(expr: ast.expr, strings: dict[str, ast.expr]) -> list[str]:
    """String items of a tuple or list display, with the items of any constant starred in it.

    Args:
        expr: A tuple or list display.
        strings: Module-level assignments and workspace tuple constants by name.

    Returns:
        Each string literal in order; a starred name adds its own items.
    """
    found = []
    for item in expr.elts if isinstance(expr, ast.Tuple | ast.List) else []:
        match item:
            case ast.Constant(value=str(text)):
                found.append(text)
            case ast.Starred(value=ast.Name(id=name)) if name in strings:
                found.extend(_items(strings.pop(name), strings))  # popped: a cycle ends here
    return found


def _folded(expr: ast.expr, strings: dict[str, ast.expr]) -> str:
    """Text of a literal, an f-string, a concatenation or a string constant of the module.

    Args:
        expr: Value of a ``description=`` or ``help=`` keyword.
        strings: Module-level assignments and workspace tuple constants by name.

    Returns:
        The text that can be read without running code, with a joined tuple constant as its
        values in code quotes; empty for anything else.
    """
    match expr:
        case ast.Constant(value=str(text)):
            return text
        case ast.JoinedStr(values=parts):
            return "".join(_folded(part, strings) for part in parts)
        case ast.FormattedValue(
            value=ast.Call(
                func=ast.Attribute(value=ast.Constant(value=str(joiner)), attr="join"),
                args=[ast.Name(id=name)],
            )
        ) if name in strings:
            return joiner.join(f"`{item}`" for item in _items(strings.pop(name), strings))
        case ast.BinOp(op=ast.Add(), left=left, right=right):
            return _folded(left, strings) + _folded(right, strings)
        case ast.Name(id=name) if name in strings:
            return _folded(strings.pop(name), strings)  # popped: a cycle ends here
        case _:
            return ""


def _described(strings: dict[str, ast.expr], *nodes: ast.AST | None) -> str:
    """Descriptions given to any call inside an annotation or a default.

    Args:
        strings: Module-level assignments and workspace tuple constants by name.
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


def _fields(
    body: list[ast.stmt],
    owner: str,
    strings: dict[str, ast.expr],
    aliases: Mapping[str, list[str]],
    target: type[ast.Name | ast.Attribute] = ast.Name,
) -> Iterator[Candidate]:
    """Annotated text fields of a class body, or ``self.x: str`` of a method body.

    Args:
        body: Statements of a class, or of a method (then only ``self.x`` is a field).
        owner: Qualified name of the class the fields belong to.
        strings: Module-level assignments and workspace tuple constants by name.
        aliases: Aliases of ``str`` in the workspace (``text_aliases``).
        target: How the body names a field: a bare name, or an attribute of ``self``.

    Yields:
        Each field with its docstring and descriptions.
    """
    for statement, text in followed_by_docstring(body):
        match statement:
            case ast.AnnAssign(
                target=ast.Name(id=name) | ast.Attribute(value=ast.Name(id="self"), attr=name),
                annotation=annotation,
                value=value,
            ) if is_text(annotation, aliases) and isinstance(statement.target, target):
                described = _described(strings, annotation, value)
                yield statement.lineno, f"{owner}.{name}", f"{text} {described}"


def _signature(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    name: str,
    strings: dict[str, ast.expr],
    aliases: Mapping[str, list[str]],
) -> Iterator[Candidate]:
    """Text parameters and the text result of one function.

    Args:
        node: The function definition.
        name: Its qualified name.
        strings: Module-level assignments and workspace tuple constants by name.
        aliases: Aliases of ``str`` in the workspace (``text_aliases``).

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
        if is_text(arg.annotation, aliases):
            described = _described(strings, arg.annotation, default)
            text = f"{entries.get(arg.arg, '')} {described}"
            yield arg.lineno, f"{name}.{arg.arg}", text
    if is_text(node.returns, aliases):
        if PROPERTY_DECORATORS & {name_of(d) for d in node.decorator_list}:
            yield node.lineno, name, docstring
        else:
            lines = [line for s in RETURNS_SECTIONS | YIELDS_SECTIONS for line in found.get(s, [])]
            yield node.lineno, f"{name}.return", " ".join(lines)


def candidates(
    module: Module, aliases: Mapping[str, list[str]], tuples: Mapping[str, ast.expr]
) -> Iterator[Candidate]:
    """Every documented text value of a module.

    Args:
        module: The parsed source.
        aliases: Aliases of ``str`` in the workspace (``text_aliases``).
        tuples: Tuple constants in the workspace (``text_tuples``).

    Yields:
        Fields, parameters, results and aliases, each with what documents it.
    """
    local = {name: value for node in module.tree.body for name, value in assignments(node)}
    strings = {**tuples, **local}
    for node, name, _ in definitions(module.tree):
        if isinstance(node, ast.ClassDef):
            yield from _fields(node.body, name, strings, aliases)
        else:
            yield from _signature(node, name, strings, aliases)
            if owner := name.rpartition(".")[0]:
                yield from _fields(node.body, owner, strings, aliases, ast.Attribute)
    yield from alias_candidates(module)


def exception_key(module: Module, symbol: str) -> str:
    """Key of a finding in ``DOCUMENTED_ENUM_EXCEPTIONS``.

    Args:
        module: The module that declares it.
        symbol: Its qualified name in the module.

    Returns:
        ``domain/module:Owner.field``, the module path without the ``exactdocs.`` root.
    """
    return f"{module.name.removeprefix('exactdocs.').replace('.', '/')}:{symbol}"


def documented_enums(
    module: Module, aliases: Mapping[str, list[str]], tuples: Mapping[str, ast.expr]
) -> Iterator[Violation]:
    """Report each text value whose documentation lists a closed set of values.

    Args:
        module: The parsed source.
        aliases: Aliases of ``str`` in the workspace (``text_aliases``).
        tuples: Tuple constants in the workspace (``text_tuples``).

    Yields:
        One ``documented-enum`` finding per field, parameter, result or alias.
    """
    for line, symbol, text in candidates(module, aliases, tuples):
        constants = [] if "." in symbol else aliases.get(symbol, [])  # only an alias has no dot
        values = constants if len(constants) > 1 else listed_values(text)
        if values and exception_key(module, symbol) not in DOCUMENTED_ENUM_EXCEPTIONS:
            listed = ", ".join(values)
            yield module.violation(
                line,
                rule=Rule.DOCUMENTED_ENUM,
                symbol=symbol,
                message=f"`{symbol}` is a str documented as {listed}: use a StrEnum, "
                "or a Literal for a set local to one function or module",
            )
