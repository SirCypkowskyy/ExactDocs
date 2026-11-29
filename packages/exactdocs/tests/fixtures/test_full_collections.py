import gc
from collections.abc import Iterator

import pytest

import full_collections


@pytest.fixture
def thresholds() -> Iterator[None]:
    saved = gc.get_threshold()
    yield
    gc.set_threshold(*saved)


@pytest.mark.usefixtures("thresholds")
def test_defer_stops_only_the_automatic_full_collections() -> None:
    young, middle, _ = gc.get_threshold()
    full_collections.defer()
    assert gc.get_threshold() == (young, middle, full_collections.NEVER)


def test_a_full_collection_runs_between_tests_once_it_is_due(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collections: list[int] = []
    monkeypatch.setattr(gc, "collect", lambda: collections.append(1) or 0)
    monkeypatch.setattr(full_collections.Schedule, "last", 0.0)
    now = full_collections.EVERY_SECONDS + 1

    assert full_collections.between_tests(lambda: now)
    assert not full_collections.between_tests(lambda: now)  # just ran
    now += full_collections.EVERY_SECONDS
    assert full_collections.between_tests(lambda: now)
    assert len(collections) == 2
