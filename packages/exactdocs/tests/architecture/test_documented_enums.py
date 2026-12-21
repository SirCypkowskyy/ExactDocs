"""Fixtures for the documented-enum rule: which descriptions list a closed set of values."""

import pytest

from archcheck import read_sources
from archcheck.closed_sets import (
    candidates,
    exception_key,
    listed_values,
    text_aliases,
    text_tuples,
)
from archcheck.constants import DOCUMENTED_ENUM_EXCEPTIONS
from test_source_policy import findings


def enums(code: str, path: str = "ingestion/dtos.py", **others: str) -> list[str]:
    return [r.symbol for r in findings(code, path, **others) if r.rule == "documented-enum"]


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


def test_an_exception_names_its_module_and_covers_no_namesake() -> None:
    code = '''def remove(target: str):
    """Remove it.

    Args:
        target: ``/owner/repo`` or ``/owner/repo/ref``.
    """
'''
    assert "bootstrap/cli/library/_catalog:remove.target" in DOCUMENTED_ENUM_EXCEPTIONS
    assert not enums(code, "bootstrap/cli/library/_catalog.py")
    assert enums(code, "bootstrap/cleanup.py") == ["remove.target"]


def test_every_exception_still_matches_one_finding_in_the_source() -> None:
    modules = read_sources(exclude=frozenset())
    aliases, tuples = text_aliases(modules), text_tuples(modules)
    found = [
        exception_key(module, symbol)
        for module in modules
        for _, symbol, text in candidates(module, aliases, tuples)
        if listed_values(text)
    ]
    assert {key: found.count(key) for key in DOCUMENTED_ENUM_EXCEPTIONS} == dict.fromkeys(
        DOCUMENTED_ENUM_EXCEPTIONS, 1
    )


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("`import` / `refresh` / `push`.", ["import", "refresh", "push"]),
        ("`a`|`b`", ["a", "b"]),
        ("`ro` or `rw`, or None.", ["ro", "rw"]),
        ("`ro` or `rw` or nothing.", ["ro", "rw"]),
        ("`ro` or `rw`, or unset.", ["ro", "rw"]),
        ("`ro` or `rw`, or absent.", ["ro", "rw"]),
        ("`ro` or `rw`, or the default.", ["ro", "rw"]),
        ("`ro` OR `rw`.", ["ro", "rw"]),
        ("A `branch` or `tag`.", ["branch", "tag"]),
        ("The `asc` or `desc` order.", ["asc", "desc"]),
        ("Looks like `ro` or `rw`.", ["ro", "rw"]),
        ("Allowed values: `import`, `refresh`, `push`.", ["import", "refresh", "push"]),
        ("One of the following: `import`, `refresh`.", ["import", "refresh"]),
        ("Only jobs of one of these kinds (`import`, `embed`, ...).", ["import", "embed"]),
        ("`bm25` (the default (fast)), `vector` or `hybrid`.", ["bm25", "vector", "hybrid"]),
    ],
)
def test_a_reworded_list_is_still_a_closed_set(text: str, values: list[str]) -> None:
    assert listed_values(text) == values


@pytest.mark.parametrize(
    "text",
    [
        "`import`, `refresh`, `push`.",
        "`import`, `refresh` and `push`.",
        "`any`: at least one tag; `all`: every tag.",
        'Either "import" or "push".',
    ],
)
def test_the_limits_the_parser_documents(text: str) -> None:
    assert listed_values(text) == []


FIELD = "from pydantic import BaseModel, Field\n"
JOB = 'class Job:\n    kind: Kind\n    """`import` or `push`."""\n'
CASES = {
    "a description held in a constant": FIELD
    + 'KIND = "`import` or `push`"\nclass Job(BaseModel):\n'
    "    kind: str = Field(description=KIND)\n",
    "a description built with +": FIELD
    + 'class Job(BaseModel):\n    kind: str = Field(description="`import` " + "or `push`")\n',
    "an f-string description": FIELD
    + 'class Job(BaseModel):\n    kind: str = Field(description=f"`import` or `push`")\n',
    "Query(description=...)": "from typing import Annotated\nfrom fastapi import Query\n"
    'def run(kind: Annotated[str, Query(description="`import` or `push`")]) -> None:\n'
    '    """Run."""\n',
    "Parameter(help=...)": "from typing import Annotated\nfrom cyclopts import Parameter\n"
    'def run(kind: Annotated[str, Parameter(help="`import` or `push`")]) -> None:\n'
    '    """Run."""\n',
    "Field as a parameter default": "from pydantic import Field\n"
    'def run(kind: str = Field(description="`import` or `push`")) -> None:\n    """Run."""\n',
    "a field typed through an alias": 'type Kind = str\n"""A job kind."""\n' + JOB,
    "a field typed through a NewType": 'from typing import NewType\nKind = NewType("Kind", str)\n'
    + JOB,
    "a documented NewType": 'from typing import NewType\nKind = NewType("Kind", str)\n'
    '"""`import` or `push`."""\n',
    "an old-style alias": 'Kind = str\n"""`import` or `push`."""\n',
    "an Iterable of str": "from collections.abc import Iterable\n"
    'class Job:\n    kinds: Iterable[str]\n    """`import` or `push`."""\n',
    "a returned str": 'def kind() -> str:\n    """Kind.\n\n    Returns:\n'
    '        `import` or `push`.\n    """\n',
    "a str property": "class Job:\n    @property\n    def kind(self) -> str:\n"
    '        """`import` or `push`."""\n',
    "a yielded str": "from collections.abc import Iterator\n"
    'def kinds() -> Iterator[str]:\n    """Kinds.\n\n    Yields:\n'
    '        `import` or `push`.\n    """\n    yield "import"\n',
    "a ClassVar": "from typing import ClassVar\n"
    'class Job:\n    kind: ClassVar[str] = "import"\n    """`import` or `push`."""\n',
    "a Union": "from typing import Union\n"
    'class Job:\n    kind: Union[str, None]\n    """`import` or `push`."""\n',
    "a NotRequired key": "from typing import NotRequired, TypedDict\n"
    'class Job(TypedDict):\n    kind: NotRequired[str]\n    """`import` or `push`."""\n',
    "a Mapped column": "from sqlalchemy.orm import Mapped\n"
    'class Job:\n    kind: Mapped[str]\n    """`import` or `push`."""\n',
    "a NewType with two constants": "from typing import Final, NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'IMPORT: Final[Kind] = Kind("import")\n"""Imports."""\n'
    'PUSH: Final[Kind] = Kind("push")\n"""Pushes."""\n',
    "a type alias with two Final constants": "from typing import Final\n"
    'type Kind = str\n"""What a job does."""\n'
    'IMPORT: Final[Kind] = "import"\n"""Imports."""\nPUSH: Final[Kind] = "push"\n"""Pushes."""\n',
    "constants with a bare Final": "from typing import Final, NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'IMPORT: Final = Kind("import")\n"""Imports."""\nPUSH: Final = Kind("push")\n"""Pushes."""\n',
    "constants annotated with the alias": "from typing import NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'IMPORT: Kind = Kind("import")\n"""Imports."""\nPUSH: Kind = Kind("push")\n"""Pushes."""\n',
    "constants without an annotation": "from typing import NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'IMPORT = Kind("import")\nPUSH = Kind("push")\n',
    "constants inside a class": "from typing import Final, NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'class Kinds:\n    IMPORT: Final[Kind] = Kind("import")\n    """Imports."""\n'
    '    PUSH: Final[Kind] = Kind("push")\n    """Pushes."""\n',
    "ClassVar and bare Final constants in a class": "from typing import ClassVar, Final, NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'class Kinds:\n    IMPORT: ClassVar[Kind] = Kind("import")\n    """Imports."""\n'
    '    PUSH: Final = Kind("push")\n    """Pushes."""\n',
    "bare ClassVar constants in a class": "from typing import ClassVar, NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'class Kinds:\n    A: ClassVar = Kind("a")\n    """A."""\n    B: ClassVar = Kind("b")\n'
    '    """B."""\n',
    "constants whose values hold = and spaces": "from typing import Final, NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'A: Final[Kind] = Kind("a=b")\n"""One."""\nB: Final[Kind] = Kind("c d")\n"""Two."""\n',
    "an attribute set in __init__": "class Job:\n    def __init__(self) -> None:\n"
    '        """Make it."""\n        self.kind: str = "import"\n'
    '        """`import` or `push`."""\n',
    "Final[str] on a class": "from typing import Final\n"
    'class Job:\n    kind: Final[str] = "import"\n    """`import` or `push`."""\n',
}
LIMITS = {
    "a NewType with one constant": "from typing import Final, NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'IMPORT: Final[Kind] = Kind("import")\n"""Imports."""\n',
    "a local variable": 'def run() -> None:\n    """Run."""\n    kind: str = "import"\n'
    '    """`import` or `push`."""\n',
    "dict keys": 'class Job:\n    counts: dict[str, int]\n    """By kind: `import` or `push`."""\n',
    "*args and **kwargs": "def run(*kinds: str, **modes: str) -> None:\n"
    '    """Run.\n\n    Args:\n        *kinds: `import` or `push`.\n'
    '        **modes: `a` or `b`.\n    """\n',
    "field defaults typed with an alias": "from pydantic import BaseModel, Field\n"
    'type Sort = str\n"""A sort."""\n'
    'class A(BaseModel):\n    sort: Sort = "name"\n    """The sort."""\n'
    'class B(BaseModel):\n    sort: Sort = Field("-created_at")\n    """The sort."""\n'
    'class C:\n    FIRST: Sort = "alice"\n    """First."""\n    SECOND: Sort = "bob"\n'
    '    """Second."""\n',
    "call defaults of optional and annotated fields": "from typing import Annotated, NewType\n"
    "from pydantic import BaseModel, Field\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'class A(BaseModel):\n    kind: Kind | None = Kind("import")\n    """The kind."""\n'
    'class B(BaseModel):\n    kind: Kind | None = Kind("push")\n    """The kind."""\n'
    'class C(BaseModel):\n    kind: Annotated[Kind, Field()] = Kind("import")\n'
    '    """The kind."""\n'
    'class D(BaseModel):\n    kind: Annotated[Kind, Field()] = Kind("push")\n'
    '    """The kind."""\n',
    "constants unpacked from a tuple or built by keyword": "from typing import NewType\n"
    'Kind = NewType("Kind", str)\n"""What a job does."""\n'
    'IMPORT, PUSH = Kind("import"), Kind("push")\n'
    'REFRESH = Kind(value="refresh")\n',
}


@pytest.mark.parametrize("code", CASES.values(), ids=CASES.keys())
def test_a_closed_set_documented_elsewhere_is_reported(code: str) -> None:
    assert enums(code)


@pytest.mark.parametrize("code", LIMITS.values(), ids=LIMITS.keys())
def test_the_places_the_rule_documents_as_not_read(code: str) -> None:
    assert not enums(code)


SORTS = (
    'from typing import Final\nBASE: Final = ("ref", "kind")\nSORTS: Final = (*BASE, "origin")\n'
)
QUERY = (
    "from pydantic import BaseModel, Field\n"
    "from exactdocs.catalog.constants import SORTS\n"
    "class Versions(BaseModel):\n"
    "    sort: str | None = Field(\n"
    "        default=None, description=f\"Sort by one of {', '.join(SORTS)}; prefix `-`.\"\n"
    "    )\n"
)


def test_a_description_that_joins_a_constant_of_another_module_lists_its_values() -> None:
    found = [
        r
        for r in findings(QUERY, "catalog/dtos.py", **{"catalog/constants.py": SORTS})
        if r.rule == "documented-enum"
    ]
    assert [r.symbol for r in found] == ["Versions.sort"]
    assert "documented as ref, kind, origin:" in found[0].message


@pytest.mark.parametrize(
    "constants",
    [
        pytest.param(SORTS + 'SORTS = ("a", "b")\n', id="a name bound two ways"),
        pytest.param('SORTS = sorted(("ref", "kind"))\n', id="a constant built by a call"),
        pytest.param('SORTS = {"ref", "kind"}\n', id="a set"),
        pytest.param('SORTS = ("ref",)\n', id="a single value"),
    ],
)
def test_the_joins_the_rule_documents_as_not_read(constants: str) -> None:
    assert not enums(QUERY, "catalog/dtos.py", **{"catalog/constants.py": constants})
