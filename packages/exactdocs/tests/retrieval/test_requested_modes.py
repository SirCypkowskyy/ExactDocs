"""A mode named in a search or a setting: text the use case reads, with a schema of the modes."""

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from exactdocs.retrieval.dtos import (
    SearchAllQuery,
    SearchDocsQuery,
    SetAccountRetrievalCommand,
    SetLibraryRetrievalCommand,
)
from exactdocs.retrieval.models import RetrievalMode

REQUIRED: dict[type[BaseModel], dict[str, Any]] = {
    SearchDocsQuery: {"library": "/acme/widgets", "query": "retry"},
    SearchAllQuery: {"query": "retry"},
    SetLibraryRetrievalCommand: {"library": "/acme/widgets"},
    SetAccountRetrievalCommand: {"account": "a-1"},
}
"""What each model needs besides its mode."""

ACROSS = [RetrievalMode.BM25, RetrievalMode.VECTOR, RetrievalMode.HYBRID]
"""The modes a search across libraries can run."""


def _mode(model: type[BaseModel], mode: object) -> object:
    return model.model_validate({**REQUIRED[model], "mode": mode}).model_dump()["mode"]


@pytest.mark.parametrize("model", list(REQUIRED))
def test_a_mode_stays_the_text_that_was_sent(model: type[BaseModel]) -> None:
    # The use case reads the name in any letter case and answers an unknown one with the modes
    # that can run, so neither is refused here.
    assert [_mode(model, "BM25"), _mode(model, " Hybrid_HyDE "), _mode(model, "fastest")] == [
        "BM25",
        " Hybrid_HyDE ",
        "fastest",
    ]
    assert [_mode(model, None), _mode(model, "  ")] == [None, None]
    assert model.model_validate(REQUIRED[model]).model_dump()["mode"] is None


@pytest.mark.parametrize("model", list(REQUIRED))
@pytest.mark.parametrize(
    ("mode", "error", "message"),
    [
        ("x" * 300, "string_too_long", "String should have at most 256 characters"),
        (5, "string_type", "Input should be a valid string"),
    ],
)
def test_a_mode_that_is_no_short_text_fails_as_any_text_field_does(
    model: type[BaseModel], mode: object, error: str, message: str
) -> None:
    with pytest.raises(ValidationError) as refused:
        _mode(model, mode)

    assert [(e["loc"], e["type"], e["msg"]) for e in refused.value.errors()] == [
        (("mode",), error, message)
    ]


@pytest.mark.parametrize(
    ("model", "alias", "modes"),
    [
        (SearchDocsQuery, "RequestedMode", list(RetrievalMode)),
        (SetLibraryRetrievalCommand, "RequestedMode", list(RetrievalMode)),
        (SetAccountRetrievalCommand, "RequestedMode", list(RetrievalMode)),
        (SearchAllQuery, "RequestedSearchAllMode", ACROSS),
    ],
)
def test_the_schema_of_a_mode_lists_the_modes_it_can_name(
    model: type[BaseModel], alias: str, modes: list[RetrievalMode]
) -> None:
    schema = model.model_json_schema()
    listed = schema["$defs"][alias]

    assert (listed["type"], listed["maxLength"]) == ("string", 256)
    assert listed["enum"] == [mode.value for mode in modes]
    assert "any letter case" in listed["description"]
    assert {"$ref": f"#/$defs/{alias}"} in schema["properties"]["mode"]["anyOf"]
