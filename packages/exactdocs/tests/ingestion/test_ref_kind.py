"""``RefKind`` lives in ``ingestion.kinds`` and keeps the identity stored jobs gave it (#916)."""

import pickle  # ruff: ignore[suspicious-pickle-import]  # fixed, trusted fixtures

import pytest

from exactdocs.ingestion import kinds, models
from exactdocs.ingestion.errors import NotATagError, PushQueuedError
from exactdocs.ingestion.kinds import RefKind

# ``pickle.dumps(RefKind.BRANCH, protocol=5)`` before #916, when ``models.py`` defined the enum.
OLD_REF_KIND = (
    b"\x80\x05\x957\x00\x00\x00\x00\x00\x00\x00\x8c\x1aexactdocs.ingestion.models\x94"
    b"\x8c\x07RefKind\x94\x93\x94\x8c\x06branch\x94\x85\x94R\x94."
)
# ``PushQueuedError("/acme/docs", "main", "branch")`` pickled before #916 (protocol 4), its
# ``kind`` a plain string then.
OLD_PUSH_QUEUED = (
    b"\x80\x04\x95\xdc\x00\x00\x00\x00\x00\x00\x00\x8c\x17exactdocs_kernel.errors\x94"
    b"\x8c\x08_rebuild\x94\x93\x94\x8c\x1aexactdocs.ingestion.errors\x94\x8c\x0fPushQueuedError"
    b"\x94\x93\x94\x8cAa sync of branch 'main' in library '/acme/docs' is already queued\x94"
    b"\x85\x94\x86\x94R\x94}\x94(\x8c\x07library\x94\x8c\n/acme/docs\x94\x8c\x03ref\x94\x8c\x04main"
    b"\x94\x8c\x04kind\x94\x8c\x06branch\x94ub."
)


def test_the_enum_is_one_class_under_its_stored_module() -> None:
    assert kinds.RefKind is models.RefKind
    assert RefKind.__module__ == "exactdocs.ingestion.models"
    assert [k.value for k in RefKind] == ["tag", "branch", "commit"]
    with pytest.raises(ValueError, match="'ref' is not a valid RefKind"):
        RefKind("ref")


def test_an_old_pickle_of_ref_kind_still_loads_and_pickles_the_same() -> None:
    assert pickle.loads(OLD_REF_KIND) is RefKind.BRANCH  # ruff: ignore[suspicious-pickle-usage]
    assert pickle.dumps(RefKind.BRANCH, protocol=5) == OLD_REF_KIND


def test_an_old_push_queued_error_comes_back_with_the_enum() -> None:
    error = pickle.loads(OLD_PUSH_QUEUED)  # ruff: ignore[suspicious-pickle-usage]  # literal above
    assert isinstance(error, PushQueuedError)
    assert (error.library, error.ref, error.kind) == ("/acme/docs", "main", RefKind.BRANCH)
    assert isinstance(error.kind, RefKind)


def test_the_errors_name_the_kind_as_plain_text() -> None:
    queued = PushQueuedError("/acme/docs", "v1", RefKind.TAG)
    assert str(queued) == "a sync of tag 'v1' in library '/acme/docs' is already queued"
    assert str(NotATagError("main", RefKind.BRANCH)) == (
        "'main' is a branch, not a tag: a branch follows its tip with a sync"
    )
    assert str(NotATagError("abc123", RefKind.COMMIT)).endswith("a commit never changes")


def test_a_tag_is_never_the_kind_of_a_not_a_tag_error() -> None:
    with pytest.raises(ValueError, match="only for a branch or a commit"):
        NotATagError("v1", RefKind.TAG)
