"""``NoInstructions``: the instruction files of a catalog that keeps none."""

from collections.abc import Sequence

from exactdocs.catalog.models import ManifestId, ManifestInstruction


class NoInstructions:
    """The default ``instruction_files`` of ``build``: no manifest keeps any."""

    async def list_instructions(self, manifest_id: ManifestId) -> Sequence[ManifestInstruction]:
        """Keep none.

        Args:
            manifest_id: The manifest.

        Returns:
            Nothing.
        """
        del manifest_id
        return ()
