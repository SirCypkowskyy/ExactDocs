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
    return [
        (item.rule, item.path, item.symbol, item.line)
        for item in found
        if item.rule != "docstring-gone"
    ]


def gone(before, after):
    found = lost_docstrings(
        [parse(PurePosixPath(path), text) for path, text in before.items()],
        [parse(PurePosixPath(path), text) for path, text in after.items()],
        {},
    )
    return [(item.path, item.symbol, item.line) for item in found if item.rule == "docstring-gone"]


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
    shorter = PROVIDERS.replace("Bind one role.", "Bind role.")
    assert compare({"a.py": PROVIDERS}, {"a.py": shorter}) == [
        ("docstring-shortened", "a.py", "bind", 21)
    ]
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
        "a.py": 'def load():\n    """Load a."""\n    return 2\n',
        "b.py": "def load():\n    return 1\n",
    }
    assert compare(before, {"b.py": "def load():\n    return 1\n"}) == []
    assert compare(
        before, {"b.py": "def load():\n    return 1\n", "c.py": "def load():\n    return 2\n"}
    ) == [("docstring-removed", "c.py", "load", 1)]


SCORER = (
    'class _Scorer:\n    """Score hits by rank and recency, newest first."""\n\n'
    '    weight: int = 1\n    """Weight of the rank."""\n\n'
    '    def run(self, hits):\n        """Order the hits.\n\n'
    '        Ties keep their input order.\n        """\n        return sorted(hits)\n'
)


@pytest.mark.parametrize(
    ("docstring", "empty", "symbol", "line"),
    [
        ('"""Score hits by rank and recency, newest first."""', '""""""', "_Scorer", 1),
        ('"""Weight of the rank."""', '"""   """', "_Scorer.weight", 4),
        ('"""Weight of the rank."""', '"""\n    """', "_Scorer.weight", 4),
        ('    """Weight of the rank."""', "    # Weight of the rank.", "_Scorer.weight", 4),
    ],
)
def test_a_docstring_without_a_word_counts_as_removed(docstring, empty, symbol, line) -> None:
    after = {"x.py": SCORER.replace(docstring, empty)}
    assert compare({"x.py": SCORER}, after) == [("docstring-removed", "x.py", symbol, line)]


def test_an_unrelated_namesake_in_another_file_is_no_move() -> None:
    row = 'class _Row:\n    """One stored hit with its rank."""\n\n    rank: int\n    """Rank."""\n'
    before = {"a.py": row + 'LIMIT = 3\n"""Rows per page."""\n', "b.py": "x = 1\n"}
    other = "x = 1\n\n\nclass _Row:\n    name: str\n    rank: str\n\n\nLIMIT = 4\n"
    assert compare(before, {"a.py": "", "b.py": other}) == []
    assert gone(before, {"a.py": "", "b.py": other}) == [
        ("a.py", "_Row", 1),
        ("a.py", "_Row.rank", 4),
        ("a.py", "LIMIT", 6),
    ]
    same = "x = 1\n\n\nclass _Row:\n    rank: int\n\n\nLIMIT = 3\n"
    assert compare(before, {"a.py": "", "b.py": same}) == [
        ("docstring-removed", "b.py", "_Row", 4),
        ("docstring-removed", "b.py", "_Row.rank", 5),
        ("docstring-removed", "b.py", "LIMIT", 8),
    ]
    assert compare({"x.py": SCORER}, {"x.py": "", "_y.py": SCORER}) == []


def test_a_documented_namesake_does_not_take_the_pair_of_the_definition_that_moved() -> None:
    row = (
        'class _Row:\n    """One stored hit with its rank, kept until rebuilt."""\n\n'
        "    rank: int = 1\n"
    )
    after = {
        "a.py": "",
        "_b.py": "class _Row:\n    rank: int = 1\n",
        "_c.py": 'class Row:\n    """Stub."""\n',
    }
    assert compare({"a.py": row}, after) == [("docstring-removed", "_b.py", "_Row", 1)]
    run = (
        "class A:\n    def run(self, hits):\n"
        '        """Order the hits, ties in input order."""\n        return sorted(hits)\n'
    )
    after = {
        "a.py": "",
        "_b.py": "class A:\n    def run(self, hits):\n        return sorted(hits)\n",
        "_c.py": 'class A:\n    def run(self):\n        """Run."""\n        return 1\n',
    }
    assert compare({"a.py": run}, after) == [("docstring-removed", "_b.py", "A.run", 2)]


@pytest.mark.parametrize(
    ("moved", "expected"),
    [
        (
            (
                'class AccountSummary(Dto):\n    """An account as lists show it."""\n\n'
                '    id: int\n    """Account ID."""\n\n    owner: Dto\n    """Owner."""\n'
            ),
            [],
        ),
        (
            'class AccountSummary(Dto):\n    id: int\n    """Account ID."""\n\n    owner: Dto\n',
            [
                ("docstring-removed", "dtos/_accounts.py", "AccountSummary", 4),
                ("docstring-removed", "dtos/_accounts.py", "AccountSummary.owner", 8),
            ],
        ),
        (
            'class AccountSummary(Dto):\n    """An account."""\n\n    id: str\n    owner: Dto\n',
            [
                ("docstring-shortened", "dtos/_accounts.py", "AccountSummary", 4),
                ("docstring-removed", "dtos/_accounts.py", "AccountSummary.owner", 8),
            ],
        ),
    ],
)
def test_a_class_moved_under_a_base_that_had_to_become_public_is_followed(moved, expected) -> None:
    old = (
        'class _Dto:\n    """Base."""\n\n    frozen = True\n\n\n'
        'class AccountSummary(_Dto):\n    """An account as lists show it."""\n\n'
        '    id: int\n    """Account ID."""\n\n    owner: _Dto\n    """Owner."""\n'
    )
    after = {
        "dtos/__init__.py": "",
        "dtos/_base.py": 'class Dto:\n    """Base."""\n\n    frozen = True\n',
        "dtos/_accounts.py": "from exactdocs.identity.dtos._base import Dto\n\n\n" + moved,
    }
    assert compare({"dtos.py": old}, after) == expected
    rows = [("dtos/__init__.py", "AccountSummary.id", 10)] if "id: str" in moved else []
    assert gone({"dtos.py": old}, after) == rows
    query = 'class _Query(_Dto):\n    """One page."""\n\n    limit: int\n    """Rows."""\n'
    public = query.replace("_Query", "Query").replace("_Dto", "Dto")
    split = {"dtos/__init__.py": "", "dtos/_query.py": public}
    assert (
        lost_docstrings(
            [parse(PurePosixPath("dtos.py"), query)],
            [parse(PurePosixPath(path), text) for path, text in split.items()],
            {},
        )
        == []
    )
    split["dtos/_query.py"] = public.replace('    """Rows."""\n', "")
    assert compare({"dtos.py": query}, split) == [
        ("docstring-removed", "dtos/_query.py", "Query.limit", 4)
    ]


@pytest.mark.parametrize(
    ("before", "symbol", "line"),
    [
        ('type Place = tuple[str, int]\n"""File and line."""\n', "Place", 1),
        (
            'import sys\nif sys.platform == "win32":\n    SEP = ";"\n    """Separator."""\n',
            "SEP",
            3,
        ),
        ('try:\n    import x\nexcept ImportError:\n    FAST = False\n    """No x."""\n', "FAST", 4),
        ('class A:\n    if True:\n        size: int\n        """Bytes."""\n', "A.size", 3),
        ('LOW, HIGH = 1, 2\n"""Bounds."""\n', "HIGH", 1),
    ],
)
def test_a_type_alias_and_a_constant_inside_a_block_are_tracked(before, symbol, line) -> None:
    after = "\n".join(row for row in before.splitlines() if '"""' not in row) + "\n"
    assert ("docstring-removed", "x.py", symbol, line) in compare({"x.py": before}, {"x.py": after})


def test_a_renamed_class_that_keeps_its_body_is_followed_and_its_fields_are_shown() -> None:
    after = (
        "class _Ranker:\n    weight: int = 1\n\n"
        "    def run(self, hits):\n        return sorted(hits)\n"
    )
    assert compare({"x.py": SCORER}, {"x.py": after}) == [
        ("docstring-removed", "x.py", "_Ranker", 1),
        ("docstring-removed", "x.py", "_Ranker.run", 4),
    ]
    assert gone({"x.py": SCORER}, {"x.py": after}) == [("x.py", "_Scorer.weight", 4)]
    based = {"x.py": SCORER.replace("_Scorer:", "_Scorer(Base):")}
    other = {"x.py": after.replace("_Ranker:", "_Ranker(Other):")}
    assert compare(based, other) == [("docstring-removed", "x.py", "_Ranker.run", 4)]
    field = SCORER.replace('of the rank."""', 'of the rank.\n\n    Recency counts half.\n    """')
    (found,) = lost_docstrings(
        [parse(PurePosixPath("x.py"), field)], [parse(PurePosixPath("x.py"), SCORER)], {}
    )
    assert found.message.splitlines()[1:] == ["-", "-Recency counts half."]


def test_text_that_left_with_a_renamed_and_edited_definition_is_shown_and_passes() -> None:
    fuse = (
        'def _fuse(a, b):\n    """Fuse two rankings.\n\n'
        '    The weights are convex.\n    """\n    return a + b\n'
    )
    limit = 'LIMIT = 3\n"""Roles resolved per call, because the provider throttles at four."""\n'
    before = {"x.py": fuse + limit}
    after = {"x.py": "def _fuse2(a, b):\n    return b + a\nMAX_ROLES = 3\n"}
    assert compare(before, after) == []
    found = lost_docstrings(
        [parse(PurePosixPath("x.py"), before["x.py"])],
        [parse(PurePosixPath("x.py"), after["x.py"])],
        {},
    )
    assert [(item.rule, item.symbol, item.line) for item in found] == [
        ("docstring-gone", "_fuse", 1),
        ("docstring-gone", "LIMIT", 7),
    ]
    assert found[0].message.splitlines() == [
        "`_fuse` is gone with its text:",
        "-Fuse two rankings.",
        "-",
        "-The weights are convex.",
    ]
    assert gone({"x.py": '"""Module."""\n'}, {}) == [("x.py", "module", 1)]
    assert gone({"x.py": "def f(): ...\nX = 1\n"}, {}) == []


def test_filler_of_the_same_length_passes_unseen() -> None:
    """A documented limit: word count is the whole measure."""
    before = 'def f():\n    """Return the model a library may use, nothing when AI is off."""\n'
    after = 'def f():\n    """Do do do do do do do do do do do do do."""\n'
    assert (
        lost_docstrings(
            [parse(PurePosixPath("x.py"), before)], [parse(PurePosixPath("x.py"), after)], {}
        )
        == []
    )


def test_the_package_initializer_keeps_the_module_docstring_whatever_git_pairs() -> None:
    before = {"models.py": '"""Retrieval models: scoring and packing."""\n\n' + SCORER}
    after = {
        "models/__init__.py": '"""Retrieval models: scoring and packing."""\n',
        "models/_scoring.py": '"""Scoring."""\n\n' + SCORER,
    }
    renamed = {"models.py": "models/_scoring.py"}
    assert compare(before, after, renamed) == []
    after["models/__init__.py"] = "import os\n"
    assert compare(before, after, renamed) == [
        ("docstring-removed", "models/__init__.py", "module", 1)
    ]
    after["models/_scoring.py"] = SCORER.replace(
        "        Ties keep their input order.\n", ""
    ).replace("sorted(hits)", "sorted(hits, reverse=True)")
    assert compare(before, after, renamed)[1:] == [
        ("docstring-shortened", "models/_scoring.py", "_Scorer.run", 7)
    ]
    after["models/_scoring.py"] = SCORER.replace(
        '        """Order the hits.\n\n        Ties keep their input order.\n        """\n', ""
    ).replace("sorted(hits)", "sorted(hits, reverse=True)")
    assert compare(before, after, renamed)[1:] == [
        ("docstring-removed", "models/_scoring.py", "_Scorer.run", 7)
    ]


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


def test_github_shows_lost_text_on_the_file_and_in_the_summary_of_a_green_job(
    repo, capsys, monkeypatch, tmp_path
) -> None:
    root, _ = repo
    observed(root, size())
    documented = PROVIDERS.replace("Bind one role.", "Bind 100% of one role.")
    source(root, "providers.py", documented)
    source(root, "notes.md", "not python (")
    base = commit(root, "documented")
    summary = tmp_path / "summary.md"
    summary.write_text("earlier\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    source(root, "notes.md", "still not python (")
    verify(root, base)
    assert summary.read_text(encoding="utf-8") == "earlier\n"
    assert "::" not in capsys.readouterr().out
    edited = documented.replace(AI_OFF, "").replace("def bind(role):", "def bound(role, n=1):")
    source(root, "providers.py", edited.replace("role, LIMIT", "role"))
    verify(root, base)
    out = capsys.readouterr().out
    place = f"file={CATALOG}providers.py,line="
    assert f"::warning {place}13::`AiProviders.model_for` lost text:%0A-%0A-A library" in out
    assert f"::warning {place}21::`bind` is gone with its text:%0A-Bind 100%25 of one role." in out
    text = summary.read_text(encoding="utf-8")
    assert text.startswith("earlier\n### Docstrings that lost text\n\n")
    assert (
        f"`{CATALOG}providers.py:13`\n\n```diff\n`AiProviders.model_for` lost text:\n-\n-A" in text
    )
    assert "`bind` is gone with its text:\n-Bind 100% of one role.\n```" in text
    source(root, "providers.py", documented.replace('    """Bind 100% of one role."""\n', ""))
    summary.unlink()
    with pytest.raises(ValueError, match="1 docstrings removed"):
        verify(root, base)
    assert f"::error {place}21::docstring-removed\n" in capsys.readouterr().out
    assert not summary.exists()
    monkeypatch.delenv("GITHUB_STEP_SUMMARY")
    source(root, "providers.py", edited)
    verify(root, base)
    assert "::" not in capsys.readouterr().out


def test_docstring_findings_are_printed_even_when_the_ledger_check_fails(repo, capsys) -> None:
    root, _ = repo
    observed(root, size())
    source(root, "providers.py", PROVIDERS)
    base = commit(root, "documented")
    source(root, "providers.py", PROVIDERS.replace(AI_OFF, ""))
    observed(root, size(lines=321))
    with pytest.raises(ValueError, match="module-size"):
        verify(root, base)
    assert "docstring-shortened: `AiProviders.model_for` lost text:" in capsys.readouterr().out
    source(root, "providers.py", PROVIDERS.replace('    """Bind one role."""\n', ""))
    with pytest.raises(ValueError, match="module-size"):
        verify(root, base)
    assert "providers.py:21: docstring-removed: bind" in capsys.readouterr().out
    observed(root, size())
    with pytest.raises(ValueError, match="Missing base revision"):
        verify(root, " ")
