"""Ingestion stores and activates an imported version, through the catalog."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.bootstrap.bridges._ingestion._catalog_store_command import store_command
from exactdocs.catalog.dtos import (
    ActivateManifestCommand,
    ApplyManualTagsCommand,
    ApplyReadmeCommand,
    DiscardPendingManifestsCommand,
    RenameIn,
    ReplaceRenamesCommand,
)
from exactdocs.catalog.ports.driving import (
    ActivateManifest,
    ApplyManualTags,
    ApplyReadme,
    DiscardPendingManifests,
    ReplaceRenames,
    StoreManifest,
)
from exactdocs.ingestion.models import GitRename, ImportedVersion
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogVersionPublisher:
    """Implements ``ingestion.ports.driven.VersionPublisher`` using the catalog."""

    store_manifest: StoreManifest
    """The catalog's storing of a pending manifest."""
    activate_manifest: ActivateManifest
    """The catalog's switch of a version to a manifest."""
    discard_pending_manifests: DiscardPendingManifests
    """The catalog's deletion of pending manifests."""
    apply_readme: ApplyReadme
    """The catalog's update of a library's text and rules from a version."""
    apply_manual_tags_to: ApplyManualTags
    """The catalog's tagging of a pending manifest with the manual tags."""
    replace_renames_of: ReplaceRenames
    """The catalog's replacement of a version's rename map."""

    async def store(self, version: ImportedVersion) -> str:
        """Store the articles as a pending manifest.

        Args:
            version: The imported version.

        Returns:
            The pending manifest's ID.
        """
        command = await asyncio.to_thread(store_command, version)
        stored = await self.store_manifest(command)
        return stored.manifest_id

    async def activate(self, manifest_id: str) -> None:
        """Make the manifest what its version serves.

        Args:
            manifest_id: The pending manifest.
        """
        await self.activate_manifest(ActivateManifestCommand(manifest_id=manifest_id))

    async def apply_manual_tags(self, manifest_id: str) -> dict[str, tuple[str, ...]]:
        """Give the pending manifest its library's manual tags.

        Args:
            manifest_id: The pending manifest.

        Returns:
            Every tag of each article, by path.
        """
        found = await self.apply_manual_tags_to(ApplyManualTagsCommand(manifest_id=manifest_id))
        return {a.path: tuple(a.tags) for a in found.articles}

    async def replace_renames(
        self, library: str, ref: str, *, from_ref: str, renames: Sequence[GitRename]
    ) -> dict[str, dict[str, tuple[str, ...]]]:
        """Give the version's active manifest the new map; empty when it serves none.

        Args:
            library: The library ID.
            ref: The version.
            from_ref: The version the renames were detected against.
            renames: The new rename map.

        Returns:
            The articles' tags of each manifest that was re-tagged, by manifest ID.
        """
        try:
            found = await self.replace_renames_of(
                ReplaceRenamesCommand(
                    library=library,
                    ref=ref,
                    renamed_from=from_ref,
                    renames=[
                        RenameIn(
                            from_ref=from_ref,
                            old_path=r.old_path,
                            new_path=r.new_path,
                            similarity=r.similarity,
                        )
                        for r in renames
                    ],
                )
            )
        except NotFoundError:
            return {}
        return {m.manifest_id: {a.path: tuple(a.tags) for a in m.articles} for m in found.retagged}

    async def describe(
        self,
        *,
        library: str,
        ref: str,
        title: str | None,
        description: str | None,
        rules: Sequence[str],
    ) -> None:
        """Offer the version's text and rules to the catalog, which decides whether they apply.

        Args:
            library: The library ID.
            ref: The version.
            title: The title its README gives, if any.
            description: The description its README gives, if any.
            rules: Its rules for agents.
        """
        await self.apply_readme(
            ApplyReadmeCommand(
                library=library, ref=ref, title=title, description=description, rules=list(rules)
            )
        )

    async def discard(self, *, manifest_id: str | None, library: str) -> None:
        """Delete one pending manifest, or the library's pending manifests.

        Args:
            manifest_id: The pending manifest, or ``None`` for all of the library's.
            library: The library ID.
        """
        await self.discard_pending_manifests(
            DiscardPendingManifestsCommand(
                manifest_id=manifest_id, library=None if manifest_id else library
            )
        )
