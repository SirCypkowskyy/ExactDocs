"""The tag filter is written for each dialect of ``TagDialect``, and only for those (#916)."""

from typing import get_args

import pytest
from sqlalchemy.dialects import postgresql, sqlite

from exactdocs.catalog.adapters.driven.sqlite._tags import TagDialect, tag_condition, tag_dialect
from exactdocs.catalog.models import TagMatch, TagSelection


@pytest.mark.parametrize("dialect", [sqlite.dialect(), postgresql.dialect()])
def test_the_engines_the_catalog_runs_on_name_a_tag_dialect(dialect) -> None:
    assert tag_dialect(dialect.name) in get_args(TagDialect.__value__)


@pytest.mark.parametrize("dialect", get_args(TagDialect.__value__))
@pytest.mark.parametrize("match", list(TagMatch))
def test_each_tag_dialect_has_a_condition_for_each_match(dialect, match) -> None:
    selection = TagSelection(tags=frozenset({"api"}), match=match)

    condition = tag_condition(selection, dialect)

    assert "catalog_manifest_entries.tags" in str(condition)


def test_a_database_without_a_tag_filter_is_refused() -> None:
    with pytest.raises(ValueError, match="mysql"):
        tag_dialect("mysql")
