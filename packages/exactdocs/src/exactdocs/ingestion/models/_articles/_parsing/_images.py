"""Where an image an article references is in the repository."""

import re
from urllib.parse import unquote

from exactdocs.ingestion.constants import MAX_IMAGES_PER_ARTICLE
from exactdocs.ingestion.constants._models import _MAX_IMAGE_DEPTH, _SCHEME
from exactdocs.ingestion.models._articles._parsing._markdown import commonmark


def resolve_src(article_path: str, src: str) -> str | None:
    """Resolve an image's ``src`` against its article's folder.

    Args:
        article_path: The article's repository path.
        src: The image's ``src``, trimmed.

    Returns:
        The image's repository path, or None when it is ignored.
    """
    if _SCHEME.match(src) or src.startswith("//"):
        return None
    target = unquote(re.split(r"[?#]", src, maxsplit=1)[0])
    if not target or "\\" in target or not target.isprintable():
        return None
    parts = [] if target.startswith("/") else article_path.split("/")[:-1]
    for part in target.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in {".", ""}:
            parts.append(part)
    if not parts or len(parts) > _MAX_IMAGE_DEPTH or any(p.lower() == ".git" for p in parts):
        return None
    return "/".join(parts)


def image_paths(article_path: str, body: str) -> tuple[str, ...]:
    """Repository paths of the images ``![](src)`` of a Markdown body points at, first-seen order.

    Mirrors the web renderer's ``repoPath``: ``src`` is resolved against the article's folder (a
    leading ``/`` means the repository root), query and fragment are dropped, a path that leaves
    the repository, has a scheme (``https:``, ``data:``), starts with ``//`` or holds a control
    character, a backslash or a ``.git`` segment is ignored. At most ``MAX_IMAGES_PER_ARTICLE``.

    Args:
        article_path: The article's repository path.
        body: Its Markdown body.

    Returns:
        The image paths.
    """
    found: dict[str, None] = {}
    if "![" not in body:  # every image, inline or by reference, starts so: skip the parse
        return ()
    for token in commonmark.parse(body):
        for child in token.children or ():
            if child.type != "image" or len(found) >= MAX_IMAGES_PER_ARTICLE:
                continue
            if path := resolve_src(article_path, str(child.attrGet("src") or "").strip()):
                found[path] = None
    return tuple(found)
