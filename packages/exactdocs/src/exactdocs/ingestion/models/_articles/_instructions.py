"""The instruction files an import keeps (``AGENTS.md`` and the like), and their policy."""

from dataclasses import dataclass, field
from enum import StrEnum


class InstructionPolicy(StrEnum):
    """Whether a library's imports keep its ``AGENTS.md`` / ``CLAUDE.md`` files (RET-08)."""

    DROP = "drop"
    """Keep none (repo guidance off, the default)."""
    KEEP = "keep"
    """Keep the root's and the selected files' folders' files with each version."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportedInstruction:
    """An instruction file (``AGENTS.md`` / ``CLAUDE.md``) of the commit (RET-08).

    Kept for agentic retrieval when the library's repo guidance is on. Untrusted repository text.
    """

    path: str
    """Repository-relative: the root's or a selected file's folder's."""
    content: str = field(repr=False)
    """Its decoded text."""
