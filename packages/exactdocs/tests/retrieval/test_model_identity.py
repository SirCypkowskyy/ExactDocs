"""A public enum that moved inside ``retrieval.models`` keeps the identity it had (#874)."""

import pickle  # ruff: ignore[suspicious-pickle-import]  # fixed, trusted fixture

from exactdocs.retrieval.models import TagMatch

# ``pickle.dumps(TagMatch.ALL)`` before #874, when ``retrieval/models.py`` defined the enum.
OLD_PICKLE = (
    b"\x80\x05\x955\x00\x00\x00\x00\x00\x00\x00\x8c\x1aexactdocs.retrieval.models\x94"
    b"\x8c\x08TagMatch\x94\x93\x94\x8c\x03all\x94\x85\x94R\x94."
)


def test_tag_match_keeps_the_module_its_openapi_key_names() -> None:
    assert TagMatch.__module__ == "exactdocs.retrieval.models"
    assert [m.value for m in TagMatch] == ["any", "all"]


def test_an_old_pickle_of_tag_match_still_loads_and_pickles_the_same() -> None:
    assert pickle.loads(OLD_PICKLE) is TagMatch.ALL  # ruff: ignore[suspicious-pickle-usage]
    assert pickle.dumps(TagMatch.ALL, protocol=5) == OLD_PICKLE
