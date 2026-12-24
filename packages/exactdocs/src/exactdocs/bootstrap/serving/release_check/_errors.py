"""What refuses a switch of the release check."""

from exactdocs_kernel import ConflictError


class ReleaseCheckConfiguredError(ConflictError):
    """``update_check`` is set in the configuration: the web UI cannot switch it."""

    code = "release_check_configured"

    def __init__(self) -> None:
        """Say where the switch is."""
        super().__init__(
            "the release check is switched by update_check in the configuration "
            "(EXACTDOCS_UPDATE_CHECK or exactdocs.toml); change it there"
        )
