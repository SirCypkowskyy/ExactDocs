"""Compare what importing each module loads."""

import sys
from collections import defaultdict
from collections.abc import Iterator

from moveproof._bindings import counterparts, translate
from moveproof._effects import acts
from moveproof._origins import Origins
from moveproof._statements import statements
from moveproof.constants import FUTURE
from moveproof.kinds import Kind
from moveproof.models import Finding, Imported, Lead, Moves, Origin, Pairs, Statement
from moveproof.order._state import reads_state


class Loads:
    """Follow the body imports of the head to modules that were not loaded at the base.

    A module that existed and was not loaded is new to its importer, and so is an installed
    module nothing imported, the standard library aside. A new module counts as loaded
    before when the statements it received were, and is then followed through its own
    imports. So is a package on the way to an import whose ``__init__.py`` holds nothing
    but imports, and a module that existed, holds nothing that acts or reads state and
    received statements from a module its importer loaded: the move with a name left behind.
    """

    def __init__(self, pairs: Pairs, moved: Moves, before: Origins, after: Origins) -> None:
        """Remember both revisions and which modules the statements of each new one left.

        Args:
            pairs: Every pair of statements, changed ones included.
            moved: What moved, and where it is now.
            before: Origins of the base revision.
            after: Origins of the head revision.
        """
        self._moved, self._before, self._after = moved, before, after
        self._modules = list(counterparts(moved, before, after))
        self._continued = {new.name for old, new in self._modules if old}
        self._sources: defaultdict[str, set[str]] = defaultdict(set)
        for old, new in pairs:
            self._sources[new.module].add(old.module)

    def findings(self) -> Iterator[Finding]:
        """Find imports through which a module loads something it did not load before.

        Yields:
            One finding per newly loaded module, at the body import of a module that exists
            on both sides.
        """
        for old, new in self._modules:
            if old is None or (old.path, old.source) == (new.path, new.source):
                continue
            was = self._before.loads(old.name)
            seen = self._outside(was)
            seen |= {translate(self._moved, Origin(kind=Lead.PATH, path=name)).path for name in was}
            for item in self._after.table(new.name).imports:
                for found in self._reached(item, was, seen):
                    detail = f"importing {new.name} now loads {found}, which it did not before"
                    yield Finding(
                        kind=Kind.LOADED,
                        name=item.text,
                        head=f"{new.path}:{item.line}",
                        detail=detail,
                    )

    def _outside(self, modules: frozenset[str]) -> set[str]:
        """List what modules of the base import from outside the tree.

        Args:
            modules: Dotted names of base modules.

        Returns:
            Each installed module their bodies name in an import, with its parent packages.
        """
        named = {i.module for name in modules for i in self._before.table(name).imports}
        return {
            ".".join(parts[:end])
            for parts in (path.split(".") for path in named)
            for end in range(1, len(parts) + 1)
            if not self._before.is_module(parts[0])
        }

    def _reached(self, start: Imported, was: frozenset[str], seen: set[str]) -> Iterator[str]:
        """Follow one import to what it loads that was not loaded before.

        Args:
            start: A body import of a head module.
            was: Base modules importing that module loaded.
            seen: Head names of everything loaded before, which grows with what is visited.

        Yields:
            Dotted names of the modules that are new to the importer.
        """
        pending = [start]
        while pending:
            item = pending.pop()
            parts = item.loads.split(".")
            names = [".".join(parts[:end]) for end in range(1, len(parts) + 1)]
            final = [name for name in names if name in self._after.modules][-1:]
            for name in names:
                if name in seen or not parts[0].isidentifier() or parts[0] == FUTURE:
                    continue
                seen.add(name)
                if name not in self._after.modules:
                    installed = not self._after.is_module(parts[0])
                    installed &= parts[0] not in sys.stdlib_module_names  # always there
                    if installed and f"{item.module}.".startswith(f"{name}."):
                        seen.update(names)
                        yield item.module
                elif self._new_to(name, was, final=[name] == final):
                    yield name
                else:
                    pending += self._after.table(name).imports

    def _new_to(self, name: str, was: frozenset[str], *, final: bool) -> bool:
        """Decide whether loading a head module runs something its importer did not run.

        Args:
            name: Dotted name of a head module that was not loaded before.
            was: Base modules the importer loaded.
            final: Whether the import asks for this module, not for one below it.

        Returns:
            True for a module that existed, unless it is a package on the way that holds
            nothing but imports or only defines things, reads no state and took statements
            from what was loaded; and for a new module whose statements were not loaded.
        """
        received = self._sources.get(name, set())
        if name not in self._continued:
            return bool(received) and received.isdisjoint(was)
        held = list(statements(self._after.modules[name]))
        if (received - {name}) & was and not any(self._timed(item) for item in held):
            return False
        return final or bool(held)

    def _timed(self, statement: Statement) -> bool:
        """Decide whether it matters when a statement of the head runs.

        Args:
            statement: A statement of a module that took statements from another one.

        Returns:
            True when it acts, and when it reads state that loading its module earlier
            would catch at another moment.
        """
        return acts(statement, self._after) or reads_state(statement, self._after)
