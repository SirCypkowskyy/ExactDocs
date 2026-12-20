"""Errors about manifests: finding one and activating it."""

from exactdocs.catalog.kinds import ManifestState
from exactdocs_kernel import ConflictError, NotFoundError


class ManifestNotPendingError(ConflictError):
    """Only a pending manifest can be activated; this one is already active or superseded."""

    def __init__(self, manifest_id: str, state: ManifestState) -> None:
        """Name the manifest and the state it is in.

        Args:
            manifest_id: The manifest ID.
            state: Its state, which is never ``pending``.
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
