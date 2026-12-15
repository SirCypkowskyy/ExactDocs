import pytest

from exactdocs_kernel import Sort, parse_sort, sort_schema

FIELDS = ("created_at", "name")


@pytest.mark.parametrize("value", sort_schema(FIELDS)["enum"])
def test_every_value_the_sort_schema_lists_parses_back_to_itself(value: str) -> None:
    assert parse_sort(value, allowed=FIELDS, default="-created_at").spec == value


@pytest.mark.parametrize(
    ("raw", "parsed"),
    [(" name ", Sort(field="name")), ("", Sort(field="created_at", descending=True))],
)
def test_a_sort_is_trimmed_and_blank_means_the_default(raw: str, parsed: Sort) -> None:
    assert parse_sort(raw, allowed=FIELDS, default="-created_at") == parsed


def test_the_sort_schema_takes_the_callers_length_cap() -> None:
    assert sort_schema(FIELDS, max_length=64)["maxLength"] == 64
