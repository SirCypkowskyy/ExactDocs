"""Fixtures for the documented-enum rule: which descriptions list a closed set of values."""

import pytest

from archcheck._documented_enums import listed_values
from archcheck.constants import DOCUMENTED_ENUM_EXCEPTIONS
from test_source_policy import findings


def enums(code: str, path: str = "ingestion/dtos.py") -> list[str]:
    return [r.symbol for r in findings(code, path) if r.rule == "documented-enum"]


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("What the job does: `import`, `refresh` or `push`.", ["import", "refresh", "push"]),
        ("Its state, ``active`` or ``superseded``.", ["active", "superseded"]),
        (
            "`bm25` (the default), `vector` or `hybrid`; needs a model.",
            ["bm25", "vector", "hybrid"],
        ),
        ("One of `asc`, `desc`.", ["asc", "desc"]),
        ("Either ``ro``, ``rw``", ["ro", "rw"]),
        ("``image/png``, ``image/webp`` or ``image/svg+xml``.", 3),
        ('The path (``/`` or ``""``).', ["/", '""']),
    ],
)
def test_a_list_of_alternatives_is_a_closed_set(text: str, values: list[str] | int) -> None:
    found = listed_values(text)
    assert found == values if isinstance(values, list) else len(found) == values


@pytest.mark.parametrize(
    "text",
    [
        "The caption; `alt` when the image has none.",
        "The job's ID. A job is `queued`, `running`, `failed`.",
        "A stable machine code, e.g. `missing` or `string_too_long`.",
        "Such as `AGENTS.md` or `CLAUDE.md`.",
        "The ``width`` or ``height`` attribute, if any.",
        "A `chunk_id`, `prev_chunk_id` or `next_chunk_id` from a search result.",
        "`admin` or `user`, or the group's name as stored.",
        "``/owner/repo@version`` or ``/owner/<repo>``.",
        "The name, without `refs/tags/` or `refs/heads/`.",
        "``postgresql://`` or ``postgresql+psycopg://``.",
        "`by=account` or `token`: the account ID.",
        "Use `a` and `b` together.",
    ],
)
def test_prose_that_mentions_values_is_not_a_closed_set(text: str) -> None:
    assert listed_values(text) == []


def test_fields_and_parameters_are_read_from_every_place_that_documents_them() -> None:
    code = '''from typing import Annotated
from pydantic import BaseModel, Field
class Job(BaseModel):
    kind: str
    """`import` or `push`."""
    state: str | None = Field(default=None, description="`queued` or `done`")
    tags: Annotated[list[str], Field(description="Each `a` or `b`.")]
    level: tuple[str, ...]
    """``low`` or ``high``."""
    count: int
    """`1` or `2`."""
    safe: Kind
    """`import` or `push`."""
    title: str
    """Shown as is."""
def run(kind: str, *, mode: str | None, depth: int, name: str) -> None:
    """Start it.

    Args:
        kind: What to run:
            `import` or `push`.
        mode: ``fast`` or ``full``; None for the default.
        depth: `1` or `2`.
        name: Shown as is.
    """
'''
    assert enums(code) == [
        "Job.kind",
        "Job.state",
        "Job.tags",
        "Job.level",
        "run.kind",
        "run.mode",
    ]


def test_a_reviewed_exception_is_keyed_by_domain_so_a_moved_module_keeps_it() -> None:
    code = '''def remove(target: str):
    """Remove it.

    Args:
        target: ``/owner/repo`` or ``/owner/repo/ref``.
    """
'''
    assert "bootstrap:remove.target" in DOCUMENTED_ENUM_EXCEPTIONS
    assert enums(code, "catalog/use_cases.py") == ["remove.target"]
    assert not enums(code, "bootstrap/cli_library.py")
    assert not enums(code, "bootstrap/cli/library.py")


def test_every_exception_gives_its_reason() -> None:
    assert all(len(reason) > 15 for reason in DOCUMENTED_ENUM_EXCEPTIONS.values())


def test_an_alias_of_str_is_read_from_its_docstring_or_the_comments_beside_it() -> None:
    code = '''from typing import TypeAlias
type Flavour = str
"""The engine: ``elasticsearch`` or ``opensearch``."""
# `asc` or `desc`
Order: TypeAlias = str
Level: TypeAlias = str  # `low` or `high`
type Name = str
"""Any name."""
type Count = int
"""`1` or `2`."""
type Json = dict[str, str]
"""`a` or `b`."""
'''
    assert enums(code, "retrieval/adapters/driven/elastic_index.py") == [
        "Flavour",
        "Order",
        "Level",
    ]
