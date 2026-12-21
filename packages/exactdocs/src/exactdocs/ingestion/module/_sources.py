"""A sources file: comparing it with the instance, and applying it."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._absent._stores._no_known_libraries import NoKnownLibraries
from exactdocs.ingestion.module._absent._stores._no_texts import NoTexts
from exactdocs.ingestion.module._library_contents import LibraryContents
from exactdocs.ingestion.module._library_edits import LibraryEdits
from exactdocs.ingestion.module._scheduling import Scheduling
from exactdocs.ingestion.ports.driven import JobRepository, KnownLibraries, LibraryTexts
from exactdocs.ingestion.ports.driving import ApplySources, PlanSources
from exactdocs.ingestion.use_cases import ApplySourcesUseCase, PlanSourcesUseCase, SourcesReader


@dataclass(frozen=True, slots=True, kw_only=True)
class Sources:
    """The ports of a sources file."""

    plan_sources: PlanSources
    """Compares a sources file with the instance, writing nothing."""
    apply_sources: ApplySources
    """Applies a sources file library by library."""

    @classmethod
    def build(
        cls,
        *,
        known_libraries: KnownLibraries | None,
        fallbacks: Fallbacks,
        jobs: JobRepository,
        texts: LibraryTexts | None,
        edits: LibraryEdits,
        contents: LibraryContents,
        scheduling: Scheduling,
    ) -> Self:
        """Build the ports over the ones a sources file is applied with.

        Args:
            known_libraries: Lists the libraries; None: none is known.
            fallbacks: The shared adapters: sources and schedules.
            jobs: Where jobs are stored.
            texts: Where a library's title and description are stored; None: none can be.
            edits: Adds libraries and versions and changes their settings.
            contents: Removes versions and libraries.
            scheduling: Turns scheduled checks on and off.

        Returns:
            The ports.
        """
        known = known_libraries or NoKnownLibraries()
        return cls(
            plan_sources=PlanSourcesUseCase(
                reader=SourcesReader(
                    known=known,
                    sources=fallbacks.sources,
                    jobs=jobs,
                    schedules=fallbacks.schedules,
                )
            ),
            apply_sources=ApplySourcesUseCase(
                reader=SourcesReader(
                    known=known,
                    sources=fallbacks.sources,
                    jobs=jobs,
                    schedules=fallbacks.schedules,
                ),
                add_library=edits.add_library,
                add_version=edits.add_version,
                update_library_settings=edits.update_library_settings,
                set_auto_sync=scheduling.set_auto_sync,
                disable_auto_sync=scheduling.disable_auto_sync,
                remove_version=contents.remove_version,
                remove_library=contents.remove_library,
                texts=texts or NoTexts(),
            ),
        )
