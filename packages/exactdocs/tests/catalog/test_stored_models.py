"""A value pickled while ``catalog/models.py`` was one module still loads (#1132).

No stored list names a catalog model today: jobs keep ingestion's own types. The paths stay
readable all the same, so a value stored by an older release cannot break.
"""

import pickle  # ruff: ignore[suspicious-pickle-import]  # fixed, trusted fixtures
from datetime import UTC, datetime

import pytest

from exactdocs.catalog import models
from exactdocs.catalog.models import (
    RefKind,
    TagMatch,
    TagSelection,
    Version,
    VersionOrigin,
    VersionRef,
)

# A ``Version`` and a ``TagSelection`` pickled at 7322cce1 (protocol 4), before the split.
OLD_VALUES = (
    b"\x80\x04\x95D\x01\x00\x00\x00\x00\x00\x00\x8c\x18exactdocs.catalog.models\x94\x8c\x07Version"
    b"\x94\x93\x94)\x81\x94]\x94(h\x00\x8c\nVersionRef\x94\x93\x94)\x81\x94]\x94\x8c\x02v1\x94ab"
    b"h\x00\x8c\x07RefKind\x94\x93\x94\x8c\x03tag\x94\x85\x94R\x94\x8c("
    b"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\x94\x8c\x08datetime\x94\x8c\x08datetime\x94\x93\x94"
    b"C\n\x07\xea\x01\x01\x00\x00\x00\x00\x00\x00\x94h\x10\x8c\x08timezone\x94\x93\x94h\x10\x8c\t"
    b"timedelta\x94\x93\x94K\x00K\x00K\x00\x87\x94R\x94\x85\x94R\x94\x86\x94R\x94h\x00\x8c\r"
    b"VersionOrigin\x94\x93\x94\x8c\x04auto\x94\x85\x94R\x94ebh\x00\x8c\x0cTagSelection\x94\x93\x94"
    b")\x81\x94]\x94((\x8c\x03api\x94\x91\x94h\x00\x8c\x08TagMatch\x94\x93\x94\x8c\x03all\x94\x85"
    b"\x94R\x94eb\x86\x94."
)
OLD_CLASSES = (
    "Access",
    "ChunkingConfig",
    "GarbageCollected",
    "HostKind",
    "ImportedTags",
    "Library",
    "LibraryId",
    "LibraryLogo",
    "LibrarySettings",
    "Manifest",
    "ManifestEntry",
    "ManifestImage",
    "ManifestInstruction",
    "ManifestRename",
    "ManualTag",
    "ManualTags",
    "ParsedId",
    "RefKind",
    "RenameDirection",
    "StoredArticle",
    "StoredImage",
    "TagMatch",
    "TagOrigin",
    "TagRule",
    "TagSelection",
    "TagSources",
    "Version",
    "VersionOrigin",
    "VersionRef",
)


def test_values_pickled_before_the_split_still_load() -> None:
    version = Version(
        ref=VersionRef("v1"),
        kind=RefKind.TAG,
        commit_sha="a" * 40,
        imported_at=datetime(2026, 1, 1, tzinfo=UTC),
        origin=VersionOrigin.AUTO,
    )
    selection = TagSelection(tags=frozenset({"api"}), match=TagMatch.ALL)
    found = pickle.loads(OLD_VALUES)  # ruff: ignore[suspicious-pickle-usage]  # literal above
    assert found == (version, selection)


@pytest.mark.parametrize("name", OLD_CLASSES)
def test_every_class_loads_from_the_path_an_old_pickle_names(name: str) -> None:
    payload = f"cexactdocs.catalog.models\n{name}\n.".encode()  # protocol 0's GLOBAL opcode
    found = pickle.loads(payload)  # ruff: ignore[suspicious-pickle-usage]  # built above
    assert found is getattr(models, name)
    assert found.__name__ == name


def test_a_class_without_its_old_path_breaks_the_load(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(models, "TagSelection")
    with pytest.raises(AttributeError, match="TagSelection"):
        pickle.loads(OLD_VALUES)  # ruff: ignore[suspicious-pickle-usage]  # literal above
