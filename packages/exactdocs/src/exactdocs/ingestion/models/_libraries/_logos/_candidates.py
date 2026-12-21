"""Where a library's logo may be, and which candidate is taken once checked."""

from collections.abc import Mapping, Sequence
from urllib.parse import unquote, urlsplit

from exactdocs.ingestion.constants import (
    LOGO_FILES,
    LOGO_TYPES,
    MAX_LOGO_BYTES,
    MAX_LOGO_PIXELS,
    MAX_LOGO_SIDE,
    MAX_README_LOGOS,
    MIN_LOGO_SIDE,
)
from exactdocs.ingestion.constants._models import _GITHUB_RAW_HOSTS, _SCHEME
from exactdocs.ingestion.models._articles._images import sniff_image
from exactdocs.ingestion.models._articles._parsing._images import resolve_src
from exactdocs.ingestion.models._libraries._logos._records import FetchedFile, ProjectLogo
from exactdocs.ingestion.models._libraries._logos._sizes import image_size
from exactdocs.ingestion.models._libraries._logos._svg_cleaning import clean_svg
from exactdocs.ingestion.models._sources._git._urls import RepositoryHost, RepositoryUrl


def logo_candidates(sources: Sequence[str], repository: RepositoryUrl) -> tuple[str, ...]:
    """List the repository paths a library's logo is looked for at, the likeliest first.

    First the README's logo images (``ReadmeSummary.logos``): a relative ``src`` resolves against
    the repository's root, as the README's own images do. An absolute URL counts only when it
    points into the library's own GitHub repository (``raw.githubusercontent.com/<owner>/<repo>/
    <ref>/<path>``, ``github.com/<owner>/<repo>/raw/<ref>/<path>`` or ``.../blob/...``): it then
    names ``<path>`` of the imported commit, whatever ref the URL names, and the URL itself is
    never fetched. Then ``LOGO_FILES``. No path is listed twice.

    Args:
        sources: The README's logo sources.
        repository: The library's repository.

    Returns:
        The paths, in the order they are tried.
    """
    paths: dict[str, None] = {}
    for source in sources[:MAX_README_LOGOS]:
        if path := _logo_path(source, repository):
            paths[path] = None
    paths.update(dict.fromkeys(LOGO_FILES))
    return tuple(paths)


def _logo_path(source: str, repository: RepositoryUrl) -> str | None:
    """Turn a README logo's ``src`` into a repository path (see ``logo_candidates``).

    Args:
        source: The image's ``src``.
        repository: The library's repository.

    Returns:
        The path, or ``None`` when the image is not a file of the repository.
    """
    if not _SCHEME.match(source) and not source.startswith("//"):
        return resolve_src("README.md", source)
    if repository.host_kind is not RepositoryHost.GITHUB:
        return None
    try:
        url = urlsplit(source)
        host = (url.hostname or "").lower()
    except ValueError:  # a malformed host or port
        return None
    if url.scheme.lower() not in {"https", "http"} or host not in _GITHUB_RAW_HOSTS:
        return None
    segments = [part for part in url.path.split("/") if part]
    if "/".join(["", *(unquote(s) for s in segments[:2])]).lower() != repository.library_id:
        return None
    return _github_file(segments[2:], raw_host=host == "raw.githubusercontent.com")


def _github_file(segments: Sequence[str], *, raw_host: bool) -> str | None:
    """Read the file path out of a GitHub URL's segments after ``/<owner>/<repo>``.

    Args:
        segments: ``<ref>/<path>`` on the raw host, ``raw|blob/<ref>/<path>`` on github.com.
        raw_host: Whether the URL is on ``raw.githubusercontent.com``.

    Returns:
        The repository path, or ``None`` when the URL names no file.
    """
    rest = list(segments)
    if not raw_host:
        if rest[:1] not in (["raw"], ["blob"]):
            return None
        rest = rest[1:]
    # The ref: `refs/heads/<name>` or `refs/tags/<name>` take three segments, a bare name one.
    rest = rest[3:] if rest[:1] == ["refs"] else rest[1:]
    return resolve_src("README.md", "/" + "/".join(rest)) if rest else None


def pick_logo(candidates: Sequence[str], found: Mapping[str, FetchedFile]) -> ProjectLogo | None:
    """Take the first candidate the commit has that ``check_logo`` keeps.

    Args:
        candidates: The paths, in the order they are tried (``logo_candidates``).
        found: What was read of them, by path; a path the commit lacks is left out.

    Returns:
        The logo, or ``None`` when no candidate is one.
    """
    for path in candidates:
        file = found.get(path)
        if file is None or file.data is None:
            continue
        if (checked := check_logo(file.data)) is not None:
            content_type, data = checked
            return ProjectLogo(path=path, content_type=content_type, data=data)
    return None


def check_logo(data: bytes) -> tuple[str, bytes] | None:
    """Tell whether a file can be a library's logo, and what of it to keep.

    The type is sniffed from the bytes and must be one of ``LOGO_TYPES``; the file has at most
    ``MAX_LOGO_BYTES``. A PNG, JPEG or WebP is kept as it is when its header says it is
    ``MIN_LOGO_SIDE`` to ``MAX_LOGO_SIDE`` pixels on each side and at most ``MAX_LOGO_PIXELS`` in
    all (nothing is decoded). An SVG is kept as ``clean_svg`` rewrites it.

    Args:
        data: The file's bytes.

    Returns:
        The media type and the bytes to keep; ``None`` when the file is no usable logo.
    """
    if not data or len(data) > MAX_LOGO_BYTES:
        return None
    content_type = sniff_image(data)
    if content_type == "image/svg+xml":
        cleaned = clean_svg(data)
        return None if cleaned is None else (content_type, cleaned)
    if content_type is None or content_type not in LOGO_TYPES:
        return None
    if (size := image_size(data)) is None:
        return None
    width, height = size
    fits = (
        min(width, height) >= MIN_LOGO_SIDE
        and max(width, height) <= MAX_LOGO_SIDE
        and width * height <= MAX_LOGO_PIXELS
    )
    return (content_type, data) if fits else None
