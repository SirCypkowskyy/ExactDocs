"""What the move proof compares and what it reports."""

import ast
from dataclasses import dataclass
from enum import StrEnum

from archcheck import Module
from moveproof.constants import SEVERAL, UNNAMED
from moveproof.kinds import Kind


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Statement:
    """One top-level statement of a module, with its attribute docstring."""

    name: str
    """The single name it binds, or an empty string."""
    binds: frozenset[str]
    """Every name it binds in its module, loop and walrus targets included."""
    path: str
    """Repository path of its module."""
    module: str
    """Dotted import name of its module."""
    position: int
    """Its place among the statements of its module."""
    nodes: tuple[ast.stmt, ...]
    """The statement, then the docstring that follows an assignment."""
    tree: str
    """Every syntax field of the nodes except source positions."""
    text: str
    """Its source lines, decorators included, for a diff a reviewer can read."""

    @property
    def line(self) -> int:
        """Line it starts on, below its decorators."""
        return self.nodes[0].lineno

    @property
    def where(self) -> str:
        """Location printed in the verdict, as ``path:line``."""
        return f"{self.path}:{self.line}"


type Pairs = list[tuple[Statement, Statement]]
"""Statements of the base, each with its counterpart at the head."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Names:
    """What the compiler's symbol table says one statement asks of its module and gives it."""

    read: frozenset[str]
    """Names it looks up in the module's namespace or the builtins."""
    maybe: frozenset[str]
    """Names it reads from the module only if the module has them: a class attribute read
    before the class body assigns it, and a name inside a quoted annotation."""
    written: frozenset[str]
    """Module names it assigns from inside a function, through ``global``."""
    defined: frozenset[str]
    """Module names it assigns or defines when it runs."""
    namespace: frozenset[str]
    """Builtins it uses in a way that reads or writes the names of its module."""
    imported: frozenset[str]
    """Module names it binds with an import."""
    chains: frozenset[str]
    """Every attribute access on a plain name, as ``name.attribute``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Imported:
    """One name of an import statement, resolved against the package it stands in."""

    text: str
    """The import reduced to this name, without its alias."""
    local: str
    """Name it binds where it stands."""
    target: str
    """Absolute dotted path the name is bound to, or the relative path as written when it
    climbs out of the tree."""
    loads: str
    """Absolute dotted path it asks the import system for, parents included."""
    module: str
    """The module the statement names: the one it imports from, or the one it imports."""
    line: int
    """Line of the statement."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Table:
    """The namespace of one module, as the proof follows it."""

    names: dict[str, tuple[Origin, ...]]
    """Every module-level name with what it may be bound to once the module has run: the
    last binding that stands directly in the body, then any under a branch below it. A path
    of the module itself is a definition; any other is an import still to be followed."""
    starred: bool
    """Whether a star import may rebind any name."""
    modules: frozenset[str]
    """Names bound by ``import a`` or ``import a.b as c``, which are modules in any tree."""
    imports: tuple[Imported, ...]
    """Imports that stand directly in the module body, in source order."""
    plain: frozenset[str]
    """Dotted modules loaded by ``import a.b`` without an alias, wherever it stands."""
    futures: str
    """Compiler features turned on, or a word for none."""
    coding: str
    """Declared source encoding, or a word for none."""
    documented: bool
    """Whether the module has a docstring."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Finding:
    """One statement, name or export list the proof paired or could not pair."""

    kind: Kind
    """What it says."""
    name: str
    """Bound name, ``module.name`` for a module's namespace, or a placeholder."""
    base: str = ""
    """Where it was, as ``path:line`` or a path; empty when it is new."""
    head: str = ""
    """Where it is, as ``path:line`` or a path; empty when it is gone."""
    detail: str = ""
    """A unified diff, one ``name: origin -> origin`` line per binding, or the first line."""

    @classmethod
    def of(
        cls, kind: Kind, base: Statement | None, head: Statement | None, detail: str = ""
    ) -> Finding:
        """Describe one statement in the verdict.

        Args:
            kind: What the finding says.
            base: The statement before the change.
            head: The statement after it.
            detail: Evidence; the statement's first line below its decorators by default.

        Returns:
            The finding, located on each side that has the statement.
        """
        known = base or head
        assert known
        lines = known.text.splitlines()
        return cls(
            kind=kind,
            name=known.name or UNNAMED,
            base=base.where if base else "",
            head=head.where if head else "",
            detail=detail or next(line for line in lines if not line.startswith("@")).strip(),
        )

    @classmethod
    def within(
        cls, kind: Kind, name: str, base: Module | None, head: Module, detail: str
    ) -> Finding:
        """Describe something about a module as a whole.

        Args:
            kind: What the finding says.
            name: What it is about.
            base: The module before the change, if it existed.
            head: The module after it.
            detail: Evidence.

        Returns:
            The finding, located at the file on each side that has the module.
        """
        return cls(
            kind=kind,
            name=name,
            base=str(base.path) if base else "",
            head=str(head.path),
            detail=detail,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Verdict:
    """The result of comparing two source trees."""

    compared: int
    """Statements of changed modules found unchanged on both sides, moved ones included."""
    moved: tuple[Finding, ...]
    """Unchanged statements that now live in another module."""
    discrepancies: tuple[Finding, ...]
    """Everything the proof found that a move would not do, or could not follow."""

    @property
    def passed(self) -> bool:
        """Whether the proof found nothing; it does not show that nothing is there."""
        return not self.discrepancies


@dataclass(frozen=True, slots=True, kw_only=True)
class Report:
    """A verdict for two commits, as written to the report file."""

    base: str
    """Commit the change started from."""
    head: str
    """Commit that was proved."""
    verdict: Verdict
    """What the comparison of the covered sources found."""
    unchecked: tuple[str, ...]
    """Changed files outside the covered sources, which the verdict says nothing about."""
