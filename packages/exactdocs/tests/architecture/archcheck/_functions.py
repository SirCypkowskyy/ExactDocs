"""Check function and method docstrings."""

import ast
from collections.abc import Iterator

from archcheck._context import Context
from archcheck._syntax import name_of
from archcheck.constants import (
    ACCESSORS,
    ARG_ENTRY,
    ARGS_SECTIONS,
    NO_VALUE,
    PROPERTY_DECORATORS,
    RETURNS_SECTIONS,
    SCOPES,
    SECTION,
    YIELDS_SECTIONS,
)
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def _decorators(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> set[str]:
    """Names of a definition's decorators.

    Args:
        node: A function or class definition.

    Returns:
        ``{"property", "setter", ...}``: the last dotted component of each decorator.
    """
    return {name_of(decorator) for decorator in node.decorator_list}


def _sections(docstring: str) -> dict[str, list[str]]:
    """Split a Google-style docstring into its sections.

    Args:
        docstring: The cleaned docstring (``ast.get_docstring``).

    Returns:
        Section name (``Args``, ``Returns``...) to the lines under it.
    """
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in docstring.splitlines():
        header = SECTION.match(line)
        if header and not header["indent"]:
            current = sections.setdefault(header["name"], [])
        elif current is not None and line and not line[0].isspace():
            current = None  # free text after the sections
        elif current is not None:
            current.append(line)
    return sections


def _documented_args(lines: list[str]) -> set[str]:
    """Parameter names listed in an ``Args:`` section.

    Args:
        lines: The section's lines, still indented.

    Returns:
        The names at the section's first indentation level, without ``*``/``**``.
    """
    entries = [line for line in lines if line.strip()]
    if not entries:
        return set()
    indent = min(len(line) - len(line.lstrip()) for line in entries)
    names = set()
    for line in entries:
        if len(line) - len(line.lstrip()) == indent:
            entry = ARG_ENTRY.match(line.strip())
            if entry:
                names.add(entry[1])
    return names


def _own_nodes(function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[ast.AST]:
    """Walk a function body without descending into nested functions, classes or lambdas.

    Args:
        function: The function to walk.

    Yields:
        Every node that belongs to this function's own code.
    """
    stack: list[ast.AST] = [node for node in function.body if not isinstance(node, SCOPES)]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(child for child in ast.iter_child_nodes(node) if not isinstance(child, SCOPES))


def _returns_value(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Tell whether a function hands a value back to its caller.

    Args:
        function: The function definition.

    Returns:
        False for a ``-> None``/``NoReturn``/``Never`` annotation; with no annotation, whether
        a ``return`` statement carries a value.
    """
    if function.returns is not None:
        annotation = function.returns
        if isinstance(annotation, ast.Constant) and annotation.value is None:
            return False
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            return annotation.value.strip() not in NO_VALUE  # a string annotation, `-> "None"`
        return name_of(annotation) not in NO_VALUE
    return any(
        isinstance(node, ast.Return) and node.value is not None for node in _own_nodes(function)
    )


def _is_generator(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Tell whether a function is a generator.

    Args:
        function: The function definition.

    Returns:
        True when its own body contains ``yield`` or ``yield from``.
    """
    return any(isinstance(node, (ast.Yield, ast.YieldFrom)) for node in _own_nodes(function))


def _parameters(function: ast.FunctionDef | ast.AsyncFunctionDef, *, method: bool) -> list[str]:
    """Parameters a docstring must document.

    Args:
        function: The function definition.
        method: Whether it is defined directly in a class body.

    Returns:
        Every parameter name, without ``self``/``cls`` of a method and the ``_`` placeholder.
    """
    arguments = function.args
    positional = [*arguments.posonlyargs, *arguments.args]
    if method and "staticmethod" not in _decorators(function) and positional:
        positional = positional[1:]
    every = [*positional, arguments.vararg, *arguments.kwonlyargs, arguments.kwarg]
    return [arg.arg for arg in every if arg is not None and arg.arg != "_"]


def _check_function(
    module: Module,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    *,
    method: bool,
    qualname: str,
) -> Iterator[Violation]:
    """A function has a docstring that documents its parameters and its result.

    Args:
        module: The parsed source.
        function: The function definition.
        method: Whether it is defined directly in a class body.
        qualname: Its qualified name in the module (``Class.method``, ``outer.inner``).

    Yields:
        Every broken docstring rule.
    """
    decorators = _decorators(function)
    if "overload" in decorators:
        return
    docstring = ast.get_docstring(function)
    if docstring is None:
        yield module.violation(
            function.lineno,
            rule=Rule.FUNCTION_WITHOUT_DOCSTRING,
            message=f"document `{qualname}` (Google style; private functions too)",
        )
        return
    sections = _sections(docstring)
    expected = _parameters(function, method=method)
    documented = set().union(*(_documented_args(sections.get(s, [])) for s in ARGS_SECTIONS))
    missing = [name for name in expected if name not in documented]
    if missing:
        yield module.violation(
            function.lineno,
            rule=Rule.DOCSTRING_MISSING_ARGS,
            message=f"`{qualname}`: list {', '.join(missing)} under `Args:`",
        )
    if decorators & PROPERTY_DECORATORS or decorators & ACCESSORS:
        return
    if not _returns_value(function):
        return
    generator = _is_generator(function)
    wanted = YIELDS_SECTIONS if generator else RETURNS_SECTIONS
    if not wanted & sections.keys():
        yield module.violation(
            function.lineno,
            rule=Rule.DOCSTRING_MISSING_RETURNS,
            message=(
                f"`{qualname}`: describe the result under `{'Yields' if generator else 'Returns'}:`"
            ),
        )


def check(module: Module, context: Context) -> Iterator[Violation]:
    """Check the documentation of every function and method.

    Args:
        module: The parsed source.
        context: Definitions and resolved models for this module.

    Yields:
        Each violation in this module.
    """
    for node, name, method in context.definitions:
        if not isinstance(node, ast.ClassDef):
            yield from _check_function(module, node, method=method, qualname=name)
