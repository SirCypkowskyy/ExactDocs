"""A job step's error is stored pickled by DBOS and raised again when the job resumes (#704).

DBOS records the exception a step raised (``pickle``, its default serializer) and, when a
workflow is recovered, raises the unpickled copy in place of running the step again. Most domain
errors take what their message is made of (a limit, a path) and pass the message to
``Exception``, so unpickling them by calling the constructor with the message fails, or
builds another message. Every error of every domain, and of the kernel, must come back as the
same type with the same code, message and attributes.
"""

import dataclasses
import enum
import importlib
import inspect
import pickle  # ruff: ignore[suspicious-pickle-import]  # DBOS's serializer, on our own errors
import types
import typing
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

import exactdocs
import exactdocs_kernel.errors
from exactdocs.ingestion.errors import RepositoryTooLargeError, TreeTooLargeError
from exactdocs_kernel import NotFoundError

PACKAGE = Path(exactdocs.__file__).parent
MODULES = [
    exactdocs_kernel.errors,
    *(
        importlib.import_module(f"exactdocs.{domain.name}.errors")
        for domain in sorted(PACKAGE.iterdir())
        if (domain / "errors.py").is_file()
    ),
]
ERRORS = sorted(
    (
        error
        for module in MODULES
        for error in vars(module).values()
        if inspect.isclass(error)
        and issubclass(error, BaseException)
        and error.__module__ == module.__name__
    ),
    key=lambda error: f"{error.__module__}.{error.__qualname__}",
)
SAMPLES: dict[type, object] = {
    bool: True,
    datetime: datetime(2026, 12, 1, 12, 30, tzinfo=UTC),
    BaseException: NotFoundError("the cause"),
}
"""Samples by type; ``int`` and ``str`` ones are made from the parameter's name (``_simple``)."""


def _round_trip[T](value: T) -> T:
    """What DBOS stores for a failed step's error and raises again on a resume."""
    return pickle.loads(pickle.dumps(value))  # ruff: ignore[suspicious-pickle-usage]  # our own


def _sample(annotation: object, name: str) -> object:
    """A value of ``annotation`` for the parameter ``name``, distinct enough to show in a message.

    Raises:
        NotImplementedError: No sample for that annotation yet: add one to ``SAMPLES``.
    """
    origin, args = typing.get_origin(annotation) or annotation, typing.get_args(annotation)
    if origin in {types.UnionType, typing.Union}:
        return _sample(next(a for a in args if a is not type(None)), name)
    if origin in {list, tuple, Sequence}:
        kinds = args if origin is tuple and Ellipsis not in args else (args[0], args[0])
        items = [_sample(kind, f"{name}{i}") for i, kind in enumerate(kinds)]
        return tuple(items) if origin is tuple else items
    if not inspect.isclass(origin):
        message = f"no sample for {annotation!r} ({name}): add one to SAMPLES"
        raise NotImplementedError(message)
    if issubclass(origin, enum.Enum):
        return list(origin)[-1]
    if dataclasses.is_dataclass(origin):
        return origin(**{f.name: _sample(f.type, f.name) for f in dataclasses.fields(origin)})
    return _simple(origin, name)


def _simple(kind: type, name: str) -> object:
    """A sample of a plain type: a number or a text made from ``name``, else from ``SAMPLES``.

    Raises:
        NotImplementedError: No sample for that type yet: add one to ``SAMPLES``.
    """
    if kind is int:
        return 3 * 2**20 + len(name)  # a limit, a size, a count: past every special case
    if kind is str:
        return f"<{name}>"
    for base, sample in SAMPLES.items():
        if issubclass(kind, base):
            return sample
    message = f"no sample for {kind!r} ({name}): add one to SAMPLES"
    raise NotImplementedError(message)


def _build(error: type[BaseException]) -> BaseException:
    """An instance of ``error`` with a sample for every parameter, defaults included."""
    if error.__init__ is BaseException.__init__:
        return error("the message")
    positional: list[object] = []
    keywords: dict[str, object] = {}
    for name, parameter in list(inspect.signature(error.__init__).parameters.items())[1:]:
        value = _sample(parameter.annotation, name)
        if parameter.kind is inspect.Parameter.KEYWORD_ONLY:
            keywords[name] = value
        else:
            positional.append(value)
    return error(*positional, **keywords)


def _comparable(value: object) -> object:
    """``value``, with exceptions (which compare by identity) as their type, message and state."""
    if isinstance(value, BaseException):
        return (type(value), str(value), _comparable(vars(value)))
    if isinstance(value, dict):
        return {k: _comparable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_comparable(v) for v in value]
    return value


def test_every_domain_s_errors_are_checked() -> None:
    assert {m.__name__ for m in MODULES} >= {
        "exactdocs_kernel.errors",
        "exactdocs.catalog.errors",
        "exactdocs.identity.errors",
        "exactdocs.ingestion.errors",
        "exactdocs.retrieval.errors",
        "exactdocs.usage.errors",
    }
    assert len(ERRORS) > 100


@pytest.mark.parametrize(
    "error_type", ERRORS, ids=lambda e: f"{e.__module__.split('.')[-2]}.{e.__qualname__}"
)
def test_an_error_comes_back_from_pickle_as_it_was(error_type: type[BaseException]) -> None:
    error = _build(error_type)

    copy = _round_trip(error)

    assert type(copy) is type(error)
    assert str(copy) == str(error)
    assert copy.args == error.args
    assert getattr(copy, "code", None) == getattr(error, "code", None)
    assert _comparable(vars(copy)) == _comparable(vars(error))


@pytest.mark.parametrize(
    "error",
    [
        RepositoryTooLargeError(100, files=True),
        RepositoryTooLargeError(2 * 2**30),
        TreeTooLargeError(64 * 2**20),
    ],
    ids=str,
)
def test_a_size_error_keeps_its_code_and_the_setting_it_names(
    error: RepositoryTooLargeError | TreeTooLargeError,
) -> None:
    """The issue's case: ``TypeError: '>=' not supported between 'str' and 'int'`` before."""
    copy = _round_trip(error)

    assert (type(copy), copy.code, str(copy)) == (type(error), "repository_too_large", str(error))
