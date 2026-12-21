"""Where an image an article references is in the repository."""

import re
from urllib.parse import unquote

from exactdocs.ingestion.constants._models import _MAX_IMAGE_DEPTH, _SCHEME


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
