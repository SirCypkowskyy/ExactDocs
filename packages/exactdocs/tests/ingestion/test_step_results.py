"""Jobs' step results are stored (pickled by DBOS) and read back by a later release.

The import's, the re-processing jobs' (``reprocess``, ``rechunk``, ``retag``) and the ``embed``
job's. A release
that changes the shape of any of them must bump ``STEPS_VERSION``: a job started by the release
before then starts over instead of resuming from results of another shape. This test fails
until both are done: bump the version and record the new fingerprint here.
"""

import dataclasses
import enum
import hashlib
import importlib
import json
import pickle  # ruff: ignore[suspicious-pickle-import]  # fixed, trusted fixture
import typing
from pathlib import Path

import pytest

from exactdocs.ingestion.adapters.driven.memory import InMemoryCheckpoints
from exactdocs.ingestion.constants import STEPS_VERSION
from exactdocs.ingestion.models import (
    ChunkingConfig,
    EmbeddedBatch,
    EmbedPlan,
    GitRename,
    ImportedRef,
    ReadmeSummary,
)
from exactdocs.ingestion.use_cases._imports._batches import Batch
from exactdocs.ingestion.use_cases._imports._context7 import Context7Read
from exactdocs.ingestion.use_cases._imports._images import ImageBudget
from exactdocs.ingestion.use_cases._imports._instructions import Instructions
from exactdocs.ingestion.use_cases._reprocessing._outcome import VersionOutcome

# Every type a step of a job returns (the rest is reached through their fields): the import's,
# then the re-processing jobs' (``reprocess``, ``rechunk``, ``retag``), then ``embed``'s.
# ``MissingImage`` is reached through ``ImageBudget.skipped``.
ROOTS = (
    ChunkingConfig,
    Batch,
    ImageBudget,
    Instructions,
    Context7Read,
    ReadmeSummary,
    GitRename,
    ImportedRef,
    VersionOutcome,
    EmbedPlan,
    EmbeddedBatch,
)

FINGERPRINTS = {
    "jobs-1": "9bf7464faeb9cb3f19bb905319608080e03d640c21227eaf3ff85aae740f1463",
    "jobs-2": "332748524fa2b742b1046783782c8e545c92949d0835ae0c6c4ebaf74159114a",
    "jobs-3": "a2759f3dbbb75d22e28409afd9e8902af066e7bcb64ee225c14a89558e448834",
    "jobs-4": "e19a8daa379611288797942dcd93db43fdf4fd15d59d74ee2445fc065d6aef48",
    "jobs-5": "7dc27c94e6f797e0a5c0cf1d186ad1d483bd4207894040d0ae06f6859ab70485",
    "jobs-6": "02834bb3cb61684b0c569b4c10679b893c7398991696bee42c14981b4fdebdfc",
    "jobs-7": "9ea99f71dd7520c04b54be867a7ae1d85ea2eff0580f0016358d730b36b2beec",
    "jobs-8": "735ed31784ba667faeadaaadb839c68ea9104143ee5d310e895d07c75c7ee7c5",
    "jobs-9": "6abe3ebc617913f98fef0fba509eedb6b94a157c29f8634a415409dbf13f372a",
    "jobs-10": "b1433c48a661ba8d697f9ed176da2fe711b0bab1790c388d6b8bacc132b5c014",
    "jobs-11": "8a0581e1ea62b42263e81f23349121b6cbc95bb5b86841e27409288bef2b15d0",
    "jobs-12": "421114aa739abc57854b29cd29e9f230951c94cad7fc92f4a142727545dada3c",
    "jobs-13": "9b8a0943138ed30d0a68ec66db00035072e95c2e81fafa05ff91dab64f3a041b",
}


def _name(tp: object) -> str:
    return getattr(tp, "__qualname__", None) or repr(tp)


def shape(roots: tuple[type, ...]) -> dict[str, object]:
    """Each reachable dataclass with its fields (name and type), each enum by its name."""
    found: dict[str, object] = {}
    todo: list[object] = list(roots)
    while todo:
        tp = todo.pop()
        todo.extend(typing.get_args(tp))
        origin = typing.get_origin(tp)
        if origin is not None:
            todo.append(origin)
            continue
        if not isinstance(tp, type) or f"{tp.__module__}.{tp.__qualname__}" in found:
            continue
        key = f"{tp.__module__}.{tp.__qualname__}"
        if dataclasses.is_dataclass(tp):
            hints = typing.get_type_hints(tp)  # evaluated now: no forward references left
            fields = [(f.name, hints[f.name]) for f in dataclasses.fields(tp)]
            found[key] = [(name, repr(hint)) for name, hint in fields]
            todo.extend(hint for _, hint in fields)
        elif issubclass(tp, enum.Enum):
            found[key] = "enum"  # adding a member keeps stored members readable
    return found


def fingerprint(roots: tuple[type, ...]) -> str:
    text = json.dumps(shape(roots), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def test_the_shape_of_stored_step_results_is_the_one_steps_version_names() -> None:
    assert FINGERPRINTS.get(STEPS_VERSION) == fingerprint(ROOTS), (
        "the import's step results changed shape: bump STEPS_VERSION in "
        "ingestion/adapters/driven/dbos.py and record the new fingerprint in this test"
    )


def test_the_fingerprint_sees_a_changed_field() -> None:
    @dataclasses.dataclass(frozen=True)
    class Before:
        path: str

    @dataclasses.dataclass(frozen=True)
    class After:
        path: str
        size: int

    After.__qualname__ = Before.__qualname__
    assert fingerprint((Before,)) != fingerprint((After,))


def test_jobs_13_types_still_resolve_at_their_stored_paths() -> None:
    names = Path(__file__).with_name("jobs-13-types.txt").read_text().splitlines()
    assert STEPS_VERSION == "jobs-13"
    assert sorted(shape(ROOTS)) == names
    for name in names:
        module, _, symbol = name.rpartition(".")
        stored = getattr(importlib.import_module(module), symbol)
        assert f"{stored.__module__}.{stored.__qualname__}" == name


def restore_rename() -> GitRename:
    # GitRename from c5bc0a96, protocol 4. Never load a pickle supplied at runtime.
    payload = (
        b"\x80\x04\x95>\x00\x00\x00\x00\x00\x00\x00\x8c\x1aexactdocs.ingestion.models"
        b"\x94\x8c\tGitRename\x94\x93\x94)\x81\x94]\x94(\x8c\x01a\x94\x8c\x01b\x94K_eb."
    )
    return pickle.loads(payload)  # ruff: ignore[suspicious-pickle-usage]  # literal above


def test_a_jobs_12_rename_still_decodes() -> None:
    assert restore_rename() == GitRename(old_path="a", new_path="b", similarity=95)


def test_moving_a_pickled_type_without_its_old_binding_breaks_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = importlib.import_module("exactdocs.ingestion.models")
    monkeypatch.delattr(module, "GitRename")
    with pytest.raises(AttributeError, match="GitRename"):
        restore_rename()


async def test_in_memory_checkpoints_refuse_a_result_dbos_could_not_read_back() -> None:
    """They store results as DBOS does: a type not importable at its path fails at once."""

    @dataclasses.dataclass(frozen=True)
    class Local:  # its path names no module attribute, like a type moved without its binding
        path: str

    async def result() -> Local:
        return Local(path="a")

    with pytest.raises((pickle.PicklingError, AttributeError)):
        await InMemoryCheckpoints().step("local", result)
