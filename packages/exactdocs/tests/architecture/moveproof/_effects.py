"""Tell statements that only define something from statements that act when they run."""

import ast
import builtins
from collections.abc import Iterator

from moveproof._origins import Origins
from moveproof._statements import chain
from moveproof.constants import BINDINGS, BUILTIN, HOOKS, INERT, LOGGER
from moveproof.models import Statement


def _origin(module: str, node: ast.expr, origins: Origins) -> str:
    """Resolve an expression that names a callable or a class.

    Args:
        module: Module the expression stands in.
        node: A name, an attribute of one, or either with type arguments.
        origins: Origins of the revision.

    Returns:
        Its origin, with builtins spelled ``builtins.name`` and a method of a literal
        spelled as the literal's type, or an empty string for any other expression.
    """
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Constant):
        return f"builtins.{type(node.value.value).__name__}"
    dotted = chain(node.value if isinstance(node, ast.Subscript) else node)
    root, _, rest = dotted.partition(".")
    start = origins.of(module, root) if root else ""
    if start == BUILTIN:
        return f"builtins.{dotted}"
    return origins.resolve(f"{start}.{rest}") if rest else start


def _inert(origin: str) -> bool:
    """Look an origin up among the things known to register nothing.

    Args:
        origin: Result of ``_origin``.

    Returns:
        True for a listed callee, decorator or base class and for a builtin exception.
    """
    home, _, name = origin.rpartition(".")
    builtin = getattr(builtins, name, None) if home == "builtins" else None
    return origin in INERT or (isinstance(builtin, type) and issubclass(builtin, BaseException))


def is_logger(module: str, node: ast.stmt, origins: Origins) -> bool:
    """Recognise ``logger = logging.getLogger(__name__)``, whatever the logger is called.

    Args:
        module: Module the statement stands in.
        node: A top-level statement.
        origins: Origins of its revision.

    Returns:
        True for that one assignment, which each module may have and which names its module.
    """
    call = node.value if isinstance(node, ast.Assign) and len(node.targets) == 1 else None
    return (
        isinstance(call, ast.Call)
        and _origin(module, call.func, origins) == LOGGER
        and [chain(argument) for argument in call.args] == ["__name__"]
        and not call.keywords
    )


def own_logger(module: str, name: str, origins: Origins) -> bool:
    """Check that a name is the logger its own module creates.

    Args:
        module: Module the name is read in.
        name: The name read.
        origins: Origins of the revision.

    Returns:
        True when the module assigns the name once, with the logger statement.
    """
    found = [
        node
        for node in origins.modules[module].tree.body
        if isinstance(node, ast.Assign) and chain(node.targets[0]) == name
    ]
    return len(found) == 1 and is_logger(module, found[0], origins)


def _run(node: ast.AST) -> Iterator[ast.AST]:
    """Walk what runs when a statement does, which leaves out function bodies and annotations.

    Args:
        node: A statement or a part of one.

    Yields:
        The node and everything below it that is evaluated at once.
    """
    yield node
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        below = [*node.args.defaults, *filter(None, node.args.kw_defaults)]
        below += getattr(node, "decorator_list", [])
    elif isinstance(node, ast.AnnAssign):
        below = [node.value] if node.value else []
    elif isinstance(node, ast.TypeAlias):
        below = []
    else:
        below = list(ast.iter_child_nodes(node))
    for child in below:
        yield from _run(child)


def _inert_class(module: str, node: ast.ClassDef, origins: Origins, seen: frozenset[str]) -> bool:
    """Check that defining a class runs no hook of its bases.

    Args:
        module: Module the class stands in.
        node: The class definition.
        origins: Origins of the revision.
        seen: Classes already being checked, for a cycle.

    Returns:
        True when it passes no keywords and every base is known to be inert or is a class of
        the tree that is inert itself and defines no hook for its subclasses.
    """
    for base in node.bases:
        origin = _origin(module, base, origins)
        home, _, name = origin.rpartition(".")
        found = [
            child
            for child in (origins.modules[home].tree.body if home in origins.modules else [])
            if isinstance(child, ast.ClassDef) and child.name == name
        ]
        hooked = any(
            getattr(member, "name", "") in HOOKS for parent in found for member in parent.body
        )
        known = _inert(origin) or (
            len(found) == 1
            and origin not in seen
            and not hooked
            and _inert_class(home, found[0], origins, seen | {origin})
        )
        if not known:
            return False
    return not node.keywords


def acts(statement: Statement, origins: Origins) -> bool:
    """Decide whether a statement may do more on import than bind its names.

    Args:
        statement: A top-level statement.
        origins: Origins of its revision.

    Returns:
        False only for a definition or an assignment to plain names whose decorators, calls
        and base classes are all known to register nothing; True for everything the proof
        cannot vouch for.
    """
    if not isinstance(statement.nodes[0], BINDINGS):
        return True
    for node in _run(statement.nodes[0]):
        if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, ast.Store):
            return True  # it changes an object that something else may own
        applied = [node.func] if isinstance(node, ast.Call) else getattr(node, "decorator_list", [])
        applied = [item for item in applied if not isinstance(item, ast.Call)]
        if not all(_inert(_origin(statement.module, item, origins)) for item in applied):
            return True
        if isinstance(node, ast.ClassDef) and not _inert_class(
            statement.module, node, origins, frozenset()
        ):
            return True
    return False
