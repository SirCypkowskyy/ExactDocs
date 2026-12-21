"""An articles list is sorted by a field of ``ARTICLE_SORT_FIELDS``, typed as such (#916)."""

from typing import get_args

import pytest

from exactdocs.catalog.constants import ARTICLE_SORT_FIELDS, ArticleSortField
from exactdocs.catalog.use_cases._articles._sort_values import article_sort_field
from exactdocs_kernel import InvalidSortError, Sort, parse_sort


def test_the_sort_fields_are_the_values_of_their_type() -> None:
    assert get_args(ArticleSortField.__value__) == ARTICLE_SORT_FIELDS


@pytest.mark.parametrize("spec", ["path", "-title", "size"])
def test_a_parsed_article_sort_names_its_field(spec: str) -> None:
    sort = parse_sort(spec, allowed=ARTICLE_SORT_FIELDS, default="path")

    assert article_sort_field(sort) == spec.removeprefix("-")


def test_a_field_outside_the_list_is_refused() -> None:
    with pytest.raises(InvalidSortError, match="cannot sort by 'tags'"):
        article_sort_field(Sort(field="tags"))
