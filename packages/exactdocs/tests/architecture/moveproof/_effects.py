"""Tell statements that only define something from statements that act when they run."""

import ast
import builtins
from collections.abc import Iterator

from archcheck._statements import assignments, dotted, statements
from moveproof._origins import Origins
from moveproof.constants import (
    BINDINGS,
    HOOKS,
    INERT,
    LOGGER,
)
from moveproof.models import Lead, Origin, Statement


def origin_of(module: str, node: ast.expr, origins: Origins) -> Origin:
    """Resolve an expression that names a callable or a class.

    Args:
        module: Module the expression stands in.
        node: A name, an attribute of one, or either with type arguments.
        origins: Origins of the revision.

    Returns:
        Its origin, with a method of a literal spelled as the literal's type, or nowhere
        for any other expression.
    """
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Constant):
        return Origin(kind=Lead.BUILTIN, path=f"builtins.{type(node.value.value).__name__}")
    root, _, rest = dotted(node).partition(".")
    return origins.attribute(origins.of(module, root), rest) if root else Origin()


def _inert(origin: Origin) -> bool:
    """Look an origin up among the things known to register nothing.

    Args:
        origin: Result of ``origin_of``.

    Returns:
        True for a listed callee, decorator or base class and for a builtin exception.
    """
    name = origin.path.removeprefix("builtins.")
    builtin = getattr(builtins, name, None) if origin.kind is Lead.BUILTIN else None
    listed = origin.kind in {Lead.PATH, Lead.BUILTIN} and origin.path in INERT
    return listed or (isinstance(builtin, type) and issubclass(builtin, BaseException))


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
        and origin_of(module, call.func, origins) == Origin(kind=Lead.PATH, path=LOGGER)
        and [getattr(argument, "id", "") for argument in call.args] == ["__name__"]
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
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == name
    ]
    return len(found) == 1 and is_logger(module, found[0], origins)


def evaluated(node: ast.AST) -> Iterator[ast.AST]:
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
        yield from evaluated(child)


def _inert_class(module: str, node: ast.ClassDef, origins: Origins, seen: frozenset[str]) -> bool:
    """Check that defining a class runs no hook of its bases.

    Args:
        module: Module the class stands in.
        node: The class definition.
        origins: Origins of the revision.
        seen: Classes already being checked, for a cycle.

    Returns:
        True when it passes no keywords and every base is known to be inert or is a class of
        the tree that is inert itself and binds no hook for its subclasses in any way.
    """
    for base in node.bases:
        origin = origin_of(module, base, origins)
        home, _, name = origin.path.rpartition(".")
        found = [
            child
            for child in (origins.modules[home].tree.body if home in origins.modules else [])
            if isinstance(child, ast.ClassDef) and child.name == name
        ]
        members = [member for parent in found for member in statements(parent)]
        bound = {getattr(member, "name", "") for member in members}
        bound |= {target for member in members for target, _ in assignments(member)}
        known = _inert(origin) or (
            len(found) == 1
            and origin.path not in seen
            and not bound & HOOKS
            and _inert_class(home, found[0], origins, seen | {origin.path})
        )
        if not known:
            return False
    return not node.keywords


def _of_literal(callee: ast.expr) -> bool:
    """Recognise a method called on what a method of a literal returned, however long the chain.

    Args:
        callee: What a call applies.

    Returns:
        True for ``", ".join(names).upper``, whose every link starts from a literal and so
        changes nothing another statement can see; False for a method of a literal itself,
        which ``origin_of`` resolves, and for anything else.
    """
    inner = getattr(callee, "value", None)
    if not (isinstance(callee, ast.Attribute) and isinstance(inner, ast.Call)):
        return False
    below = getattr(inner.func, "value", None)
    return isinstance(inner.func, ast.Attribute) and (
        isinstance(below, ast.Constant) or _of_literal(inner.func)
    )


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
    for node in evaluated(statement.nodes[0]):
        if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, ast.Store):
            return True  # it changes an object that something else may own
        applied = [node.func] if isinstance(node, ast.Call) else getattr(node, "decorator_list", [])
        applied = [item for item in applied if not isinstance(item, ast.Call)]
        unknown = [item for item in applied if not _of_literal(item)]
        if not all(_inert(origin_of(statement.module, item, origins)) for item in unknown):
            return True
        if isinstance(node, ast.ClassDef) and not _inert_class(
            statement.module, node, origins, frozenset()
        ):
            return True
    return False
