"""A repository's git URL, checked: where it is hosted and the library ID it proposes."""

import ipaddress
from dataclasses import dataclass
from enum import StrEnum
from typing import NewType, Self
from urllib.parse import unquote, urlsplit

from exactdocs.ingestion.constants import FLAT_HOSTS, KNOWN_HOSTS
from exactdocs.ingestion.constants._models import (
    _GIT_SUFFIX,
    _HOST,
    _ID_SEGMENTS,
    _SCP_LIKE,
    _SSH_USER,
    _UNSAFE_ID_CHARS,
)
from exactdocs.ingestion.errors import InvalidRepositoryUrlError, UrlProblem
from exactdocs.ingestion.kinds import GitTransport

ProposedId = NewType("ProposedId", str)
"""A proposed `/owner/repo` library ID."""


class RepositoryHost(StrEnum):
    """Where a repository is hosted, by exact host name; ``git`` is any other server."""

    GITHUB = "github"
    GITLAB = "gitlab"
    BITBUCKET = "bitbucket"
    GITEA = "gitea"
    GIT = "git"


@dataclass(frozen=True, slots=True, kw_only=True)
class RepositoryUrl:
    """A git URL that passed ``parse``: the text to hand to git, where it lives, a library ID.

    ``parse`` is the gate. It accepts only ``https``, ``http``, ``ssh`` (``ssh://`` and
    ``user@host:path``) and ``file`` URLs; refuses a leading ``-`` (an option), whitespace and
    control characters, transport helpers such as ``ext::`` and ``fd::``, ``git://``, and any
    credential, query or fragment in the URL. Nothing it raises repeats the input.
    """

    url: str
    """The URL as typed, trimmed: what git is given."""
    host_kind: RepositoryHost
    """The hosting service, for source links."""
    library_id: ProposedId
    """The proposed library ID."""

    @property
    def transport(self) -> GitTransport | None:
        """How git reaches the repository; ``None`` for a scheme ``parse`` refuses."""
        scheme = urlsplit(self.url).scheme.lower() if "://" in self.url else "ssh"
        return GitTransport(scheme) if scheme in GitTransport else None

    @property
    def hostname(self) -> str:
        """The lower-case host name (no user, no port); empty for ``file:``."""
        if "://" in self.url:
            return (urlsplit(self.url).hostname or "").lower()
        match = _SCP_LIKE.fullmatch(self.url)
        return match["host"].lower() if match else ""

    @property
    def authority(self) -> str:
        """``host[:port]`` as git prints it in credential prompts; empty for scp-like URLs."""
        if "://" not in self.url:
            return ""
        return urlsplit(self.url).netloc.rpartition("@")[2].lower()

    @property
    def owner_and_name(self) -> tuple[str, str]:
        """The last two path segments as the URL spells them, without ``.git``."""
        scp = None if "://" in self.url else _SCP_LIKE.fullmatch(self.url)
        *_, owner, name = _segments(scp["path"] if scp else urlsplit(self.url).path)
        return owner, _GIT_SUFFIX.sub("", name)

    @property
    def credential_scope(self) -> str:
        """``scheme://host[:port]``, lower-case: the only place a credential may be offered."""
        scheme = self.transport or urlsplit(self.url).scheme.lower()  # never ``None://``
        return f"{scheme}://{self.authority or self.hostname}"

    @classmethod
    def parse(cls, text: str) -> Self:
        """Validate ``text`` and propose a library ID (``/owner/repo``, lower-case).

        Args:
            text: The URL a user typed.

        Returns:
            The URL and the library ID it proposes.

        Raises:
            InvalidRepositoryUrlError: The URL is not one ExactDocs accepts, or no library ID
                can be derived from it.
        """
        url = text.strip()
        if not url:
            raise InvalidRepositoryUrlError(UrlProblem.EMPTY)
        if url.startswith("-") or any(c.isspace() or not c.isprintable() for c in url):
            raise InvalidRepositoryUrlError(UrlProblem.OPTION)
        if "?" in url or "#" in url:
            raise InvalidRepositoryUrlError(UrlProblem.QUERY)
        if "://" in url:
            host, segments, top_level_owner = _split_url(url)
        elif match := _SCP_LIKE.fullmatch(url):
            host = match["host"].lower()
            segments, top_level_owner = _segments(match["path"]), True
        else:
            raise InvalidRepositoryUrlError(UrlProblem.FORM)
        # Hosts with nested groups (GitLab) key a library by its top-level group; plain HTTP
        # and file URLs (fixture servers, local mirrors) have no such convention: last two.
        if len(segments) < _ID_SEGMENTS:
            raise InvalidRepositoryUrlError(UrlProblem.NO_OWNER)
        if host in FLAT_HOSTS and len(segments) != _ID_SEGMENTS:
            raise InvalidRepositoryUrlError(UrlProblem.PAGE_URL)
        owner, name = (segments[0] if top_level_owner else segments[-2]), segments[-1]
        name = _GIT_SUFFIX.sub("", name)
        return cls(
            url=url,
            host_kind=_host_kind(host),
            library_id=ProposedId(f"/{_id_segment(owner)}/{_id_segment(name)}"),
        )


def _split_url(url: str) -> tuple[str, list[str], bool]:
    """Check a ``scheme://`` URL; return its host, path segments and the owner-group flag.

    Args:
        url: The URL, trimmed.

    Returns:
        The lower-case host, the path segments, and whether the first segment is the owner
        (``https`` and ``ssh``: a host with nested groups keys a library by its top group).

    Raises:
        InvalidRepositoryUrlError: The URL is malformed, has another scheme, an invalid host or
            credentials.
    """
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise InvalidRepositoryUrlError(UrlProblem.MALFORMED) from None
    scheme, host = parts.scheme.lower(), (parts.hostname or "").lower()
    if scheme not in GitTransport:
        raise InvalidRepositoryUrlError(UrlProblem.SCHEME)
    if scheme == "file":
        if host not in {"", "localhost"} or port is not None or "@" in parts.netloc:
            raise InvalidRepositoryUrlError(UrlProblem.FILE_HOST)
    else:
        if not _is_host(host):
            raise InvalidRepositoryUrlError(UrlProblem.HOST)
        userinfo = parts.netloc.rpartition("@")[0] if "@" in parts.netloc else None
        if userinfo is not None and (scheme != "ssh" or not _SSH_USER.fullmatch(userinfo)):
            raise InvalidRepositoryUrlError(UrlProblem.CREDENTIALS)
    return host, _segments(parts.path), scheme in {"https", "ssh"}


def _segments(path: str) -> list[str]:
    """Split a URL's path into its segments, unquoted.

    Args:
        path: The URL's path.

    Returns:
        The non-empty segments.

    Raises:
        InvalidRepositoryUrlError: A segment is ``.`` or ``..`` or holds an encoded ``/``.
    """
    segments = [unquote(s) for s in path.split("/") if s]
    if any(s in {".", ".."} or "/" in s for s in segments):
        raise InvalidRepositoryUrlError(UrlProblem.DOTS)
    return segments


def _is_host(host: str) -> bool:
    """Tell whether ``host`` is a valid host name or an IP address.

    Args:
        host: The lower-case host.

    Returns:
        True when it is.
    """
    if _HOST.fullmatch(host):
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _host_kind(host: str) -> RepositoryHost:
    """Tell which hosting service a host is.

    Args:
        host: The lower-case host.

    Returns:
        Its service; ``git`` for any host ExactDocs does not know.
    """
    return RepositoryHost(KNOWN_HOSTS.get(host, RepositoryHost.GIT))


def _id_segment(raw: str) -> str:
    """Shape a path segment like a library ID segment (letters, digits, ``._-``), lower-case.

    Args:
        raw: A path segment.

    Returns:
        The library ID segment.

    Raises:
        InvalidRepositoryUrlError: Nothing usable is left of it.
    """
    segment = _UNSAFE_ID_CHARS.sub("-", raw).strip("-").lower()
    if not segment or set(segment) == {"."}:
        raise InvalidRepositoryUrlError(UrlProblem.NO_ID)
    return segment
