"""A library's scheduled checks: reading, setting and turning them off, and the tick."""

from exactdocs.ingestion.use_cases._scheduling._settings._disable import DisableAutoSyncUseCase
from exactdocs.ingestion.use_cases._scheduling._settings._get import GetAutoSyncUseCase
from exactdocs.ingestion.use_cases._scheduling._settings._set import SetAutoSyncUseCase
from exactdocs.ingestion.use_cases._scheduling._settings._switch import SwitchScheduleUseCase

__all__ = [
    "DisableAutoSyncUseCase",
    "GetAutoSyncUseCase",
    "SetAutoSyncUseCase",
    "SwitchScheduleUseCase",
]
