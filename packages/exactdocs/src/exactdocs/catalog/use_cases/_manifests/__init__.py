"""Manifests: store, activate, copy, discard and collect them, and read their states."""

from exactdocs.catalog.use_cases._manifests._activation import ActivateManifestUseCase
from exactdocs.catalog.use_cases._manifests._active import GetActiveManifestUseCase
from exactdocs.catalog.use_cases._manifests._copy import CopyManifestUseCase
from exactdocs.catalog.use_cases._manifests._defaults import ListDefaultManifestsUseCase
from exactdocs.catalog.use_cases._manifests._discard import DiscardPendingManifestsUseCase
from exactdocs.catalog.use_cases._manifests._garbage import CollectGarbageUseCase
from exactdocs.catalog.use_cases._manifests._states import GetManifestStatesUseCase
from exactdocs.catalog.use_cases._manifests._store import StoreManifestUseCase

__all__ = [
    "ActivateManifestUseCase",
    "CollectGarbageUseCase",
    "CopyManifestUseCase",
    "DiscardPendingManifestsUseCase",
    "GetActiveManifestUseCase",
    "GetManifestStatesUseCase",
    "ListDefaultManifestsUseCase",
    "StoreManifestUseCase",
]
