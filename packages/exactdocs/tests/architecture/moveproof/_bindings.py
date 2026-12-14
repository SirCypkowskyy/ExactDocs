"""Compare what each unchanged statement reads from its module before and after."""

from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import replace

from archcheck import Module
from moveproof._effects import is_logger, own_logger
from moveproof._origins import Origins
from moveproof._statements import imports, scan
from moveproof.constants import FUTURE
from moveproof.kinds import Kind
from moveproof.models import Finding, Lead, Moves, Names, Origin, Pairs, Statement


def translation(pairs: Pairs, files: Mapping[str, str], before: Origins, after: Origins) -> Moves:
    """Map what moved to where it is now.

    Args:
        pairs: Every pair of statements, changed ones included.
        files: Dotted names of the modules whose files were renamed, with their new names.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Returns:
        Each name paired statements bound with where the same statements bind it now, and
        each renamed module with its new name unless another file took the old one. A name
        whose statements went to several modules leads to all of them, which no reader can
        match.
    """
    found: defaultdict[str, set[str]] = defaultdict(set)
    homes: defaultdict[str, set[str]] = defaultdict(set)
    for old, new in [*files.items(), *((old.module, new.module) for old, new in pairs)]:
        homes[old].add(new)
    for old, new in pairs:
        for name in old.binds & new.binds:
            found[f"{old.module}.{name}"].add(f"{new.module}.{name}")
    names: dict[str, tuple[str, ...]] = {
        old: (new,)
        for old, new in files.items()
        if old not in after.modules and new not in before.modules
    }
    names |= {origin: tuple(sorted(targets)) for origin, targets in found.items()}
    return Moves(names=names, homes={old: frozenset(new) for old, new in homes.items()})


def translate(moved: Moves, origin: Origin) -> Origin:
    """Rewrite a base origin so that what moved still counts as the same thing.

    Args:
        moved: Result of ``translation``.
        origin: An origin resolved in the base revision.

    Returns:
        The origin the same definition or module has at the head, the origin itself when
        nothing moved, or a split one when its statements went to several places.
    """
    if origin.alternatives:
        found = tuple(translate(moved, one) for one in origin.alternatives)
        return replace(origin, alternatives=found)
    if origin.kind not in {Lead.PATH, Lead.TYPING, Lead.NAMESPACE}:
        return origin
    parts = origin.path.split(".")
    for end in range(len(parts), 0, -1):
        if targets := moved.names.get(".".join(parts[:end])):
            paths = [".".join([target, *parts[end:]]) for target in targets]
            found = tuple(replace(origin, path=path) for path in paths)
            return found[0] if len(found) == 1 else Origin(kind=Lead.SPLIT, alternatives=found)
    return origin


def counterparts(
    moved: Moves, before: Origins, after: Origins
) -> Iterator[tuple[Module | None, Module]]:
    """Pair each head module with the base module it continues.

    Args:
        moved: Result of ``translation``.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        Every module of the head with the module of the same name at the base, or the one
        its file was renamed from, or nothing for a new module.
    """
    earlier = {new[0]: old for old, new in moved.names.items() if old in before.modules}
    for name, new in after.modules.items():
        yield before.modules.get(earlier.get(name, name)), new


def _line(label: str, was: Origin, now: Origin) -> str:
    """Write one line of evidence.

    Args:
        label: What a statement takes from its module.
        was: Where it led, as it would be spelled at the head.
        now: Where it leads.

    Returns:
        ``label: origin -> origin``, or an empty string when both lead to one known place.
    """
    return "" if was == now and now.followed else f"{label}: {was} -> {now}"


def _seen(origins: Origins, module: str, name: str, names: Names) -> Origin:
    """Resolve a name the way one statement uses it.

    Args:
        origins: Origins of a revision.
        module: Module the statement stands in.
        name: A name it reads.
        names: Symbols of the statement.

    Returns:
        The origin of the name, or the names of the module for a builtin such as
        ``globals`` that the statement lets read them.
    """
    origin = origins.of(module, name)
    reads_module = name in names.namespace and origin.kind is Lead.BUILTIN
    return Origin(kind=Lead.NAMESPACE, path=module) if reads_module else origin


def _names_taken(
    old: Statement, new: Statement, moved: Moves, before: Origins, after: Origins
) -> Iterator[str]:
    """Resolve the names one statement reads, on both sides.

    Args:
        old: The statement at the base.
        new: The same statement at the head.
        moved: Result of ``translation``.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        A line for each name, attribute of a name or submodule import its reader relies on
        that leads elsewhere. The logger a module creates for itself counts as the same
        logger in whichever module the statement stands.
    """
    names = scan(old.nodes[0])
    logger = is_logger(old.module, old.nodes[0], before)
    maybe = {name for name in names.maybe if before.of(old.module, name).followed}
    read = (names.read | maybe) - ({"__name__"} if logger else set())
    for name in sorted(read):
        now = _seen(after, new.module, name, names)
        own = own_logger(old.module, name, before) and own_logger(new.module, name, after)
        was = now if own else translate(moved, _seen(before, old.module, name, names))
        yield _line(name, was, now)
    for dotted in sorted(names.chains):
        root, _, rest = dotted.partition(".")
        start, start_now = before.of(old.module, root), after.of(new.module, root)
        followed = root in read and start.kind is not Lead.BUILTIN and start.followed
        if followed and translate(moved, start) == start_now:
            was = translate(moved, before.attribute(start, rest))
            yield _line(dotted, was, after.attribute(start_now, rest))
    for dotted in sorted(before.table(old.module).plain - after.table(new.module).plain):
        if dotted.partition(".")[0] in read:
            yield f"import {dotted}: loaded -> gone"


def _context_taken(
    old: Statement, new: Statement, moved: Moves, before: Origins, after: Origins
) -> Iterator[str]:
    """Resolve what else one statement takes from where it stands, on both sides.

    Args:
        old: The statement at the base.
        new: The same statement at the head.
        moved: Result of ``translation``.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        A line for each global it writes, import inside it, attribute read from what such
        an import binds, and for the compiler features of its module, when it differs.
    """
    names = scan(old.nodes[0])
    for name in sorted(names.written):
        was = translate(moved, Origin(kind=Lead.PATH, path=f"{old.module}.{name}"))
        yield _line(f"global {name}", was, Origin(kind=Lead.PATH, path=f"{new.module}.{name}"))
    inner = zip(
        imports(before.modules[old.module], old.nodes[0]),
        imports(after.modules[new.module], new.nodes[0]),
        strict=True,
    )
    for was, now in inner:
        yield _line(was.text, translate(moved, before.resolve(was.loads)), after.resolve(now.loads))
        for dotted in sorted(names.chains):
            root, _, rest = dotted.partition(".")
            if root == was.local:
                led = translate(moved, before.resolve(f"{was.target}.{rest}"))
                yield _line(dotted, led, after.resolve(f"{now.target}.{rest}"))
    features, features_now = before.table(old.module).futures, after.table(new.module).futures
    if features != features_now:
        yield f"{FUTURE}: {features} -> {features_now}"


def rebindings(same: Pairs, moved: Moves, before: Origins, after: Origins) -> Iterator[Finding]:
    """Find unchanged statements whose module gives them something else than before.

    Args:
        same: Pairs with identical trees, from every module.
        moved: Result of ``translation``.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per pair, with a ``name: origin -> origin`` line for each binding that
        changed or cannot be followed.
    """
    for old, new in same:
        taken = [
            *_names_taken(old, new, moved, before, after),
            *_context_taken(old, new, moved, before, after),
        ]
        if changes := list(filter(None, dict.fromkeys(taken))):
            yield Finding.of(Kind.REBOUND, old, new, "\n".join(changes))
