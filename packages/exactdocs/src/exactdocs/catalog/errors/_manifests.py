"""Errors about manifests: finding one, activating it, and the states it goes through."""

from enum import StrEnum

from exactdocs_kernel import ConflictError, NotFoundError


class ManifestState(StrEnum):
    """Where a manifest is in its life: stored, serving readers, or replaced by a newer one."""

    PENDING = "pending"
    """Stored by an import and not yet activated: no reader sees it."""
    ACTIVE = "active"
    """The version's current manifest: readers are served from it."""
    SUPERSEDED = "superseded"
    """Replaced by a newer manifest of the same version; kept until it is collected."""


class ManifestNotPendingError(ConflictError):
    """Only a pending manifest can be activated; this one is already active or superseded."""

    def __init__(self, manifest_id: str, state: ManifestState) -> None:
        """Name the manifest and the state it is in.

        Args:
            manifest_id: The manifest ID.
            state: Its state, ``active`` or ``superseded``.
        """
        super().__init__(
            f"manifest {manifest_id!r} is {state}, only a pending one can be activated"
        )
        self.manifest_id = manifest_id


class ManifestNotFoundError(NotFoundError):
    """No manifest has this ID."""

    def __init__(self, manifest_id: str) -> None:
        """Name the manifest.

        Args:
            manifest_id: The manifest ID asked for.
        """
        super().__init__(f"manifest {manifest_id!r} does not exist")
        self.manifest_id = manifest_id


class ManifestOutdatedError(ConflictError):
    """A newer manifest of the version is already active; activating this one would go back."""

    def __init__(self, manifest_id: str) -> None:
        """Name the manifest.

        Args:
            manifest_id: The manifest that would replace a newer one.
        """
        super().__init__(f"manifest {manifest_id!r} is older than the active manifest")
        self.manifest_id = manifest_id
