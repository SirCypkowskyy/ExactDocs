"""A reviewed list stays what was reviewed once a base holds it."""

import pytest

import check_debt
from archcheck.constants import ADOPTABLE_RULES, ADOPTED
from check_debt import verify
from debt_repo import CATALOG, commit, observed, record, row, size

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
