"""Find positional records at the outer boundary of a builder result.

A tuple display returned under ``Sequence``, ``Iterable`` or another abstract collection is a
collection by contract and is not reported. Neither is one with a starred item. A slice of a
tuple display, a sum of tuple displays and ``builtins.tuple`` of one are the tuple itself, and
a ``NewType`` stands for the type it wraps.

Known limits. The rule misses:

- a pair returned under an abstract collection, ``-> Sequence[bytes]: return hyde, agent``,
  although the #857 swap fits that annotation too: the annotation says the order carries no
  meaning, and a reviewer has to check that it does not;
- a list display such as ``return [a, b]``, and a tuple built by a comprehension;
- a tuple display added to anything but another display (``(a, b) + rest``), and one indexed
  by anything but a slice: the length then depends on the data, as with a starred item;
- a name bound by a walrus, ``with``, ``for``, unpacking or an augmented assignment, and a
  name bound in a loop below the return that reads it. When a name is bound more than once,
  the last binding above the return decides, whatever the branch;
- a forwarded result that has no annotation, whose type comes from outside this workspace, or
  whose tuple sits inside another generic such as ``Callable[[], tuple[A, B]]``;
- a generator that yields pairs.
"""

import ast
from collections.abc import Iterator
from typing import Literal

from archcheck.constants import ABSTRACT_COLLECTIONS, RESULT_WRAPPERS, TYPING_MODULES
from archcheck.source import Index, Module, assignments, dotted, statements

type Shape = Literal["record", "variadic", "abstract"] | None
"""Fixed fields, ``tuple[T, ...]``, a collection that only happens to be built as a tuple."""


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
    if isinstance(expr, ast.Call) and len(expr.args) == 2 and _typing(expr.func, module, index):
        return _shape(expr.args[1], module, index, seen)  # NewType("Keys", tuple[A, B])
    return _named_shape(expr, module, index, seen)


def _typing(func: ast.expr, module: Module, index: Index) -> bool:
    """Tell whether a call builds a ``NewType``.

    Args:
        func: The called expression.
        module: Module whose imports apply here.
        index: First-party modules and resolved import bindings.

    Returns:
        Whether it resolves to ``typing.NewType``.
    """
    path = dotted(func)
    root, _, suffix = path.partition(".")
    binding = index.bindings[module.name].get(root) or root
    return bool(path) and ".".join(filter(None, (binding, suffix))) == "typing.NewType"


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
    name = target.rpartition(".")[2] if target.startswith(TYPING_MODULES) else ""
    if name in ABSTRACT_COLLECTIONS:
        return "abstract"
    if isinstance(expr, ast.Subscript):
        fields = expr.slice.elts if isinstance(expr.slice, ast.Tuple) else [expr.slice]
        if name in RESULT_WRAPPERS and fields:  # ``Optional[()]`` wraps nothing
            # Annotated[T, ...] names its type first, Coroutine[..., T] its result last.
            return _shape(fields[0 if name == "Annotated" else -1], module, index, seen)
        if name == "Union":
            return _union(fields, module, index, seen)
        if path == "tuple" or target in {"builtins.tuple", "typing.Tuple"}:
            return _tuple_shape(expr.slice)
    return _alias(target, index, seen)


def _union(
    choices: tuple[ast.expr, ...] | list[ast.expr],
    module: Module,
    index: Index,
    seen: frozenset[str],
) -> Shape:
    """A fixed-size variant takes priority over a homogeneous one, and a tuple over the rest.

    Args:
        choices: Alternative result annotations.
        module: Module whose imports apply here.
        index: First-party modules and resolved import bindings.
        seen: Aliases already followed on this branch.

    Returns:
        The most restrictive tuple kind among the alternatives.
    """
    shapes = {_shape(choice, module, index, seen) for choice in choices}
    return next((kind for kind in ("record", "variadic", "abstract") if kind in shapes), None)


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
    return "variadic" if isinstance(last, ast.Constant) and last.value is ... else "record"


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
    for node in statements(source.tree):  # an alias may sit under `if TYPE_CHECKING:`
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
    if isinstance(expr, (ast.IfExp, ast.BoolOp)):
        sides = expr.values if isinstance(expr, ast.BoolOp) else (expr.body, expr.orelse)
        return any(_literal(side, bindings, seen) for side in sides)
    if isinstance(expr, ast.NamedExpr):
        return _literal(expr.value, bindings, seen)
    if isinstance(expr, ast.Name) and expr.id in bindings and expr.id not in seen:
        return _literal(bindings[expr.id], bindings, seen | {expr.id})
    if isinstance(expr, ast.Subscript) and isinstance(expr.slice, ast.Slice):
        return _literal(expr.value, bindings, seen)  # (a, b)[::-1] is the pair swapped
    calls = {"tuple", "builtins.tuple"}
    if isinstance(expr, ast.Call) and dotted(expr.func) in calls and len(expr.args) == 1:
        inner = expr.args[0]  # tuple((a, b)) and tuple([a, b]) spell the same pair
        return isinstance(inner, (ast.Tuple, ast.List)) and _fixed(inner.elts)
    items = _displayed(expr)
    return items is not None and _fixed(items)


def _displayed(expr: ast.expr) -> list[ast.expr] | None:
    """Read the items of a tuple display, or of a sum of tuple displays.

    Args:
        expr: Returned value to inspect.

    Returns:
        The items in order, or None for anything else.
    """
    if isinstance(expr, ast.Tuple):
        return expr.elts
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        left, right = _displayed(expr.left), _displayed(expr.right)
        return None if left is None or right is None else [*left, *right]
    return None


def _fixed(items: list[ast.expr]) -> bool:
    """A starred item makes the length depend on the data, so such a tuple is a collection.

    Args:
        items: Elements of a tuple or list display.

    Returns:
        Whether the display always has the same two or more positions.
    """
    return len(items) >= 2 and not any(isinstance(item, ast.Starred) for item in items)


def positional_results(
    node: ast.FunctionDef | ast.AsyncFunctionDef, module: Module, index: Index
) -> Iterator[int]:
    """Report each literal once, falling back to the annotation for a forwarded result.

    A literal counts under ``tuple[T, ...]`` too: the two keys swapped in #857 had one type.
    Statements are read in source order, so a return sees only the bindings above it.

    Args:
        node: Function or method in the builder inventory.
        module: Module whose imports apply here.
        index: First-party modules and resolved import bindings.

    Yields:
        Source lines for the debt report, excluding returns in nested scopes.
    """
    shape = _shape(node.returns, module, index) if node.returns else None
    if shape == "abstract":
        return
    bindings = {}
    found = False
    for stmt in sorted(statements(node), key=lambda item: (item.lineno, item.col_offset)):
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
