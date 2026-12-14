"""Tell what a statement reads on import that may differ from one moment to the next."""

import ast
import sys
from functools import cache
from pkgutil import resolve_name
from types import ModuleType

from archcheck._statements import assignments, dotted, statements
from archcheck._syntax import name_of
from moveproof._effects import evaluated, origin_of
from moveproof._origins import Origins
from moveproof._scan import scan
from moveproof.constants import (
    DEFINITIONS,
    ENUMS,
    FINAL,
    FIXED_VALUES,
    FROZEN_BUILDERS,
    IMMUTABLE,
    INERT,
    READ_ONLY_VIEW,
)
from moveproof.models import Lead, Statement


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


def _enum(module: str, node: ast.ClassDef, origins: Origins, seen: frozenset[str]) -> bool:
    """Recognise an enumeration, whose members are set once its class statement has run.

    Args:
        module: Module the class stands in.
        node: The class definition.
        origins: Origins of the revision.
        seen: Classes already being checked, for a cycle.

    Returns:
        True when a base is an enumeration of the standard library or of the tree.
    """
    for base in node.bases:
        path = origin_of(module, base, origins).path
        home, _, name = path.rpartition(".")
        body = origins.modules[home].tree.body if home in origins.modules else []
        found = [child for child in body if isinstance(child, ast.ClassDef) and child.name == name]
        nested = len(found) == 1 and path not in seen
        if path in ENUMS or (nested and _enum(home, found[0], origins, seen | {path})):
            return True
    return False


@cache
def _assigned(origins: Origins) -> frozenset[str]:
    """Collect the attribute names that some statement of the tree assigns to or deletes.

    Args:
        origins: Origins of the revision.

    Returns:
        Every such name, whatever object it is set on: ``default`` for
        ``Plugin.default = Markdown`` and for ``self.default = 1`` alike.
    """
    return frozenset(
        node.attr
        for module in origins.modules.values()
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load)
    )


def _member_fixed(module: str, node: ast.stmt, member: str, origins: Origins) -> bool:
    """Decide whether an attribute read from a definition is the same whenever it is read.

    A class is state: its subclasses, a registry it keeps and anything assigned to it later
    change what its attributes hold.

    Args:
        module: Module the definition stands in.
        node: A function or class definition.
        member: First attribute read from it.
        origins: Origins of the revision.

    Returns:
        True for a member of an enumeration, and for an attribute the class body binds once
        to a literal or a function while nothing in the tree assigns to an attribute of that
        name; False for anything else, and for any attribute of a function.
    """
    if not isinstance(node, ast.ClassDef):
        return False
    bound = [
        (child, value)
        for child in statements(node)
        for name, value in [(getattr(child, "name", ""), None), *assignments(child)]
        if name == member
    ]
    literal = len(bound) == 1 and (
        isinstance(bound[0][0], DEFINITIONS) or isinstance(bound[0][1], ast.Constant)
    )
    kept = literal and member not in _assigned(origins)
    return kept or _enum(module, node, origins, frozenset())


def _frozen(value: ast.expr | None) -> bool:
    """Decide whether an expression builds, from literals alone, a value that cannot change.

    Args:
        value: The right side of an assignment, if it has one.

    Returns:
        True for a literal, a tuple of such values, ``frozenset`` or ``tuple`` given a
        display of them, and a read-only view of a dictionary written out in place, which
        nothing else can reach to change. The values such a view holds are not looked at.
    """
    if isinstance(value, ast.UnaryOp):
        return _frozen(value.operand)
    if isinstance(value, ast.Tuple):
        return all(_frozen(item) for item in value.elts)
    if isinstance(value, ast.Call) and len(value.args) == 1 and not value.keywords:
        given = value.args[0]
        if name_of(value.func) == READ_ONLY_VIEW:
            return isinstance(given, ast.Dict)
        display = isinstance(given, (ast.Tuple, ast.List, ast.Set))
        return name_of(value.func) in FROZEN_BUILDERS and display and _frozen(ast.Tuple(given.elts))
    return isinstance(value, ast.Constant)


def _fixed(module: str, path: str, origins: Origins) -> bool:
    """Decide whether something read on import is the same whenever it is read.

    Args:
        module: Module it is read in.
        path: A module-level name, with any attributes read from it.
        origins: Origins of the revision.

    Returns:
        True for a module, a builtin, a module's own identity, and a name the tree binds once
        to a function, a class, a value ``_frozen`` accepts or a value annotated with a type
        that cannot change.
        An attribute read from a function or a class is fixed only as ``_member_fixed`` says.
        Outside the tree, true for a module imported whole, a name listed as inert and what
        the standard library defines or keeps fixed. False for anything that may hold state.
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
    if isinstance(found[0], DEFINITIONS):
        return not left or _member_fixed(home, found[0], left[0], origins)
    note = getattr(found[0], "annotation", None)
    kept = note.slice if isinstance(note, ast.Subscript) and name_of(note) == FINAL else note
    return _frozen(getattr(found[0], "value", None)) or (
        kept is not None and name_of(kept) in IMMUTABLE
    )


def _own_value(call: ast.Call) -> bool:
    """Decide whether a call builds a value that nothing else can change.

    Args:
        call: A call whose result an attribute or an item is read from.

    Returns:
        True for a type whose values cannot change, such as ``Path(__file__)``, and for a
        method of such a value or of a literal; False for a call that may hand out an object
        other code holds too, such as ``logging.getLogger("app")``.
    """
    inner = getattr(call.func, "value", None)
    if isinstance(inner, ast.Call):
        return _own_value(inner)
    return isinstance(inner, ast.Constant) or name_of(call.func) in IMMUTABLE


def reads_state(statement: Statement, origins: Origins) -> bool:
    """Decide whether what a statement evaluates on import depends on when it runs.

    Args:
        statement: A top-level statement.
        origins: Origins of its revision.

    Returns:
        True when it loads a module-level name, or an attribute of a module or a class, that
        may hold state, such as a registry that the statements above it fill, and when it
        reads an attribute or an item from the result of a call that may hand out a shared
        object; False for a plain definition.
    """
    names = scan(statement.nodes[0])
    loaded = set()
    for node in evaluated(statement.nodes[0]):
        read = isinstance(getattr(node, "ctx", None), ast.Load)
        value = getattr(node, "value", None)
        if read and isinstance(value, ast.Call) and not _own_value(value):
            return True
        if read and isinstance(node, (ast.Name, ast.Attribute)):
            loaded.add(dotted(node))
    return not all(
        _fixed(statement.module, path, origins)
        for path in loaded
        if path.partition(".")[0] in names.read | names.maybe
    )
