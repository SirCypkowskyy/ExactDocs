"""Where a name leads, and what a change moved."""

from dataclasses import dataclass
from enum import StrEnum

from moveproof.constants import SEVERAL


class Lead(StrEnum):
    """What kind of place a name leads to."""

    UNRESOLVED = "unresolved"
    """Somewhere the proof cannot follow, which is a discrepancy on either side."""
    PATH = "path"
    """A module, a definition or an attribute of one, as an absolute dotted path."""
    TYPING = "typing"
    """A path bound under ``if TYPE_CHECKING:``, which is not there when the module runs."""
    BUILTIN = "builtin"
    """A builtin or an attribute of one, as ``builtins.name``."""
    VALUE = "value"
    """What a name such as ``__file__`` evaluates to in its module, as text."""
    NAMESPACE = "namespace"
    """Every name of the module at the path, as ``globals()`` reads them."""
    SEVERAL = "several"
    """One of the alternatives, in the order the module binds them under its branches."""
    SPLIT = "split"
    """One base name whose statements went to several places, which no head name equals."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Origin:
    """Where a name read in a module leads; without arguments, nowhere the proof can follow."""

    kind: Lead = Lead.UNRESOLVED
    """What the path means."""
    path: str = ""
    """Dotted path or text, for every kind that has one."""
    alternatives: tuple[Origin, ...] = ()
    """The places a name bound in several ways may lead to."""

    @property
    def followed(self) -> bool:
        """Whether the proof knows the one place, or every alternative place, it leads to."""
        lost = self.kind in {Lead.UNRESOLVED, Lead.SPLIT}
        return not lost and all(found.followed for found in self.alternatives)

    def __str__(self) -> str:
        """Spell the origin for one line of evidence.

        Returns:
            The path, the alternatives, or a word for a builtin and for nowhere.
        """
        if self.alternatives:
            return SEVERAL.join(map(str, self.alternatives))
        if self.kind is Lead.TYPING:
            return f"{self.path} (type checking only)"
        if self.kind is Lead.NAMESPACE:
            return f"the names of {self.path}"
        return self.path if self.kind in {Lead.PATH, Lead.VALUE} else self.kind.value


@dataclass(frozen=True, slots=True, kw_only=True)
class Moves:
    """What a change moved, by dotted path."""

    names: dict[str, tuple[str, ...]]
    """Paths before the change, each with the paths the same thing has after it: a name
    paired statements bind, or a module whose file was renamed and whose old name is free."""
    homes: dict[str, frozenset[str]]
    """Base modules, each with the head modules its statements went to and the one its file
    was renamed to, whether or not another file took the old name."""
