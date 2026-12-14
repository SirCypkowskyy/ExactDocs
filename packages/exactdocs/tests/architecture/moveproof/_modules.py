"""Compare what each module offers as a whole: its names, its export list and its imports."""

import ast
from collections.abc import Iterator

from archcheck import Module
from moveproof._bindings import translate
from moveproof._origins import Origins
from moveproof._reads import import_text, names
from moveproof._statements import bound_name
from moveproof.constants import (
    APPEARED,
    COMPUTED,
    EXPORTED,
    EXPORTS,
    FUTURE,
    MODULE_NAMES,
    REBOUND,
    UNBOUND,
    VANISHED,
)
from moveproof.models import Finding, Statement


def _exports(module: Module) -> frozenset[str] | None:
    """Read a module's export list without running it.

    Args:
        module: A parsed module.

    Returns:
        The exported names, nothing without a list, or a marker for a list that is built,
        extended or assigned more than once.
    """
    mentions = [n for n in ast.walk(module.tree) if isinstance(n, ast.Name) and n.id == EXPORTS]
    if not mentions:
        return None
    lists = [
        node.value
        for node in module.tree.body
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and bound_name(node) == EXPORTS
    ]
    if len(mentions) != 1 or len(lists) != 1 or not isinstance(lists[0], (ast.List, ast.Tuple)):
        return COMPUTED
    items = [item.value for item in lists[0].elts if isinstance(item, ast.Constant)]
    if len(items) != len(lists[0].elts) or not all(isinstance(item, str) for item in items):
        return COMPUTED
    return frozenset(map(str, items))


def _export_change(old: Module | None, new: Module) -> str:
    """Describe how a module's export list differs.

    Args:
        old: The module at the base, if it existed.
        new: The module at the head.

    Returns:
        What changed, or an empty string for the same set of names.
    """
    was, now = _exports(old) if old else None, _exports(new)
    if COMPUTED in {was, now}:
        return "not a literal list of names"
    if old is None or was == now:
        return ""
    if was is None or now is None:
        return "the list is new" if was is None else "the list is gone"
    parts = [("dropped", sorted(was - now)), ("added", sorted(now - was))]
    return "; ".join(f"{verb} {', '.join(found)}" for verb, found in parts if found)


def _dropped_imports(
    old: Module, statements: list[Statement], after: Origins
) -> Iterator[tuple[ast.stmt, str]]:
    """Find imports nothing in their module read and the head no longer has.

    Such an import ran for its effect or to offer its name, and neither can be followed.

    Args:
        old: A changed module at the base.
        statements: Its statements.
        after: Origins of the head revision.

    Yields:
        The import statement and its text for one name.
    """
    read = {name for statement in statements for name in names(statement)[0]}
    for node in old.tree.body:
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or (
            isinstance(node, ast.ImportFrom) and node.module == FUTURE
        ):
            continue
        for alias in node.names:
            plain = isinstance(node, ast.Import) and not alias.asname
            bound = alias.name.partition(".")[0] if plain else alias.asname or alias.name
            kept = (
                alias.name in after.plain_imports(old.name)
                if plain
                else bound in after.bound(old.name)
            )
            if bound not in read and not kept:
                yield node, import_text(node, alias)


def module_findings(
    changed: dict[str, list[Statement]], moved: dict[str, str], before: Origins, after: Origins
) -> Iterator[Finding]:
    """Compare every module that exists on both sides, and the imports of the changed ones.

    Args:
        changed: Base statements of each changed module, by dotted name.
        moved: Where the names of paired statements are bound now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        New top-level packages, names a module now binds to something else, export lists
        that differ or cannot be read, and effect-only imports that are gone.
    """
    roots = {name.partition(".")[0] for name in before.modules}
    for name, new in after.modules.items():
        old = before.modules.get(name)
        if name not in roots and "." not in name:
            yield Finding(
                kind=APPEARED,
                name=name,
                head=str(new.path),
                detail="a new top-level package, which can shadow an installed one",
            )
        if (old is None or old.source != new.source) and (detail := _export_change(old, new)):
            yield Finding(
                kind=EXPORTED,
                name=f"{name}.{EXPORTS}",
                base=str(old.path) if old else "",
                head=str(new.path),
                detail=detail,
            )
        offered = after.bound(name).keys() | (_exports(new) or frozenset())
        for bound in sorted(before.bound(name).keys() & offered - MODULE_NAMES - {EXPORTS, "*"}):
            was = translate(moved, before.of(name, bound))
            now = after.of(name, bound) if bound in after.bound(name) else UNBOUND
            if was != now and old:
                yield Finding(
                    kind=REBOUND,
                    name=f"{name}.{bound}",
                    base=str(old.path),
                    head=str(new.path),
                    detail=f"{was} -> {now}",
                )
    for name, statements in changed.items():
        old = before.modules[name]
        for node, text in _dropped_imports(old, statements, after):
            yield Finding(
                kind=VANISHED,
                name=text,
                base=f"{old.path}:{node.lineno}",
                detail="nothing in its module read it, so it ran for its effect or its name",
            )
