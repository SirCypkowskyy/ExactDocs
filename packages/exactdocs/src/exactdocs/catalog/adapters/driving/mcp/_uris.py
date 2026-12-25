"""The URI an article has as an MCP resource."""

from urllib.parse import quote


def article_uri(library: str, ref: str, path: str) -> str:
    """Build the percent-encoded URI ``exactdocs://owner/repo/path?ref=<ref>`` of an article.

    Args:
        library: The library ID, ``/owner/repo``.
        ref: The version's ref.
        path: The article's path; its slashes are kept.

    Returns:
        The URI.
    """
    owner, repo = library.removeprefix("/").split("/", 1)
    return (
        f"exactdocs://{quote(owner, safe='')}/{quote(repo, safe='')}/{quote(path, safe='/')}"
        f"?ref={quote(ref, safe='')}"
    )
