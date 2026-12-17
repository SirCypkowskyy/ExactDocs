"""What the proof reports."""

from dataclasses import dataclass

from archcheck import Module
from moveproof.constants import UNNAMED
from moveproof.kinds import Kind
from moveproof.models._tables import Statement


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
