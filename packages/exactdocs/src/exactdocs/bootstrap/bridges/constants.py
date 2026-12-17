"""The catalog manifest states as retrieval reads them."""

from typing import Final

from exactdocs.catalog.errors import ManifestState
from exactdocs.retrieval.models import ManifestStatus

STATUSES: Final[dict[ManifestState, ManifestStatus]] = {
    ManifestState.PENDING: ManifestStatus.PENDING,
    ManifestState.ACTIVE: ManifestStatus.ACTIVE,
    ManifestState.SUPERSEDED: ManifestStatus.SUPERSEDED,
}
"""Retrieval's status of each catalog manifest state.

Explicit, so a state the catalog adds later cannot crash retrieval: it maps to ``OTHER`` (kept).
"""
