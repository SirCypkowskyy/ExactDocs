"""#695: what a quoted phrase is, and when a section holds it (the in-memory and filter rule)."""

import pytest

from exactdocs.retrieval.models import holds_phrases, phrase_words, quoted_phrases, search_terms


@pytest.mark.parametrize(
    ("query", "phrases"),
    [
        ('"too large"', ("too large",)),
        ('import "too large"', ("too large",)),
        ('"too large" and "out of memory"', ("too large", "out of memory")),
        ('"too large" "too large"', ("too large",)),
        ('"Too   LARGE"', ("Too   LARGE",)),
        ("too large", ()),
        ('"too large', ()),  # never closed: a plain character
        ('"too large" "out of', ("too large",)),
        ('"repository_too_large"', ()),  # one word: the word itself, as unquoted
        ('"retryPolicy"', ()),
        ('""', ()),
        ('" , "', ()),
        ('"-- --"', ()),  # no letter or digit: no word
    ],
)
def test_a_phrase_is_two_words_or_more_between_a_pair_of_quotes(
    query: str, phrases: tuple[str, ...]
) -> None:
    assert quoted_phrases(query) == phrases


@pytest.mark.parametrize(
    "query",
    ["too large", '"too large"', 'import "too large"', '"retryPolicy"', '"too large'],
)
def test_quotes_never_change_the_terms_a_query_is_ranked_by(query: str) -> None:
    assert search_terms(query) == search_terms(query.replace('"', " "))


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("Too  LARGE", ("too", "large")),
        ("the archive is too large.", ("the", "archive", "is", "too", "large")),
        ("set retry_policy first", ("set", "retry_policy", "first")),
        ("see .env -- then", ("see", "env", "then")),
        ("Straße", ("strasse",)),
    ],
)
def test_phrase_words_are_whole_words_casefolded(text: str, words: tuple[str, ...]) -> None:
    assert phrase_words(text) == words


TEXT = "the file is too large to import"


@pytest.mark.parametrize(
    ("phrases", "held"),
    [
        (("too large",), True),
        (("Too   Large",), True),
        (("large too",), False),
        (("too import",), False),
        (("too large", "to import"), True),
        (("too large", "is skipped"), False),
        ((), True),
    ],
)
def test_a_section_holds_a_phrase_when_its_words_are_consecutive(
    phrases: tuple[str, ...], held: bool
) -> None:
    assert holds_phrases(["Guide", "Imports"], TEXT, phrases) is held


def test_a_phrase_is_matched_in_a_heading_too() -> None:
    assert holds_phrases(["Guide", "Too large files"], "Split them.", ["too large"])
    assert holds_phrases(["Limits", "Files", "Split"], "Do it.", ["limits files"])  # the path


def test_a_phrase_never_spans_the_heading_and_the_text() -> None:
    assert not holds_phrases(["Guide", "Too"], "large files are split.", ["too large"])


def test_the_parts_of_an_identifier_are_not_words_next_to_each_other() -> None:
    assert not holds_phrases(["Guide"], "set retry_policy first", ["policy first"])
    assert holds_phrases(["Guide"], "set retry_policy first", ["retry_policy first"])
