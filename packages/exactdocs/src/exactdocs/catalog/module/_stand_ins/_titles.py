"""``NoTitles``: the article titles of a catalog that knows none."""

from collections.abc import Collection, Mapping


class NoTitles:
    """The default ``article_titles`` of ``build``: no title is known."""

    async def titles(self, manifest_id: str, paths: Collection[str]) -> Mapping[str, str]:
        """Know no title.

        Args:
            manifest_id: The manifest.
            paths: The article paths.

        Returns:
            Nothing.
        """
        del manifest_id, paths
        return {}
