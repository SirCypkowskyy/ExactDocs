"""Check that a statement which reads state on import still runs after what fills it."""

from collections import defaultdict
from collections.abc import Iterator

from moveproof._effects import acts
from moveproof._origins import Origins
from moveproof._statements import statements
from moveproof.kinds import Kind
from moveproof.models import Finding, Moves, Pairs, Statement
from moveproof.order._state import reads_state
from moveproof.order._turns import label, turn


class Readers:
    """Hold a reader of state to everything that ran before it.

    A definition such as ``SUPPORTED = frozenset(PARSERS)`` evaluates a module-level name
    when it runs. What it finds there was put by the statements that acted above it in its
    old module, and by the modules that the imports above it loaded. An import counts as
    filling state when a module it loads, directly or in turn, holds a statement that acts.
    """

    def __init__(self, moved: Moves, before: Origins, after: Origins) -> None:
        """Remember both revisions.

        Args:
            moved: What moved, and where it is now.
            before: Origins of the base revision.
            after: Origins of the head revision.
        """
        self._moved, self._before, self._after = moved, before, after
        self._acting: dict[tuple[int, str], bool] = {}

    def findings(self, same: Pairs) -> Iterator[Finding]:
        """Find statements that read state on import before what used to fill it.

        Args:
            same: Pairs with identical trees from the changed modules.

        Yields:
            One finding per such statement, naming the first statement or module it may now
            overtake.
        """
        ahead: defaultdict[str, list[Statement]] = defaultdict(list)
        for old, new in sorted(same, key=lambda pair: pair[0].position):
            actors = ahead[old.module]
            if acts(old, self._before):
                actors.append(new)
            elif reads_state(old, self._before):
                at = turn(old.module, new, self._after)
                apart = [actor for actor in actors if actor.path != new.path]
                turns = [(turn(old.module, actor, self._after), actor) for actor in apart]
                late = [label(a) for found, a in turns if found is None or (at or 0) <= found]
                late += self._unloaded(old, new, at or 0)
                if late:
                    detail = f"reads state on import and may now run before {late[0]}"
                    yield Finding.of(Kind.REORDERED, old, new, detail)

    def _fills(self, module: str, origins: Origins) -> bool:
        """Decide whether importing a module may change state.

        Args:
            module: Dotted module name.
            origins: Origins of its revision.

        Returns:
            True when it holds a statement that acts.
        """
        key = (id(origins), module)
        if key not in self._acting:
            source = origins.modules.get(module)
            self._acting[key] = source is not None and any(
                acts(statement, origins) for statement in statements(source)
            )
        return self._acting[key]

    def _above(self, module: str, line: int, origins: Origins) -> set[str]:
        """List what the imports above a line of a module body load.

        Args:
            module: Dotted module name.
            line: Line the imports stand above, or 0 for no imports at all.
            origins: Origins of its revision.

        Returns:
            Every module of the tree they load, directly or in turn.
        """
        imports = [item for item in origins.table(module).imports if item.line < line]
        return {name for item in imports for name in origins.loads(item.loads)}

    def _unloaded(self, old: Statement, new: Statement, at: int) -> list[str]:
        """List the modules that were loaded before a reader ran and may not be now.

        A module that is gone, or whose statements left, is looked for in the modules its
        file or its statements went to.

        Args:
            old: The reader at the base.
            new: The reader at the head.
            at: Line of its old module where it runs now, or 0 when that is unknown.

        Returns:
            One phrase per module that fills state and is loaded neither by the imports
            above the reader in its new module nor by the ones above its turn in the old one.
        """
        now = self._above(new.module, new.line, self._after)
        now |= self._above(old.module, at, self._after) | {new.module}
        late = []
        for name in sorted(self._above(old.module, old.line, self._before) - {old.module}):
            if not self._fills(name, self._before):
                continue
            homes = {name, *self._moved.homes.get(name, ())}
            wanted = {home for home in homes if self._fills(home, self._after)}
            late += [f"{home} is loaded" for home in sorted(wanted - now)]
        return late
