"""Fixtures for the builder-tuple rule: what counts as a positional result and what does not."""

import pytest

from test_source_policy import findings


def tuples(code: str, path: str = "bootstrap/_wire.py", **others: str) -> list[tuple[str, int]]:
    hits = findings(code, path, **others)
    return [(r.symbol, r.line) for r in hits if r.rule == "builder-tuple"]


def test_positional_keys_are_reported_in_the_builder_that_returns_them() -> None:
    code = """class Keys:
    @classmethod
    def build(cls):
        def pair(hyde, agent):
            return hyde, agent
        return pair(b'h', b'a')
"""
    assert [(r.rule, r.symbol, r.line) for r in findings(code, "bootstrap/secrets/ai_keys.py")] == [
        ("builder-tuple", "Keys.build.pair", 5)
    ]


@pytest.mark.parametrize(
    "signature",
    [
        "tuple[bytes, bytes]",
        "tuple[bytes, bytes] | None",
        "Keys",
        "External",
        "Pair[bytes, bytes]",
        "Maybe[Keys]",
        "Annotated[tuple[bytes, bytes], 'keys']",
        "Awaitable[Keys]",
        "Coroutine[None, None, tuple[bytes, bytes]]",
        "Guarded",
    ],
)
def test_a_delegating_builder_cannot_hide_a_positional_result(signature: str) -> None:
    code = f"""from collections.abc import Awaitable, Coroutine
from typing import TYPE_CHECKING, Annotated, Optional as Maybe, Tuple as Pair
from .values import Keys as External
type Keys = tuple[bytes, bytes]
if TYPE_CHECKING:
    Guarded = tuple[bytes, bytes]
def wire() -> {signature}:
    return derive()
"""
    values = {"bootstrap/values.py": "Keys = tuple[int, str]"}
    assert tuples(code, **values) == [("wire", 7)]


def test_two_keys_of_one_type_are_positional_under_a_variadic_annotation() -> None:
    code = """def keys(hyde: bytes, agent: bytes) -> tuple[bytes, ...]:
    return hyde, agent
def forwarded() -> tuple[bytes, ...]:
    return derive()
def extended(base, last) -> tuple[bytes, ...]:
    return (*base, last)
def optional() -> tuple[str, ...] | None:
    return ()
"""
    assert tuples(code) == [("keys", 2)]


@pytest.mark.parametrize(
    "signature", ["Sequence[str]", "Iterable[str]", "abc.Collection[str]", "Sequence[str] | None"]
)
def test_a_tuple_display_under_an_abstract_collection_is_a_collection(signature: str) -> None:
    code = f"""from collections import abc
from collections.abc import Iterable
from typing import Sequence
def names() -> {signature}:
    return 'a', 'b'
"""
    assert not tuples(code)


def test_nested_tuples_and_other_layers_are_not_positional_results() -> None:
    code = """def lookup() -> list[tuple[str, bytes]]:
    return [('x', b'y')]
def wire():
    return Result(fields=(one, two))
"""
    assert not findings(code, "bootstrap/_wire.py")
    assert not findings("def pair(): return a, b", "catalog/use_cases.py")


def test_literal_bindings_and_conditional_returns_are_counted_once_per_site() -> None:
    code = """def wire(flag) -> tuple[bytes, bytes] | None:
    pair = first, second
    if flag:
        return pair
    return (third, fourth) if enabled else None
"""
    assert tuples(code, "catalog/module.py") == [("wire", 4), ("wire", 5)]


def test_a_return_reads_the_bindings_above_it_in_source_order() -> None:
    code = """def either(flip):
    if flip:
        pair = a, b
    else:
        pair = b, a
    return pair
def later(pair, flag):
    if flag:
        return pair
    pair = a, b
    return use(pair)
"""
    assert tuples(code) == [("either", 6)]


@pytest.mark.parametrize(
    ("result", "found"),
    [
        ("cached or (a, b)", True),
        ("(pair := (a, b))", True),
        ("tuple((a, b))", True),
        ("tuple([a, b])", True),
        # The known limits in the rule's docstring.
        ("[a, b]", False),
        ("tuple(key for key in keys)", False),
        ("(*keys, a)", False),
    ],
)
def test_spellings_of_a_returned_pair(result: str, found: bool) -> None:
    assert tuples(f"def wire(a, b):\n    return {result}") == [("wire", 2)] * found


def test_recursive_type_aliases_terminate_and_keep_the_tuple_variant() -> None:
    code = """from typing import Union
type Tree = Union[Tree, tuple[str, str]]
def wire() -> "Tree": ...
"""
    hits = findings(code, "bootstrap/_wire.py")
    assert [(r.rule, r.line) for r in hits] == [("builder-tuple", 3)]


def test_a_result_its_caller_dictates_is_exempt_by_name() -> None:
    code = """class LibsqlDialect:
    def create_connect_args(self, url):
        return [], {'url': url}
    def other(self, url):
        return [], {'url': url}
"""
    assert tuples(code, "bootstrap/storage/libsql.py") == [("LibsqlDialect.other", 5)]
    assert len(tuples(code, "bootstrap/_wire.py")) == 2
    errors = "def call_errors() -> tuple[type[Exception], ...]:\n    return KeyError, OSError"
    assert not tuples(errors, "bootstrap/ai/models_sdk.py")
    assert tuples(errors, "bootstrap/_wire.py") == [("call_errors", 2)]
