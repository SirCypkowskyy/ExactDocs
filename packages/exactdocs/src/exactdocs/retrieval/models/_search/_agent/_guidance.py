"""A library's ``AGENTS.md`` / ``CLAUDE.md`` files as an agentic run is given them (RET-08)."""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._agents import (
    GUIDANCE_ANGLES,
    GUIDANCE_CUT,
    GUIDANCE_IGNORABLE,
    INSTRUCTION_FILE_NAMES,
    MAX_GUIDANCE_CHARS,
    MAX_GUIDANCE_FILE_CHARS,
    MAX_GUIDANCE_FILES,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InstructionFile:
    """An ``AGENTS.md`` / ``CLAUDE.md`` file kept with the searched version's manifest."""

    path: str
    """Repository-relative, e.g. ``AGENTS.md`` or ``docs/guide/CLAUDE.md``."""
    content: str = field(repr=False)
    """Its text: untrusted repository content."""


def _guidance_text(text: str) -> str:
    """Make an instruction file safe to frame: no control characters, no block tags, bounded.

    Args:
        text: The file as the repository has it.

    Returns:
        The text NFKC-normalized (fullwidth and small forms fold), without control, format or
        default-ignorable characters (newlines and tabs stay), with every ``<`` / ``>`` and
        lookalike written as ``&lt;`` / ``&gt;`` (``GUIDANCE_ANGLES``), so no part of it can
        open or close a block; cut at ``MAX_GUIDANCE_FILE_CHARS`` (``GUIDANCE_CUT`` says so).
    """

    def visible(value: str) -> str:
        """Drop control, format and default-ignorable characters; newlines and tabs stay.

        Args:
            value: The text.

        Returns:
            What is left.
        """
        kept = (c for c in value if c in "\n\t" or not unicodedata.category(c).startswith("C"))
        return GUIDANCE_IGNORABLE.sub("", "".join(kept))

    clean = visible(unicodedata.normalize("NFKC", visible(text))).translate(GUIDANCE_ANGLES)
    if len(clean) <= MAX_GUIDANCE_FILE_CHARS:
        return clean
    return clean[: MAX_GUIDANCE_FILE_CHARS - len(GUIDANCE_CUT)] + GUIDANCE_CUT


def _guidance_path(path: str) -> bool:
    """Say whether a stored path can name a file of the guidance workspace.

    Args:
        path: The repository-relative path.

    Returns:
        True for a plain relative path ending in an instruction file's name.
    """
    parts = path.split("/")
    return (
        bool(path)
        and path.isprintable()
        and all(p not in {"", ".", ".."} and p.lower() != ".git" for p in parts)
        and parts[-1] in INSTRUCTION_FILE_NAMES
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class GuidanceFiles:
    """The instruction files one agentic run is given, already framed and bounded (RET-08)."""

    files: tuple[InstructionFile, ...]
    """At most ``MAX_GUIDANCE_FILES``, shallowest first, at most ``MAX_GUIDANCE_CHARS`` together."""
    trusted: bool = False
    """True: the root's file is also part of the system instructions (``RepoGuidance.TRUSTED``)."""

    @classmethod
    def of(cls, files: Sequence[InstructionFile], *, trusted: bool) -> GuidanceFiles | None:
        """Bound and frame a version's instruction files for one run.

        Args:
            files: What the manifest keeps.
            trusted: Whether the library is trusted.

        Returns:
            The files to give the agent, or ``None`` when none is left.
        """
        seen: set[str] = set()
        kept: list[InstructionFile] = []
        total = 0
        for found in sorted(files, key=lambda f: (f.path.count("/"), f.path)):
            if found.path in seen or not _guidance_path(found.path):
                continue
            seen.add(found.path)
            text = _guidance_text(found.content)
            if len(kept) >= MAX_GUIDANCE_FILES or total + len(text) > MAX_GUIDANCE_CHARS:
                break
            total += len(text)
            kept.append(InstructionFile(path=found.path, content=text))
        return cls(files=tuple(kept), trusted=trusted) if kept else None
