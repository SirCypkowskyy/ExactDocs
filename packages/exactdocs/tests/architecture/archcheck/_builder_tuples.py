"""Find positional records at the outer boundary of a builder result."""

import ast
from collections.abc import Iterator
from typing import Literal

from archcheck._index import Index
from archcheck._statements import assignments, dotted, statements
from archcheck.module import Module

type Shape = Literal["record", "collection"] | None


def _shape(
    expr: ast.expr, module: Module, index: Index, seen: frozenset[str] = frozenset()
) -> Shape:
    """Follow aliases and nullable results. Never descend into collection item types.

    Args:
        expr: Expression whose outer type is being checked.
        module: Module whose imports apply here.
        index: First-party modules and resolved import bindings.
        seen: Aliases already followed on this branch.

    Returns:
        The outer tuple kind, or None for other or unknown results.
    """
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.BitOr):
        return _union((expr.left, expr.right), module, index, seen)
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        try:
            return _shape(ast.parse(expr.value, mode="eval").body, module, index, seen)
        except SyntaxError:
            return None
    return _named_shape(expr, module, index, seen)


def _named_shape(expr: ast.expr, module: Module, index: Index, seen: frozenset[str]) -> Shape:
    """Resolve the outer type through imports before inspecting its parameters.

    Args:
        expr: Expression whose outer type is being checked.
        module: Module whose imports apply here.
        index: First-party modules and resolved import bindings.
        seen: Aliases already followed on this branch.

    Returns:
        The tuple kind after resolving a name or generic type.
    """
    path = dotted(expr)
    if not path:
        return None
    root, _, suffix = path.partition(".")
    binding = index.bindings[module.name].get(root) or f"{module.name}.{root}"
    target = index.resolve(".".join(filter(None, (binding, suffix))))
    if isinstance(expr, ast.Subscript):
        if target == "typing.Optional":
            return _shape(expr.slice, module, index, seen)
        if target == "typing.Union" and isinstance(expr.slice, ast.Tuple):
            return _union(expr.slice.elts, module, index, seen)
        if path == "tuple" or target in {"builtins.tuple", "typing.Tuple"}:
            return _tuple_shape(expr.slice)
    return _alias(target, index, seen)


def _union(
    choices: tuple[ast.expr, ...] | list[ast.expr],
    module: Module,
    index: Index,
    seen: frozenset[str],
) -> Shape:
    """A fixed-size variant takes priority over a homogeneous one.

    Args:
        choices: Alternative result annotations.
        module: Module whose imports apply here.
        index: First-party modules and resolved import bindings.
        seen: Aliases already followed on this branch.

    Returns:
        The most restrictive tuple kind among the alternatives.
    """
    shapes = {_shape(choice, module, index, seen) for choice in choices}
    if "record" in shapes:
        return "record"
    return "collection" if "collection" in shapes else None


def _tuple_shape(fields: ast.expr) -> Shape:
    """Two identical field types are still positional unless explicitly variadic.

    Args:
        fields: Type parameters inside the tuple subscript.

    Returns:
        Whether the tuple carries multiple fixed fields or a variable number of items.
    """
    if not isinstance(fields, ast.Tuple) or len(fields.elts) < 2:
        return None
    last = fields.elts[-1]
    return "collection" if isinstance(last, ast.Constant) and last.value is ... else "record"


def _alias(target: str, index: Index, seen: frozenset[str]) -> Shape:
    """Resolve first-party type declarations in the module that defines them.

    Args:
        target: Qualified name of the type alias.
        index: First-party modules and resolved import bindings.
        seen: Aliases already followed on this branch.

    Returns:
        The underlying tuple kind, or None for an unknown or recursive reference.
    """
    owner, _, name = target.rpartition(".")
    if target in seen or owner not in index.files:
        return None
    source = index.files[owner]
    for node in source.tree.body:
        if isinstance(node, ast.TypeAlias) and node.name.id == name:
            return _shape(node.value, source, index, seen | {target})
        for alias, value in assignments(node):
            if alias == name:
                return _shape(value, source, index, seen | {target})
    return None


def _literal(
    expr: ast.expr, bindings: dict[str, ast.expr], seen: frozenset[str] = frozenset()
) -> bool:
    """Recognize a tuple returned directly, from a local variable or from a conditional.

    Args:
        expr: Returned value to inspect.
        bindings: Earlier assignments in this function.
        seen: Aliases already followed on this branch.

    Returns:
        Whether a return expression contains a positional record at its root.
    """
    if isinstance(expr, ast.IfExp):
        return any(_literal(side, bindings, seen) for side in (expr.body, expr.orelse))
    if isinstance(expr, ast.Name) and expr.id in bindings and expr.id not in seen:
        return _literal(bindings[expr.id], bindings, seen | {expr.id})
    return isinstance(expr, ast.Tuple) and len(expr.elts) >= 2


def positional_results(
    node: ast.FunctionDef | ast.AsyncFunctionDef, module: Module, index: Index
) -> Iterator[int]:
    """Report each literal once, falling back to the annotation for a forwarded result.

    Args:
        node: Function or method in the builder inventory.
        module: Module whose imports apply here.
        index: First-party modules and resolved import bindings.

    Yields:
        Source lines for the debt report, excluding returns in nested scopes.
    """
    shape = _shape(node.returns, module, index) if node.returns else None
    if shape == "collection":
        return
    bindings = {}
    found = False
    for stmt in statements(node):
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    bindings[target.id] = stmt.value
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value:
            bindings[stmt.target.id] = stmt.value
        if isinstance(stmt, ast.Return) and stmt.value and _literal(stmt.value, bindings):
            yield stmt.lineno
            found = True
    if not found and node.returns and shape == "record":
        yield node.returns.lineno
