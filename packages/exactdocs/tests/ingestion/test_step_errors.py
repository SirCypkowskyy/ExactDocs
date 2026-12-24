"""A job step's error is stored pickled by DBOS and raised again when the job resumes (#704).

DBOS records the exception a step raised (``pickle``, its default serializer) and, when a
workflow is recovered, raises the unpickled copy in place of running the step again. Most domain
errors take what their message is made of (a limit, a path) and pass the message to
``Exception``, so unpickling them by calling the constructor with the message fails, or
builds another message. Every error of every domain, and of the kernel, must come back as the
same type with the same code, message and attributes.
"""

import ast
import dataclasses
import enum
import importlib
import inspect
import pickle  # ruff: ignore[suspicious-pickle-import]  # DBOS's serializer, on our own errors
import pickletools
import types
import typing
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

import exactdocs
import exactdocs_kernel
from exactdocs.ingestion.errors import (
    InvalidRepositoryUrlError,
    RepositoryTooLargeError,
    RepositoryUnreachableError,
    TreeTooLargeError,
    UrlProblem,
)
from exactdocs_kernel import DomainError, NotFoundError

ROOTS = (Path(exactdocs_kernel.__file__).parent, Path(exactdocs.__file__).parent)


def _modules_defining_errors() -> Iterator[str]:
    """Every module of both packages that defines a class with an ``...Error`` base.

    Read with ``ast``, not imported: only these modules are imported, so every ``DomainError``
    (an adapter's private one too) is a subclass Python knows of, without importing the whole app.
    """
    for root in ROOTS:
        for path in sorted(root.rglob("*.py")):
            tree = ast.parse(path.read_bytes(), str(path))
            if any(
                isinstance(node, ast.ClassDef)
                and any(ast.unparse(base).endswith("Error") for base in node.bases)
                for node in ast.walk(tree)
            ):
                parts = path.relative_to(root.parent).with_suffix("").parts
                yield ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _subclasses(error: type[BaseException]) -> Iterator[type[BaseException]]:
    for subclass in error.__subclasses__():
        yield subclass
        yield from _subclasses(subclass)


MODULES = [importlib.import_module(name) for name in _modules_defining_errors()]
ERRORS = sorted(
    {
        *(  # the app's, not a test's double: the same list whichever tests run alongside
            error
            for error in _subclasses(DomainError)
            if error.__module__.partition(".")[0] in {"exactdocs", "exactdocs_kernel"}
        ),
        *(  # and the errors modules' other exceptions (SealedTextUnreadableError)
            error
            for module in MODULES
            if "errors" in module.__name__.split(".")  # an errors module, or one in its package
            for error in vars(module).values()
            if inspect.isclass(error)
            and issubclass(error, BaseException)
            and error.__module__ == module.__name__
        ),
    },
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
    names = {f"{e.__module__}.{e.__qualname__}" for e in ERRORS}
    assert {
        "exactdocs_kernel.errors.SealedTextUnreadableError",  # not a DomainError
        "exactdocs_kernel.pagination.InvalidCursorError",  # outside an errors module
        "exactdocs.catalog.errors._libraries.LibraryNotFoundError",
        "exactdocs.identity.errors._accounts.InvalidTokenError",
        "exactdocs.ingestion.errors._limits.RepositoryTooLargeError",
        "exactdocs.ingestion.adapters.driven.git_cli._too_big.OutputTooBigError",  # an adapter's
        "exactdocs.retrieval.errors._ai.EmbeddingFailedError",
        "exactdocs.usage.errors.InvalidRetentionError",
    } <= names
    assert len(ERRORS) > 100


@pytest.mark.parametrize(
    "error_type",
    ERRORS,
    ids=lambda e: f"{e.__module__.removeprefix('exactdocs.')}.{e.__qualname__}",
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


def test_recorded_error_paths_still_resolve_to_the_errors_we_round_trip() -> None:
    # Runtime discovery alone misses the old name after an error is moved or removed.
    historical = Path(__file__).with_name("jobs-13-errors.txt").read_text().splitlines()
    assert len(set(historical)) == len(historical)
    pickled = {_resolve(path) for error in ERRORS for path in _pickled_paths(error)}
    for path in historical:
        assert _resolve(path) in ERRORS or _resolve(path) in pickled, path


def _resolve(path: str) -> object:
    """The object a pickle's ``module.name`` loads."""
    module, _, name = path.rpartition(".")
    return getattr(importlib.import_module(module), name)


def _pickled_paths(error: type[BaseException]) -> set[str]:
    """The first-party paths a pickle of ``error`` names: its type, ``_rebuild``, its state's."""
    named = _named_globals(pickle.dumps(_build(error)))
    return {path for path in named if path.partition(".")[0] in {"exactdocs", "exactdocs_kernel"}}


def _named_globals(data: bytes) -> set[str]:
    """Every ``module.name`` a pickle names, from its ``GLOBAL`` and ``STACK_GLOBAL`` opcodes.

    ``STACK_GLOBAL`` takes the two strings pushed just before it, each written out or read back
    from the memo, so the walk keeps what each opcode pushed and what each memo slot holds.
    """
    found: set[str] = set()
    pushed: list[object] = []
    memo: dict[object, object] = {}
    for opcode, arg, _ in pickletools.genops(data):
        match opcode.name:
            case "GLOBAL":
                found.add(str(arg).replace(" ", "."))
                pushed.append(None)
            case "STACK_GLOBAL":
                found.add(f"{pushed[-2]}.{pushed[-1]}")
                pushed.append(None)
            case "MEMOIZE":
                memo[len(memo)] = pushed[-1]
            case "PUT" | "BINPUT" | "LONG_BINPUT":
                memo[arg] = pushed[-1]
            case "GET" | "BINGET" | "LONG_BINGET":
                pushed.append(memo[arg])
            case _:
                pushed.append(arg)  # a string's value; no other argument is read as a name
    return found


def test_every_module_path_an_error_pickles_is_on_a_stored_list() -> None:
    # A path a payload names must keep resolving until STEPS_VERSION changes: an enum in an
    # error's state as much as the error. Catalog's and every other domain's errors count too.
    stored = {
        line
        for name in ("jobs-13-errors.txt", "jobs-13-types.txt")
        for line in Path(__file__).with_name(name).read_text().splitlines()
    }
    missing = {
        f"{error.__module__}.{error.__qualname__}": sorted(unlisted)
        for error in ERRORS
        if (unlisted := _pickled_paths(error) - stored)
    }
    assert missing == {}


def test_the_walk_finds_a_name_the_memo_hands_back() -> None:
    twice = pickle.dumps((UrlProblem.EMPTY, UrlProblem.SCHEME))
    assert _named_globals(twice) == {"exactdocs.ingestion.errors._repositories.UrlProblem"}
    assert _named_globals(pickle.dumps(UrlProblem.EMPTY, protocol=0)) == {
        "exactdocs.ingestion.errors._repositories.UrlProblem"
    }


def test_a_jobs_12_error_still_decodes_with_its_attributes() -> None:
    # Protocol 4 from c5bc0a96. A self-round-trip cannot detect a moved _rebuild function.
    payload = (
        b"\x80\x04\x95\xbe\x00\x00\x00\x00\x00\x00\x00\x8c\x17exactdocs_kernel.errors"
        b"\x94\x8c\x08_rebuild\x94\x93\x94\x8c\x1aexactdocs.ingestion.errors\x94"
        b"\x8c\x19InvalidRepositoryUrlError\x94\x93\x94\x8c!not a usable git URL: it is empty"
        b"\x94\x85\x94\x86\x94R\x94}\x94\x8c\x07problem\x94h\x03\x8c\nUrlProblem"
        b"\x94\x93\x94\x8c\x0bit is empty\x94\x85\x94R\x94sb."
    )
    error = pickle.loads(payload)  # ruff: ignore[suspicious-pickle-usage]  # literal above
    assert isinstance(error, InvalidRepositoryUrlError)
    assert error.problem is UrlProblem.EMPTY
    assert error.args == ("not a usable git URL: it is empty",)


def test_a_git_error_stored_under_the_old_module_path_still_decodes() -> None:
    # Protocol 4 from 33ea9e15, when ``git_cli`` was one module and the class had an underscore.
    payload = (
        b"\x80\x04\x95\xbc\x00\x00\x00\x00\x00\x00\x00\x8c\x17exactdocs_kernel.errors"
        b"\x94\x8c\x08_rebuild\x94\x93\x94\x8c+exactdocs.ingestion.adapters.driven.git_cli"
        b"\x94\x8c\x12_OutputTooBigError\x94\x93\x94\x8cF"
        b"the repository is unreachable: the repository advertises too many refs"
        b"\x94\x85\x94\x86\x94R\x94."
    )
    error = pickle.loads(payload)  # ruff: ignore[suspicious-pickle-usage]  # literal above
    assert isinstance(error, RepositoryUnreachableError)
    assert type(error) in ERRORS
    assert error.args == ("the repository is unreachable: the repository advertises too many refs",)
