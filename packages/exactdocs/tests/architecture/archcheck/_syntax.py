"""Inspect names and documentation in Python syntax trees."""

import ast
from collections.abc import Iterator


def name_of(node: ast.expr) -> str:
    """Last dotted component of a name, attribute or subscripted generic.

    Args:
        node: An annotation, base class or decorator expression.

    Returns:
        ``Final`` for ``typing.Final[int]``, ``BaseModel`` for ``pydantic.BaseModel`` and so on;
        an empty string for anything else.
    """
    match node:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case ast.Subscript(value=value) | ast.Call(func=value):
            return name_of(value)
        case _:
            return ""


def docstring_text(node: ast.stmt | None) -> str | None:
    """Read a bare string literal, which is a docstring where it follows an assignment.

    Args:
        node: The statement after an assignment, or None at the end of a body.

    Returns:
        The literal's text, or None when ``node`` is no string expression statement.
    """
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return node.value.value if isinstance(node.value.value, str) else None
    return None


def is_docstring(node: ast.stmt | None) -> bool:
    """Tell whether a statement is a bare string literal (an attribute docstring).

    Args:
        node: The statement after an assignment, or None at the end of a body.

    Returns:
        True when ``node`` is a string expression statement.
    """
    return docstring_text(node) is not None


def attribute_docstrings(body: list[ast.stmt]) -> Iterator[tuple[ast.stmt, str | None]]:
    """Pair each statement of a body with the string literal on the next line.

    Args:
        body: A module or class body.

    Yields:
        Each statement and the attribute docstring that follows it, if any.
    """
    for index, node in enumerate(body):
        yield node, docstring_text(body[index + 1] if index + 1 < len(body) else None)


def followed_by_docstring(body: list[ast.stmt]) -> Iterator[tuple[ast.stmt, bool]]:
    """Pair each statement of a body with whether the next one is a docstring.

    Args:
        body: A module or class body.

    Yields:
        Each statement and True when an attribute docstring follows it.
    """
    for node, text in attribute_docstrings(body):
        yield node, text is not None


def literal_true(value: ast.expr) -> bool:
    """Check a flag without evaluating code.

    Args:
        value: The expression assigned to a keyword.

    Returns:
        Whether the flag is literally True.
    """
    return isinstance(value, ast.Constant) and value.value is True


def definitions(
    node: ast.AST, prefix: str = "", *, in_class: bool = False
) -> Iterator[tuple[ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, str, bool]]:
    """Walk classes and functions without losing their lexical scope.

    Args:
        node: Any enclosing syntax node.
        prefix: Qualified name of the enclosing scope with a trailing dot.
        in_class: Whether this scope belongs to a class.

    Yields:
        The definition, its qualified name and whether it is directly in a class.
    """
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + child.name
            yield child, name, in_class
            yield from definitions(child, name + ".", in_class=isinstance(child, ast.ClassDef))
        else:
            yield from definitions(child, prefix, in_class=in_class)


def is_private(name: str) -> bool:
    """Distinguish private Python names from special metadata.

    Args:
        name: A single path segment or binding.

    Returns:
        True for leading underscores except double-ended dunder names.
    """
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))
