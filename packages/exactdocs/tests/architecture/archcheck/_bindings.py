"""Identify constants once, then apply the existing convention checks."""

import ast
from collections.abc import Iterator

from archcheck._context import Context
from archcheck._index import Index
from archcheck._statements import assignments, bodies, dotted
from archcheck._syntax import definitions, followed_by_docstring, name_of
from archcheck.constants import CONSTANT_NAME, ENUM_BASES, LITERAL_CALLS, TYPE_FACTORIES
from archcheck.diagnostic import Violation
from archcheck.module import Module


def _fixed(value: ast.expr, names: dict[str, str]) -> bool:
    """Recognize closed literal expressions without evaluating constructors.

    Args:
        value: Expression on the right of a binding.
        names: Imports and shadowed names.

    Returns:
        Whether the expression describes a fixed value.
    """
    if isinstance(value, ast.Constant):
        return value.value is not Ellipsis
    if isinstance(value, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.JoinedStr)):
        return all(
            _fixed(item, names)
            for item in ast.iter_child_nodes(value)
            if isinstance(item, ast.expr)
        )
    if isinstance(value, (ast.UnaryOp, ast.FormattedValue)):
        return _fixed(value.operand if isinstance(value, ast.UnaryOp) else value.value, names)
    if isinstance(value, ast.BinOp):
        return _fixed(value.left, names) and _fixed(value.right, names)
    if isinstance(value, ast.Call):
        root, _, tail = dotted(value.func).partition(".")
        target = ".".join(filter(None, (names.get(root, root), tail)))
        return target in LITERAL_CALLS and all(
            _fixed(item, names) for item in [*value.args, *(k.value for k in value.keywords)]
        )
    return False


def _type_or_registry(value: ast.expr, names: dict[str, str]) -> bool:
    """Recognize type constructors, generic aliases and mutable registries.

    Args:
        value: Assigned expression.
        names: Imported aliases.

    Returns:
        True for declarations or state which must stay with their owner.
    """
    if isinstance(value, ast.Call):
        factory = name_of(value.func)
        if (names.get(factory) or factory).split(".")[-1] in TYPE_FACTORIES:
            return True
    if isinstance(value, ast.Subscript) and name_of(value.value) in {
        "dict",
        "list",
        "tuple",
        "set",
        "frozenset",
        "Mapping",
        "Sequence",
        "Callable",
        "Literal",
        "Union",
        "Optional",
    }:
        return True
    return bool(
        (isinstance(value, ast.List) and not value.elts)
        or (isinstance(value, ast.Dict) and not value.keys)
    )


def _classification(
    module: Module,
    node: ast.stmt,
    name: str,
    value: ast.expr,
    names: dict[str, str],
    *,
    member: bool,
) -> tuple[bool, bool] | None:
    """Distinguish current mandatory declarations from additional report-only debt.

    Args:
        module: Parsed file.
        node: Assignment.
        name: Bound identifier.
        value: Assigned expression.
        names: Imported constructors and shadowed names.
        member: Whether the binding belongs to a class.

    Returns:
        Whether typed and whether enforced now, or None for a non-constant.
    """
    annotation = node.annotation if isinstance(node, ast.AnnAssign) else None
    hint = name_of(annotation) if annotation else ""
    kind = (names.get(hint) or hint).split(".")[-1]
    if kind == "Final":
        return isinstance(annotation, ast.Subscript), not member
    if kind == "TypeAlias" or (name.startswith("__") and name.endswith("__")):
        return None
    if _type_or_registry(value, names):
        return None
    if member:
        return (False, False) if CONSTANT_NAME.fullmatch(name) else None
    if module.is_constants or CONSTANT_NAME.fullmatch(name):
        return False, True
    return (False, False) if _fixed(value, names) else None


def constants_in(
    module: Module, names: dict[str, str]
) -> Iterator[tuple[ast.stmt, str, bool, bool, bool]]:
    """Find fixed bindings, keeping class fields and enum members out of module debt.

    Args:
        module: Source file.
        names: Visible module bindings.

    Yields:
        Statement, qualified name and flags for documentation, type and enforcement.
    """
    if module.domain == "bootstrap" and module.layer == "migrations":
        return
    scopes: list[tuple[ast.AST, str]] = [(module.tree, "")]
    for cls, qualified, _ in definitions(module.tree):
        if isinstance(cls, ast.ClassDef) and not any(
            (names.get(name_of(b)) or name_of(b)).split(".")[-1] in ENUM_BASES for b in cls.bases
        ):
            scopes.append((cls, qualified + "."))
    for scope, prefix in scopes:
        for body in bodies(scope):
            for node, documented in followed_by_docstring(body):
                values = assignments(node)
                if (
                    isinstance(node, ast.AnnAssign)
                    and node.value is None
                    and isinstance(node.target, ast.Name)
                ):
                    values = iter([(node.target.id, ast.Constant(value=Ellipsis))])
                for name, value in values:
                    flags = _classification(module, node, name, value, names, member=bool(prefix))
                    if flags is not None:
                        yield node, prefix + name, documented, *flags


def check(module: Module, context: Context) -> Iterator[Violation]:
    """Require constants to be located, typed and documented.

    Args:
        module: The parsed source.
        context: Definitions and resolved models for this module.

    Yields:
        Each violation in this module.
    """
    del context
    names = Index.scope(module, module.tree)
    for node, name, documented, typed, enforced in constants_in(module, names):
        if not enforced:
            continue
        if not module.is_constants:
            yield module.violation(
                node.lineno,
                symbol=name,
                rule="constant-outside-constants",
                message=f"move `{name}` to the package's `constants.py` (or `constants/`)",
            )
        if not typed:
            yield module.violation(
                node.lineno,
                symbol=name,
                rule="constant-not-final",
                message=f"annotate `{name}` as `Final[<type>]`",
            )
        if not documented:
            yield module.violation(
                node.lineno,
                symbol=name,
                rule="constant-without-docstring",
                message=f'add a """docstring""" on the line after `{name}`',
            )
