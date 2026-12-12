"""Check module-level constant declarations."""

import ast
from collections.abc import Iterator
from pathlib import PurePosixPath

from archcheck._context import Context
from archcheck._syntax import followed_by_docstring, name_of
from archcheck.constants import CONSTANT_NAME, TYPE_FACTORIES
from archcheck.diagnostic import Violation
from archcheck.module import Module


def _is_constants_module(path: PurePosixPath) -> bool:
    """Tell whether constants may be defined in ``path``.

    Args:
        path: The module's path.

    Returns:
        True for ``constants.py`` and for any module inside a ``constants/`` package.
    """
    return path.name == "constants.py" or "constants" in path.parts[:-1]


def _module_bodies(body: list[ast.stmt]) -> Iterator[list[ast.stmt]]:
    """The module body and the bodies of its top-level ``if``/``try``/``with`` blocks.

    Args:
        body: A module body (or a block's body, for the recursion).

    Yields:
        Each statement list whose assignments define module-level names.
    """
    yield body
    for node in body:
        blocks: list[list[ast.stmt]] = []
        match node:
            case ast.If(body=then, orelse=orelse):
                blocks = [then, orelse]
            case ast.Try(body=tried, orelse=orelse, finalbody=final, handlers=handlers):
                blocks = [tried, orelse, final, *(handler.body for handler in handlers)]
            case ast.With(body=inner):
                blocks = [inner]
        for block in blocks:
            yield from _module_bodies(block)


def _assignments(tree: ast.Module) -> Iterator[tuple[ast.stmt, bool, str, bool, bool]]:
    """Module-level assignments to names, one per assigned name.

    ``A, B = 1, 2`` and ``A = B = 1`` yield both names (as untyped), and assignments inside
    top-level ``if``/``try``/``with`` blocks count. Type definitions (``NewType``, ``TypeVar``)
    are not values and are skipped.

    Args:
        tree: The parsed module.

    Yields:
        The statement, whether a docstring follows it, the name, whether it is annotated
        ``Final`` and whether that annotation names the type (``Final[int]``).
    """
    for body in _module_bodies(tree.body):
        for node, documented in followed_by_docstring(body):
            match node:
                case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation):
                    final = name_of(annotation) == "Final"
                    typed = final and isinstance(annotation, ast.Subscript)
                    yield node, documented, name, final, typed
                case ast.Assign(value=ast.Call(func=func)) if name_of(func) in TYPE_FACTORIES:
                    continue
                case ast.Assign(targets=targets):
                    for target in targets:
                        names = target.elts if isinstance(target, ast.Tuple) else [target]
                        for each in names:
                            if isinstance(each, ast.Name):
                                yield node, documented, each.id, False, False


def check(module: Module, context: Context) -> Iterator[Violation]:
    """Require constants to be located, typed and documented.

    Args:
        module: The parsed source.
        context: Definitions and resolved models for this module.

    Yields:
        Each violation in this module.
    """
    del context
    in_constants = _is_constants_module(module.path)
    for node, documented, name, final, typed in _assignments(module.tree):
        if name == "__all__" or not (final or in_constants or CONSTANT_NAME.match(name)):
            continue
        if not in_constants:
            yield module.violation(
                node.lineno,
                rule="constant-outside-constants",
                message=f"move `{name}` to the package's `constants.py` (or `constants/`)",
            )
        if not typed:
            yield module.violation(
                node.lineno,
                rule="constant-not-final",
                message=f"annotate `{name}` as `Final[<type>]`",
            )
        if not documented:
            yield module.violation(
                node.lineno,
                rule="constant-without-docstring",
                message=f'add a """docstring""" on the line after `{name}`',
            )
