"""#929: every ExactDocs module and command named outside ``packages/`` still exists.

``deploy/Dockerfile``'s ``models`` stage imports ``exactdocs.bootstrap.cli.models_pull`` in a
``python -c`` one-liner and runs ``exactdocs models pull``. Pull request CI only lints the
Dockerfile, and ty checks ``packages/`` alone, so a move that misses one of these names would pass
CI and first fail in a release's image build. These tests read the names from the text of every
file outside ``packages/`` that runs ExactDocs code by name (``deploy/``, the workflows and the
``justfile``) and resolve each one: the module imports and holds every name imported from it, and
every command the Dockerfile runs is registered.
"""

import importlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

from exactdocs.bootstrap.cli.commands import app

ROOT = Path(__file__).resolve().parents[4]
DOCKERFILE = ROOT / "deploy" / "Dockerfile"
SOURCES = sorted(
    [
        *(path for path in (ROOT / "deploy").rglob("*") if path.is_file()),
        *(ROOT / ".github" / "workflows").glob("*.yml"),
        ROOT / "justfile",
    ]
)
"""The files outside ``packages/`` that name ExactDocs modules (Python, shell, YAML, Dockerfile)."""

MODULE = r"exactdocs(?:_kernel)?(?:\.\w+)+"
NAME = r"\w+(?:\s+as\s+\w+)?"
FROM_IMPORT = re.compile(
    rf"(?<![\w.])from\s+(?P<module>{MODULE})\s+import\s+"
    rf"(?:\((?P<grouped>\s*{NAME}(?:\s*,\s*{NAME})*\s*,?\s*)\)"
    rf"|(?P<names>{NAME}(?:[ \t]*,[ \t]*{NAME})*))"
)
"""``from exactdocs.x import a, b as c`` or a parenthesised list, also folded across YAML lines."""
IMPORT = re.compile(rf"(?<![\w.])import\s+(?P<module>{MODULE})")
RUN_MODULE = re.compile(rf"(?<![\w.])-m\s+(?P<module>{MODULE})")
COMMAND = re.compile(r"bin/exactdocs(?P<words>(?:[ \t]+[a-z][a-z-]*)+)")
"""``.../bin/exactdocs models pull``: the words up to the first option, argument or operator."""


@dataclass(frozen=True)
class Reference:
    """A module (and the names taken from it) that a file outside ``packages/`` relies on."""

    path: str
    line: int
    module: str
    names: tuple[str, ...]

    def __str__(self) -> str:
        names = f" import {', '.join(self.names)}" if self.names else ""
        return f"{self.path}: {self.module}{names}"


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def references(path: Path, root: Path = ROOT) -> list[Reference]:
    """Every ExactDocs module ``path`` imports or runs with ``-m``, by its dotted name.

    Args:
        path: A file to read.
        root: The directory the references name ``path`` relative to.

    Returns:
        The references, in the order of the file.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return []
    shown = path.relative_to(root).as_posix()
    found = [
        Reference(
            shown,
            _line(text, match.start()),
            match["module"],
            tuple(
                name.split()[0]
                for name in (match["grouped"] or match["names"]).split(",")
                if name.strip()
            ),
        )
        for match in FROM_IMPORT.finditer(text)
    ]
    found += [
        Reference(shown, _line(text, match.start()), match["module"], ())
        for pattern in (IMPORT, RUN_MODULE)
        for match in pattern.finditer(text)
    ]
    return sorted(found, key=lambda reference: reference.line)


REFERENCES = [reference for path in SOURCES for reference in references(path)]


def test_the_scan_finds_the_models_stage_import() -> None:
    # The import #907 nearly broke: if the patterns stop matching it, the test below is vacuous.
    assert [
        reference.names
        for reference in REFERENCES
        if reference.path == "deploy/Dockerfile" and reference.module.endswith(".models_pull")
    ] == [("default_models",)]


def test_the_scan_reads_folded_and_parenthesised_imports(tmp_path: Path) -> None:
    folded = tmp_path / "folded.yml"
    folded.write_text(
        'run: >-\n  uv run python -c "import os; from exactdocs.a.b import\n'
        '  X as p; print(p)"\n'
        "  python -m exactdocs_kernel.c\n"
        "from exactdocs.d import (\n    E,\n    F as G,\n)\n",
        encoding="utf-8",
    )

    found = [(ref.line, ref.module, ref.names) for ref in references(folded, tmp_path)]

    assert found == [
        (2, "exactdocs.a.b", ("X",)),
        (4, "exactdocs_kernel.c", ()),
        (5, "exactdocs.d", ("E", "F")),
    ]


@pytest.mark.parametrize("reference", REFERENCES, ids=str)
def test_every_module_named_outside_packages_imports(reference: Reference) -> None:
    module = importlib.import_module(reference.module)

    missing = [name for name in reference.names if not hasattr(module, name)]
    assert not missing, f"line {reference.line}: {reference.module} has no {', '.join(missing)}"


def _dockerfile_commands() -> list[tuple[str, ...]]:
    """The ``exactdocs`` commands the Dockerfile runs: in a ``RUN`` and as the image's default."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    commands = [tuple(match["words"].split()) for match in COMMAND.finditer(text)]
    entrypoint = json.loads(re.findall(r"^ENTRYPOINT (.+)$", text, re.MULTILINE)[-1])
    if entrypoint[-1] == "exactdocs":
        commands.append(tuple(json.loads(re.findall(r"^CMD (.+)$", text, re.MULTILINE)[-1])))
    return commands


def test_the_dockerfile_runs_models_pull_and_serves() -> None:
    assert {("models", "pull"), ("serve",)} <= set(_dockerfile_commands())


@pytest.mark.parametrize("words", _dockerfile_commands(), ids=" ".join)
def test_every_command_the_dockerfile_runs_is_registered(words: tuple[str, ...]) -> None:
    node = app
    for at, word in enumerate(words):
        assert word in list(node), f"exactdocs {' '.join(words[: at + 1])}: no such command"
        node = node[word]
