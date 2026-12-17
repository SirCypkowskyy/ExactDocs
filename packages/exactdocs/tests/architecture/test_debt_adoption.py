"""A reviewed list stays what was reviewed once a base holds it, unless the base had the row."""

import pytest

import check_debt
from archcheck.constants import ADOPTABLE_RULES, ADOPTED, CHECKER
from check_debt import verify
from debt_repo import CATALOG, commit, lines, observed, record, row, size

WIRE = f"{CATALOG}a.py\tbuilder-origins\twire\t1\n"
FRESH = f"{CATALOG}a.py\tbuilder-origins\tfresh\t9\n"


@pytest.fixture
def listed(repo):
    """The origins list with one paid row, committed as the base."""
    root, _ = repo
    (root / ADOPTED).mkdir()
    file = root / ADOPTED / "builder-origins.tsv"
    file.write_text(WIRE, encoding="utf-8")
    observed(root, size())
    return root, file, commit(root, "the list is in the base and everything is paid")


def test_a_list_cannot_be_deleted_and_brought_back_with_new_rows(listed, monkeypatch):
    root, file, base = listed
    file.unlink()
    with pytest.raises(ValueError, match="remove builder-origins from ADOPTABLE_RULES"):
        verify(root, base)
    monkeypatch.setattr(check_debt, "ADOPTABLE_RULES", ADOPTABLE_RULES - {"builder-origins"})
    verify(root, base)
    base = commit(root, "the list and its rule's name are gone")
    file.write_text(FRESH, encoding="utf-8")
    record(root, FRESH + row())
    observed(root, dict(size(), rule="builder-origins", symbol="fresh", value=24), size())
    with pytest.raises(ValueError, match="already enforces"):
        verify(root, base)


@pytest.mark.parametrize(
    ("rows", "error"),
    [
        (WIRE.replace("\t1\n", "\t60\n"), "raises"),
        (FRESH + WIRE, "raises"),
        (row(), "lists only builder-origins rows"),
        (WIRE, ""),
        ("", ""),
    ],
)
def test_a_list_in_the_base_can_only_shrink(listed, rows: str, error: str):
    root, file, base = listed
    file.write_text(rows, encoding="utf-8")
    if not error:
        verify(root, base)
        return
    with pytest.raises(ValueError, match=error):
        verify(root, base)


RULE = CHECKER.with_name("archcheck") / "rule.py"
LONE = f"{CATALOG}x.py\tsingle-importer\tf\t1\n"


@pytest.fixture
def hidden(repo):
    """The base tree has a 330-line ``b.py`` and a function with one importer, neither recorded."""
    root, _ = repo
    (root / RULE).parent.mkdir(parents=True)
    (root / RULE).write_text("BLIND = True\n", encoding="utf-8")
    (root / CATALOG / "b.py").write_text(lines(330), encoding="utf-8")
    (root / CATALOG / "x.py").write_text("def f(): ...\n", encoding="utf-8")
    (root / CATALOG / "y.py").write_text(
        "from exactdocs.catalog.x import f\nf()\n", encoding="utf-8"
    )
    (root / ADOPTED).mkdir()
    (root / ADOPTED / "single-importer.tsv").write_text("", encoding="utf-8")
    record(root, row() + f"{CATALOG}y.py\tsingle-importer\tg\t1\n")
    return root, commit(root, "the base checker misses b.py and f")


def test_a_changed_checker_counts_what_it_finds_in_the_base_tree_as_base_debt(hidden, capsys):
    root, base = hidden
    lone = dict(size("x.py", 301), rule="single-importer", symbol="f", value=1)
    record(root, row() + row("b.py", 30) + LONE)
    (root / ADOPTED / "single-importer.tsv").write_text(LONE, encoding="utf-8")
    observed(root, size(), size("b.py", 330), lone)
    with pytest.raises(ValueError, match="raises"):
        verify(root, base)
    (root / RULE).write_text("BLIND = False\n", encoding="utf-8")
    verify(root, base)
    assert "finds 2 rows in the base tree" in capsys.readouterr().out
    (root / CATALOG / "b.py").write_text(lines(340), encoding="utf-8")
    record(root, row() + row("b.py", 40) + LONE)
    observed(root, size(), size("b.py", 340), lone)
    with pytest.raises(ValueError, match="debt grew"):
        verify(root, base)


def test_an_unchanged_checker_measures_nothing_in_the_base_tree(hidden):
    root, base = hidden
    record(root, row() + row("b.py", 30))
    observed(root, size(), size("b.py", 330))
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)
