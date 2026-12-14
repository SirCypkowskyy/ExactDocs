"""Compare what each module offers as a whole: its names, exports, imports and stale paths."""

import ast
import re
from collections.abc import Iterator
from pathlib import PurePosixPath

from archcheck import Module
from moveproof._bindings import translate
from moveproof._origins import Origins
from moveproof._statements import bound_name, scan
from moveproof.constants import (
    APPEARED,
    COMPUTED,
    EXPORTED,
    EXPORTS,
    FUTURE,
    MODULE_NAMES,
    REBOUND,
    STAR,
    UNBOUND,
    UNRESOLVED,
    VANISHED,
)
from moveproof.models import Finding, Imported, Pairs, Statement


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
    module: str, statements: list[Statement], before: Origins, after: Origins
) -> Iterator[Imported]:
    """Find imports nothing in their module read and the head no longer has.

    Such an import ran for its effect or to offer its name, and neither can be followed.

    Args:
        module: A changed module.
        statements: Its statements at the base.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        Each such import of the module body.
    """
    read = {
        name
        for statement in statements
        for name in scan(statement.nodes[0]).read | scan(statement.nodes[0]).maybe
    }
    now = after.table(module)
    for item in before.table(module).imports:
        kept = item.local in now.names and item.loads in now.plain | {item.target}
        if item.local not in read and not kept and not item.loads.startswith(f"{FUTURE}."):
            yield item


def _whole(
    name: str, old: Module | None, new: Module, before: Origins, after: Origins
) -> Iterator[tuple[str, str, str]]:
    """Compare what a module is, apart from its statements and its names.

    Args:
        name: Dotted module name.
        old: The module at the base, if it existed.
        new: The module at the head.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        A kind, what the finding is about and the evidence.
    """
    parent, _, leaf = name.rpartition(".")
    if old is None and not parent and name not in {m.partition(".")[0] for m in before.modules}:
        yield APPEARED, name, "a new top-level package, which can shadow an installed one"
    taken = leaf in before.table(parent).names or leaf in after.table(parent).names
    if old is None and taken and after.of(parent, leaf) != name:
        yield REBOUND, name, f"its package already binds {leaf}, to {after.of(parent, leaf)}"
    if (old is None or old.source != new.source) and (detail := _export_change(old, new)):
        yield EXPORTED, f"{name}.{EXPORTS}", detail
    if old and before.table(name).documented and not after.table(name).documented:
        yield VANISHED, f"{name}.__doc__", "the module docstring is gone"
    if old and (was := before.table(name).coding) != (now := after.table(name).coding):
        yield REBOUND, f"{name} coding", f"{was} -> {now}"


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
        New packages and modules that take a name, export lists, docstrings and encodings
        that differ, names a module now binds to something else or to something the proof
        cannot follow, a package that gained or lost its ``__init__.py`` around its modules,
        and effect-only imports that are gone.
    """
    for name, new in after.modules.items():
        old = before.modules.get(name)
        base, head = str(old.path) if old else "", str(new.path)
        for kind, about, detail in _whole(name, old, new, before, after):
            yield Finding(kind=kind, name=about, base=base, head=head, detail=detail)
        names = after.table(name).names
        offered = names.keys() | (_exports(new) or frozenset())
        earlier = before.table(name).names
        for bound in sorted(offered - MODULE_NAMES - {EXPORTS, STAR}):
            was = translate(moved, before.of(name, bound)) if bound in earlier else UNBOUND
            now = after.of(name, bound) if bound in names else UNBOUND
            if (bound in earlier and was != now) or UNRESOLVED in {was, now}:
                detail = f"{was} -> {now}"
                yield Finding(
                    kind=REBOUND, name=f"{name}.{bound}", base=base, head=head, detail=detail
                )
    for name in sorted(before.modules.keys() ^ after.modules.keys()):
        has, lacks = (before, after) if name in before.modules else (after, before)
        path = PurePosixPath(has.modules[name].path)
        if path.stem == "__init__" and any(m.startswith(f"{name}.") for m in lacks.modules):
            lost = has is before
            yield Finding(
                kind=VANISHED if lost else APPEARED,
                name=name,
                base=str(path) if lost else "",
                head="" if lost else str(path),
                detail=f"the package {'lost' if lost else 'gained'} its __init__.py",
            )
    for name, statements in changed.items():
        old = before.modules[name]
        for item in _dropped_imports(name, statements, before, after):
            yield Finding(
                kind=VANISHED,
                name=item.text,
                base=f"{old.path}:{item.line}",
                detail="nothing in its module read it, so it ran for its effect or its name",
            )


def stale_strings(pairs: Pairs, before: Origins, after: Origins) -> Iterator[Finding]:
    """Search the head for dotted paths that no longer lead anywhere.

    A lazy import, an entry point or a stored type names its target in a string, which no
    binding connects to the definition.

    Args:
        pairs: Every pair of statements, changed ones included.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per string constant naming a removed module, or a moved definition its
        old module no longer offers.
    """
    gone = {re.escape(module) for module in before.modules.keys() - after.modules.keys()}
    gone |= {
        f"{re.escape(old.module)}[.:]{re.escape(name)}"
        for old, new in pairs
        if old.module != new.module
        for name in old.binds & new.binds - after.table(old.module).names.keys()
    }
    if not gone:
        return
    names = "|".join(sorted(gone, key=len, reverse=True))
    pattern = re.compile(rf"(?<![\w.])(?:{names})(?![\w])")
    for module in after.modules.values():
        for node in ast.walk(module.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and (match := pattern.search(node.value))
            ):
                yield Finding(
                    kind=REBOUND,
                    name=match[0],
                    head=f"{module.path}:{node.lineno}",
                    detail="still named in a string, which the proof cannot follow",
                )
