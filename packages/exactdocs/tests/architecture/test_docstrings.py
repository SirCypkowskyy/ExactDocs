"""Docstrings that a change drops, shortens or moves, compared with the merge base."""

from pathlib import Path, PurePosixPath

import pytest

from archcheck import parse
from archcheck.docstrings import lost_docstrings
from check_debt import verify
from debt_repo import CATALOG, commit, observed, size
from fixture_repo import git

PROVIDERS = '''"""Resolve the model of each role."""

LIMIT = 3
"""Roles resolved per call."""


class AiProviders:
    """Everything is read at each call."""

    roles: dict
    """Model by role."""

    async def model_for(self, library):
        """Return the model a library may use.

        A library with AI off gets nothing, and nothing is sent.
        """
        return self.roles.get(library)


def bind(role):
    """Bind one role."""
    return role, LIMIT
'''
AI_OFF = "\n        A library with AI off gets nothing, and nothing is sent.\n        "


def compare(before, after, renamed=None):
    found = lost_docstrings(
        [parse(PurePosixPath(path), text) for path, text in before.items()],
        [parse(PurePosixPath(path), text) for path, text in after.items()],
        renamed or {},
    )
    return [(item.rule, item.path, item.symbol, item.line) for item in found]


@pytest.mark.parametrize(
    ("docstring", "symbol", "line"),
    [
        ('"""Resolve the model of each role."""\n', "module", 1),
        ('"""Roles resolved per call."""\n', "LIMIT", 3),
        ('    """Everything is read at each call."""\n', "AiProviders", 7),
        ('    """Model by role."""\n', "AiProviders.roles", 10),
        (
            f'        """Return the model a library may use.\n{AI_OFF}"""\n',
            "AiProviders.model_for",
            13,
        ),
        ('    """Bind one role."""\n', "bind", 21),
    ],
)
def test_a_dropped_docstring_is_reported_where_it_was(docstring, symbol, line) -> None:
    assert docstring in PROVIDERS
    after = {"a.py": PROVIDERS.replace(docstring, "")}
    assert compare({"a.py": PROVIDERS}, after) == [("docstring-removed", "a.py", symbol, line)]


def test_a_shortened_ai_off_explanation_is_shown_and_does_not_fail() -> None:
    after = parse(PurePosixPath("a.py"), PROVIDERS.replace(AI_OFF, ""))
    (found,) = lost_docstrings([parse(PurePosixPath("a.py"), PROVIDERS)], [after], {})
    assert (found.rule, found.symbol, found.line) == (
        "docstring-shortened",
        "AiProviders.model_for",
        13,
    )
    assert found.message.splitlines() == [
        "`AiProviders.model_for` lost text:",
        "-",
        "-A library with AI off gets nothing, and nothing is sent.",
    ]


def test_reworded_and_longer_text_is_left_to_the_ordinary_diff() -> None:
    longer = PROVIDERS.replace("Bind one role.", "Bind one role to its model.")
    reworded = PROVIDERS.replace("Bind one role.", "Attach a role.")
    assert compare({"a.py": PROVIDERS}, {"a.py": longer}) == []
    assert compare({"a.py": PROVIDERS}, {"a.py": reworded}) == []
    bare = "def bind(role):\n    return role\n"
    assert compare({"a.py": bare}, {"a.py": bare.replace(":\n", ':\n    """Bind."""\n')}) == []


def test_a_documented_move_is_not_penalized() -> None:
    head, _, tail = PROVIDERS.partition("\n\ndef bind")
    split = {"a.py": head + "\n", "b.py": '"""Bind roles."""\n\n\ndef bind' + tail}
    assert compare({"a.py": PROVIDERS}, split) == []
    assert compare({"a.py": PROVIDERS}, {"moved.py": PROVIDERS}, {"a.py": "moved.py"}) == []
    assert compare({"a.py": PROVIDERS}, {"a/__init__.py": PROVIDERS}) == []
    assert compare({"a.py": PROVIDERS}, {}) == []
    assert compare({"a.py": ""}, {"a.py": ""}) == []


def test_a_move_that_drops_the_text_is_reported_at_the_destination() -> None:
    bare = PROVIDERS.replace('    """Bind one role."""\n', "")
    head, _, tail = bare.partition("\n\ndef bind")
    split = {"a.py": head + "\n", "b.py": '"""Bind roles."""\n\n\ndef bind' + tail}
    assert compare({"a.py": PROVIDERS}, split) == [("docstring-removed", "b.py", "bind", 4)]
    renamed = PROVIDERS.replace('"""Resolve the model of each role."""\n', "")
    assert compare({"a.py": PROVIDERS}, {"moved.py": renamed}, {"a.py": "moved.py"}) == [
        ("docstring-removed", "moved.py", "module", 1)
    ]
    assert compare({"a.py": PROVIDERS}, {"a/__init__.py": renamed}) == [
        ("docstring-removed", "a/__init__.py", "module", 1)
    ]
    assert compare({"a.py": PROVIDERS}, {"other.py": renamed}) == []


def test_a_renamed_helper_is_found_by_its_signature_and_body() -> None:
    before = {"a.py": 'def _removed(job, tag):\n    """Say what went."""\n    return job, tag\n'}
    after = {
        "b.py": (
            "def other(job, tag):\n    return tag\n"
            "def unrelated(job):\n    return job, tag\n"
            "def removal(job, tag):\n    return job, tag\n"
        )
    }
    assert compare(before, after) == [("docstring-removed", "b.py", "removal", 5)]
    stubs = {"a.py": 'class A:\n    x: int\n    """One."""\n    y: int\n    """Two."""\n'}
    assert compare(stubs, {"a.py": "class A:\n    z: int\n    w: int\n"}) == []


def test_each_definition_of_a_repeated_name_keeps_its_own_text() -> None:
    twice = (
        "if fast:\n"
        '    def load():\n        """Load from memory."""\n'
        "else:\n"
        '    def load():\n        """Load from disk, slowly, one page at a time."""\n'
    )
    swapped = (
        "if fast:\n"
        '    def load():\n        """Load from disk, slowly, one page at a time."""\n'
        "else:\n"
        '    def load():\n        """Load from memory."""\n'
    )
    assert compare({"a.py": twice}, {"a.py": swapped}) == []
    one = twice.replace('        """Load from memory."""\n', "        return 1\n")
    assert compare({"a.py": twice}, {"a.py": one}) == [("docstring-removed", "a.py", "load", 2)]
    assert compare({"a.py": twice}, {"a.py": twice.partition("else")[0]}) == []


def test_a_documented_twin_is_preferred_and_findings_come_in_path_order() -> None:
    before = {"b.py": 'def load():\n    """Load b."""\ndef load():\n    return 1\n'}
    after = {"b.py": 'def load():\n    return 1\ndef load():\n    """Load b from disk."""\n'}
    assert compare(before, after) == []
    before["a.py"] = 'def read():\n    """Read a."""\n'
    assert compare(before, {"b.py": "def load(): ...\n", "a.py": "def read(): ...\n"}) == [
        ("docstring-removed", "a.py", "read", 1),
        ("docstring-removed", "b.py", "load", 1),
    ]


def test_a_name_that_stayed_is_not_taken_for_one_that_moved() -> None:
    before = {
        "a.py": 'def load():\n    """Load a."""\n',
        "b.py": "def load():\n    return 1\n",
    }
    assert compare(before, {"b.py": "def load():\n    return 1\n"}) == []
    assert compare(
        before, {"b.py": "def load():\n    return 1\n", "c.py": "def load(): ...\n"}
    ) == [("docstring-removed", "c.py", "load", 1)]


def source(root: Path, name: str, text: str) -> None:
    (root / CATALOG / name).write_text(text, encoding="utf-8")


def test_ci_fails_on_a_dropped_docstring_and_prints_a_shortened_one(repo, capsys) -> None:
    root, _ = repo
    observed(root, size())
    source(root, "providers.py", PROVIDERS)
    base = commit(root, "documented")
    verify(root, base)
    source(root, "providers.py", PROVIDERS.replace(AI_OFF, ""))
    verify(root, base)
    out = capsys.readouterr().out
    assert f"{CATALOG}providers.py:13: docstring-shortened: `AiProviders.model_for` lost" in out
    assert "-A library with AI off gets nothing, and nothing is sent." in out
    source(root, "providers.py", PROVIDERS.replace('    """Bind one role."""\n', ""))
    with pytest.raises(ValueError, match=r"1 docstrings removed.*\n.*providers.py:21: .*bind"):
        verify(root, base)


def test_a_renamed_file_keeps_its_docstrings_and_loses_none_unseen(repo) -> None:
    root, _ = repo
    observed(root, size())
    source(root, "providers.py", PROVIDERS)
    base = commit(root, "documented")
    git("mv", f"{CATALOG}providers.py", f"{CATALOG}roles.py", cwd=root)
    verify(root, base)
    source(root, "roles.py", PROVIDERS.replace('"""Resolve the model of each role."""\n', ""))
    git("add", ".", cwd=root)
    with pytest.raises(ValueError, match=r"roles.py:1: docstring-removed: module"):
        verify(root, base)
    tests = root / "packages/exactdocs/tests"
    tests.mkdir(exist_ok=True)
    (tests / "helper.py").write_text(PROVIDERS, encoding="utf-8")
    source(root, "roles.py", PROVIDERS)
    base = commit(root, "a documented test helper")
    (tests / "helper.py").write_text("LIMIT = 3\n", encoding="utf-8")
    verify(root, base)


def test_only_the_change_since_the_merge_base_is_compared(repo) -> None:
    root, _ = repo
    observed(root, size())
    source(root, "providers.py", "def bind(role):\n    return role\n")
    fork = commit(root, "undocumented at the fork")
    git("checkout", "-b", "feature", cwd=root)
    source(root, "other.py", "VALUE = 1\n")
    commit(root, "the feature leaves providers alone")
    git("checkout", "-", cwd=root)
    source(root, "providers.py", 'def bind(role):\n    """Bind one role."""\n    return role\n')
    base = commit(root, "the base branch documents it later")
    git("checkout", "feature", cwd=root)
    assert fork != base
    verify(root, base)


def test_a_file_split_in_two_is_read_from_the_deleted_and_the_added_side(repo) -> None:
    root, _ = repo
    observed(root, size())
    source(root, "providers.py", PROVIDERS)
    base = commit(root, "documented")
    head, _, tail = PROVIDERS.partition("\n\ndef bind")
    (root / CATALOG / "providers.py").unlink()
    source(root, "_roles.py", head + "\n")
    source(root, "_bind.py", '"""Bind roles."""\n\n\ndef bind' + tail)
    git("add", ".", cwd=root)
    verify(root, base)
    source(root, "_bind.py", "def bind(role):\n    return role, LIMIT\n")
    with pytest.raises(ValueError, match=r"_bind.py:1: docstring-removed: bind"):
        verify(root, base)


def test_text_that_left_a_deleted_file_is_looked_for_in_the_files_that_changed(repo) -> None:
    root, _ = repo
    observed(root, size())
    source(root, "providers.py", 'def bind(role):\n    """Bind one role."""\n    return role\n')
    base = commit(root, "documented")
    (root / CATALOG / "providers.py").unlink()
    source(root, "a.py", "def bind(role):\n    return role\n")
    with pytest.raises(ValueError, match=r"a.py:1: docstring-removed: bind"):
        verify(root, base)
