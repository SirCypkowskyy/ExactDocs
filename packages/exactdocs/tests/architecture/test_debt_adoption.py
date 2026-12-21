"""A reviewed list stays what was reviewed once a base holds it."""

import pytest

import check_debt
from archcheck.constants import ADOPTABLE_RULES, ADOPTED, WEB_ADOPTABLE_RULES, WEB_ADOPTED
from check_debt import verify
from debt_repo import CATALOG, commit, observed, record, row, size

WIRE = f"{CATALOG}a.py\tbuilder-origins\twire\t1\n"
FRESH = f"{CATALOG}a.py\tbuilder-origins\tfresh\t9\n"
UI = "web/src/shared/ui"
WIDE_UI = f"{UI}\tpackage-width\tmodules\t3\n"
WIDE_PACKAGE = f"{CATALOG}__init__.py\tpackage-width\tmodules\t1\n"


def wide(path=UI, value=12):
    """A directory with ``value`` modules side by side, three over the limit by default."""
    return {"path": path, "rule": "package-width", "symbol": "modules", "value": value, "line": 1}


@pytest.fixture
def python_wide(repo):
    """A base whose ledger records the rule for Python only."""
    root, _ = repo
    record(root, WIDE_PACKAGE + row())
    observed(root, wide(f"{CATALOG}__init__.py", 10), size())
    return root, commit(root, "python enforces package width")


def web_wide(root, excess=3):
    """Record and observe the wide web directory beside the base's Python rows."""
    record(root, WIDE_PACKAGE + row(), web=WIDE_UI.replace("\t3\n", f"\t{excess}\n"))
    observed(root, wide(f"{CATALOG}__init__.py", 10), size(), web=[wide(value=9 + excess)])


@pytest.fixture
def listed(repo, monkeypatch):
    """The origins list with one paid row, committed as the base, while the rule may have one."""
    monkeypatch.setattr(check_debt, "ADOPTABLE_RULES", ADOPTABLE_RULES | {"builder-origins"})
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


def test_the_web_adopts_a_rule_python_enforces_through_its_own_list(python_wide):
    root, base = python_wide
    web_wide(root)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)
    (root / ADOPTED).mkdir()
    (root / ADOPTED / "package-width.tsv").write_text(WIDE_UI, encoding="utf-8")
    with pytest.raises(ValueError, match="already enforces"):
        verify(root, base)
    (root / ADOPTED / "package-width.tsv").unlink()
    (root / WEB_ADOPTED).mkdir()
    listed = root / WEB_ADOPTED / "package-width.tsv"
    listed.write_text(WIDE_PACKAGE, encoding="utf-8")
    with pytest.raises(ValueError, match="lists only web/package-width rows"):
        verify(root, base)
    listed.write_text(WIDE_UI, encoding="utf-8")
    verify(root, base)


def test_a_web_list_in_the_base_can_only_shrink(python_wide):
    root, _ = python_wide
    web_wide(root)
    (root / WEB_ADOPTED).mkdir(parents=True)
    listed = root / WEB_ADOPTED / "package-width.tsv"
    listed.write_text(WIDE_UI, encoding="utf-8")
    base = commit(root, "the web list is in the base")
    web_wide(root, 4)
    with pytest.raises(ValueError, match="debt grew"):
        verify(root, base)
    listed.write_text(WIDE_UI.replace("\t3\n", "\t4\n"), encoding="utf-8")
    with pytest.raises(ValueError, match="raises"):
        verify(root, base)
    web_wide(root, 2)
    listed.write_text(WIDE_UI.replace("\t3\n", "\t2\n"), encoding="utf-8")
    verify(root, base)


def test_a_web_list_cannot_come_back_once_the_base_records_web_rows(python_wide, monkeypatch):
    root, _ = python_wide
    web_wide(root)
    (root / WEB_ADOPTED).mkdir(parents=True)
    listed = root / WEB_ADOPTED / "package-width.tsv"
    listed.write_text(WIDE_UI, encoding="utf-8")
    base = commit(root, "the web list is in the base")
    listed.unlink()
    with pytest.raises(ValueError, match="remove package-width from WEB_ADOPTABLE_RULES"):
        verify(root, base)
    monkeypatch.setattr(check_debt, "WEB_ADOPTABLE_RULES", WEB_ADOPTABLE_RULES - {"package-width"})
    verify(root, base)
    base = commit(root, "the web list and its rule's name are gone")
    monkeypatch.setattr(check_debt, "WEB_ADOPTABLE_RULES", WEB_ADOPTABLE_RULES)
    web_wide(root, 4)
    listed.write_text(WIDE_UI.replace("\t3\n", "\t4\n"), encoding="utf-8")
    with pytest.raises(ValueError, match="already enforces"):
        verify(root, base)


def test_the_web_width_limit_is_pinned(repo, monkeypatch):
    root, base = repo
    observed(root, size())
    verify(root, base)
    monkeypatch.setattr(check_debt, "web_limits", lambda: {"MAX_MODULES": 12})
    with pytest.raises(ValueError, match="'package-width'>: 9"):
        verify(root, base)
