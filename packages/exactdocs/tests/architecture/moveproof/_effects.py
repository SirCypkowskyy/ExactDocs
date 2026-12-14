"""Tell statements that only define something from statements that act when they run."""

import ast
import builtins
import sys
from collections.abc import Iterator
from pkgutil import resolve_name
from types import ModuleType

from archcheck._statements import assignments, dotted, statements
from archcheck._syntax import name_of
from moveproof._origins import Origins
from moveproof._statements import scan
from moveproof.constants import (
    BINDINGS,
    DEFINITIONS,
    FINAL,
    FIXED_VALUES,
    HOOKS,
    IMMUTABLE,
    INERT,
    LOGGER,
)
from moveproof.models import Lead, Origin, Statement


def _origin(module: str, node: ast.expr, origins: Origins) -> Origin:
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
        origin: Result of ``_origin``.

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
        and _origin(module, call.func, origins) == Origin(kind=Lead.PATH, path=LOGGER)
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
        the tree that is inert itself and binds no hook for its subclasses in any way.
    """
    for base in node.bases:
        origin = _origin(module, base, origins)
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


def _library_fixed(path: str) -> bool:
    """Look at what a name of the standard library is.

    The standard library is the one code this proof may import: it is there before any
    module of the tree runs, and importing it runs nothing of the tree.

    Args:
        path: Dotted path of a module attribute outside the tree.

    Returns:
        True for a function, a class, a module or a value of a type that cannot change, such
        as ``re.DOTALL``; False for a container such as ``os.environ``, for a name that is
        not there and for anything that is not of the standard library.
    """
    if "." not in path or path.partition(".")[0] not in sys.stdlib_module_names:
        return False
    try:
        value = resolve_name(path)
    except ImportError, AttributeError:
        return False
    return callable(value) or isinstance(value, (ModuleType, *FIXED_VALUES))


def _fixed(module: str, path: str, origins: Origins) -> bool:
    """Decide whether something read on import is the same whenever it is read.

    Args:
        module: Module it is read in.
        path: A module-level name, with any attributes read from it.
        origins: Origins of the revision.

    Returns:
        True for a module, a builtin, a module's own identity, and a name the tree binds once
        to a function, a class, a literal or a value annotated with a type that cannot change,
        whatever is read from it; outside the tree, for a module imported whole, a name
        listed as inert and what the standard library defines or keeps fixed. False for
        anything that may hold state.
    """
    root, _, rest = path.partition(".")
    origin, left = origins.of(module, root), rest.split(".") if rest else []
    while left and origin.kind is Lead.PATH and origins.is_module(origin.path):
        origin = origins.attribute(origin, left.pop(0))
    if origin.kind is not Lead.PATH:
        return origin.kind in {Lead.BUILTIN, Lead.VALUE}
    home, _, leaf = origin.path.rpartition(".")
    if not origins.is_module(origin.path.partition(".")[0]):
        whole = not rest and root in origins.table(module).modules
        installed = ".".join([origin.path, *left[:1]]) if whole or left else origin.path
        return (whole and not left) or installed in INERT or _library_fixed(installed)
    body = origins.modules[home].tree.body if home in origins.modules else []
    found = [node for node in body if leaf in scan(node).defined]
    if len(found) != 1 or any(leaf in scan(node).written for node in body):
        return origins.is_module(origin.path)
    note = getattr(found[0], "annotation", None)
    kept = note.slice if isinstance(note, ast.Subscript) and name_of(note) == FINAL else note
    return (
        isinstance(found[0], DEFINITIONS)
        or isinstance(getattr(found[0], "value", None), ast.Constant)
        or (kept is not None and name_of(kept) in IMMUTABLE)
    )


def reads_state(statement: Statement, origins: Origins) -> bool:
    """Decide whether what a statement evaluates on import depends on when it runs.

    Args:
        statement: A top-level statement.
        origins: Origins of its revision.

    Returns:
        True when it loads a module-level name, or an attribute of a module, that may hold
        state, such as a registry that the statements above it fill; False for a plain
        definition.
    """
    names = scan(statement.nodes[0])
    loaded = {
        dotted(node)
        for node in _run(statement.nodes[0])
        if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load)
    }
    return not all(
        _fixed(statement.module, path, origins)
        for path in loaded
        if path.partition(".")[0] in names.read | names.maybe
    )
