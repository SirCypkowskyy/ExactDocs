"""Find text fields and parameters whose documentation lists their allowed values.

A ``str`` (also ``str | None`` and a ``list``, ``tuple`` or another collection of ``str``)
described as "`import`, `refresh` or `push`" has a closed set of values that only the prose
states. The type should state it: an ``enum.StrEnum``, or a ``Literal`` where an enumeration
is clearly too much. The rule reads the attribute docstring of a class field, a literal
``Field(description=...)`` and the parameter's entry under ``Args:``.

A list counts when two or more code-quoted values are joined by "or", or follow "one of" or
"either". A value may carry a note in parentheses ("`bm25` (the default), `vector` or
`hybrid`"). Prose that merely mentions values does not count:

- examples, after "e.g.", "for example", "such as" or "like";
- names of other things, straight after "a", "an" or "the" ("the `width` or `height`
  attribute");
- an open set, where the list continues with prose ("`admin` or `user`, or the group's
  name");
- formats and placeholders: a value with ``<``, ``{``, ``=``, ``#``, ``@``, ``?`` or ``://``,
  or a longer one that ends in ``/``.

Known limits. The rule misses a description held in a constant or built by an expression, a
list written without code quotes, and a list joined only by commas or "and". An alias of
``str`` (``type X = str`` or ``X: TypeAlias = str``) is reported itself, from its docstring or
the comments beside it; a field typed through it is not. ``DOCUMENTED_ENUM_EXCEPTIONS`` in
``constants.py`` holds the reviewed false positives the filters above let through, by domain
and qualified name, so moving a module keeps its entry.
"""

import ast
from collections.abc import Iterator

from archcheck._syntax import definitions, name_of
from archcheck.constants import (
    ARG_ENTRY,
    ARGS_SECTIONS,
    CLOSED_LEAD,
    DOCUMENTED_ENUM_EXCEPTIONS,
    FORMAT_VALUE,
    PROSE_LEAD,
    PROSE_TAIL,
    QUOTED_VALUE,
    VALUE_LIST,
)
from archcheck.diagnostic import Violation
from archcheck.module import Module


def _is_text(annotation: ast.expr) -> bool:
    """Whether an annotation is ``str``, optionally nullable, annotated or in a collection.

    Args:
        annotation: Annotation of a field or parameter.

    Returns:
        True for ``str``, ``str | None``, ``Annotated[str, ...]``, ``list[str]`` and the like.
    """
    match annotation:
        case ast.Name(id="str"):
            return True
        case ast.BinOp(op=ast.BitOr(), left=left, right=right):
            return _is_text(left) or _is_text(right)
        case ast.Subscript(value=outer, slice=inner):
            items = inner.elts if isinstance(inner, ast.Tuple) else [inner]
            if name_of(outer) == "Annotated":
                return _is_text(items[0])
            collections = {
                "list",
                "tuple",
                "set",
                "frozenset",
                "Sequence",
                "Collection",
                "Optional",
            }
            return name_of(outer) in collections and any(_is_text(item) for item in items)
        case _:
            return False


def listed_values(text: str) -> list[str]:
    """Values a description offers as the alternatives of a closed set.

    Args:
        text: Docstring, ``Field`` description or ``Args:`` entry of one field.

    Returns:
        The values of the first list that counts, or nothing when the text only mentions values.
    """
    text = " ".join(text.split())
    for run in VALUE_LIST.finditer(text):
        before, after = text[: run.start()], text[run.end() :]
        values = [value[1] for value in QUOTED_VALUE.finditer(run[0])]
        joined = " or " in QUOTED_VALUE.sub("", run[0])
        if not joined and not CLOSED_LEAD.search(before):
            continue
        if PROSE_LEAD.search(before) or PROSE_TAIL.match(after):
            continue
        if any(FORMAT_VALUE.search(value) for value in values):
            continue
        return values
    return []


def _description(node: ast.AST | None) -> str:
    """Literal ``description=`` of a ``Field(...)`` call in a default or an annotation.

    Args:
        node: Annotation or default value, or None when there is neither.

    Returns:
        The description, or an empty string when there is none or it is not a literal.
    """
    for call in ast.walk(node) if node else ():
        if isinstance(call, ast.Call) and name_of(call.func) == "Field":
            for keyword in call.keywords:
                value = keyword.value
                if (
                    keyword.arg == "description"
                    and isinstance(value, ast.Constant)
                    and isinstance(value.value, str)
                ):
                    return value.value
    return ""


def _entries(function: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, str]:
    """Text of each parameter's entry under ``Args:``, continuation lines included.

    Args:
        function: Function whose docstring is read.

    Returns:
        Parameter name to its description; empty without a docstring.
    """
    lines: list[str] = []
    inside = False
    for line in (ast.get_docstring(function) or "").splitlines():
        if line[:1].strip():  # a line at the margin opens or closes a section
            inside = line.rstrip(":") in ARGS_SECTIONS and line.endswith(":")
        elif inside and line.strip():
            lines.append(line)
    indent = min((len(line) - len(line.lstrip()) for line in lines), default=0)
    entries: dict[str, str] = {}
    current = ""
    for line in lines:
        entry = ARG_ENTRY.match(line.strip()) if len(line) - len(line.lstrip()) == indent else None
        if entry:
            current = entry[1]
            entries[current] = line.strip()[entry.end() :]
        elif current:
            entries[current] += " " + line.strip()
    return entries


def _candidates(module: Module) -> Iterator[tuple[int, str, str]]:
    """Every text field and parameter with what documents it.

    Args:
        module: The parsed source.

    Yields:
        Line, qualified name and documentation of each ``str`` field or parameter.
    """
    for node, name, _ in definitions(module.tree):
        if isinstance(node, ast.ClassDef):
            for statement, following in zip(node.body, [*node.body[1:], None], strict=False):
                if (
                    isinstance(statement, ast.AnnAssign)
                    and isinstance(statement.target, ast.Name)
                    and _is_text(statement.annotation)
                ):
                    match following:
                        case ast.Expr(value=ast.Constant(value=str(text))):
                            pass
                        case _:
                            text = ""
                    text += " " + _description(statement.value)
                    text += " " + _description(statement.annotation)
                    yield statement.lineno, f"{name}.{statement.target.id}", text
            continue
        entries = _entries(node)
        arguments = node.args
        for arg in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs):
            if arg.annotation and _is_text(arg.annotation):
                text = f"{entries.get(arg.arg, '')} {_description(arg.annotation)}"
                yield node.lineno, f"{name}.{arg.arg}", text


def _aliases(module: Module) -> Iterator[tuple[int, str, str]]:
    """Every module-level alias of ``str`` with its docstring and the comments beside it.

    Args:
        module: The parsed source.

    Yields:
        Line, name and documentation of each ``type X = str`` or ``X: TypeAlias = str``.
    """
    lines = module.source.splitlines()
    body = module.tree.body
    for statement, following in zip(body, [*body[1:], None], strict=False):
        match statement:
            case ast.TypeAlias(name=ast.Name(id=name), value=value) if _is_text(value):
                pass
            case ast.AnnAssign(
                target=ast.Name(id=name), annotation=kind, value=ast.expr() as value
            ) if name_of(kind) == "TypeAlias" and _is_text(value):
                pass
            case _:
                continue
        match following:
            case ast.Expr(value=ast.Constant(value=str(text))):
                pass
            case _:
                text = ""
        start = statement.lineno - 1
        while start and lines[start - 1].lstrip().startswith("#"):
            start -= 1
        comments = [line.partition("#")[2] for line in lines[start : statement.end_lineno]]
        yield statement.lineno, name, " ".join([text, *comments])


def documented_enums(module: Module) -> Iterator[Violation]:
    """Report each text field or parameter whose documentation lists a closed set of values.

    Args:
        module: The parsed source.

    Yields:
        One ``documented-enum`` finding per field or parameter, named ``Owner.field``.
    """
    for line, symbol, text in (*_candidates(module), *_aliases(module)):
        values = listed_values(text)
        if values and f"{module.domain}:{symbol}" not in DOCUMENTED_ENUM_EXCEPTIONS:
            yield module.violation(
                line,
                rule="documented-enum",
                symbol=symbol,
                message=f"`{symbol}` is a str documented as {', '.join(values)}: use a StrEnum",
            )
