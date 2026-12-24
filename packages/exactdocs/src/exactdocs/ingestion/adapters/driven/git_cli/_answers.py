"""Read what git and ``ssh-keygen`` printed: refs, renames, files, fingerprints and failures."""

import os
from urllib.parse import urlsplit

from exactdocs.ingestion.constants._git import (
    _AUTH,
    _FILE_MODES,
    _HEADS,
    _HOST_KEY_CHANGED,
    _LINK_MODE,
    _NO_CONNECTION,
    _NOT_A_REPO,
    _PROXY_TROUBLE,
    _SHA,
    _SYMREF,
    _UNABLE_TO_ACCESS,
)
from exactdocs.ingestion.constants._models import MAX_RENAMES, MAX_SIMILARITY
from exactdocs.ingestion.errors import (
    HostKeyChangedError,
    NotAGitRepositoryError,
    RepositoryAuthRequiredError,
    RepositoryUnreachableError,
)
from exactdocs.ingestion.models import GitRename, RemoteRef, RemoteRefs, branch_name
from exactdocs_kernel import OutboundNetwork, proxy_failure


def pick_fingerprint(output: str) -> str | None:
    """Pick the ``SHA256:`` fingerprint ``ssh-keygen -l -F`` printed, an ED25519 key's first.

    ``-F`` prints ``host TYPE SHA256:... `` per key (OpenSSH 9); older ones print the ``-l``
    layout, ``bits SHA256:... comment (TYPE)``. Either way the fingerprint is the field that
    starts with ``SHA256:``, and the type is the field before it or the one in parentheses.

    Args:
        output: What ``ssh-keygen -l -F`` printed.

    Returns:
        The fingerprint, or None when the output has none.
    """
    prints: list[tuple[str, str]] = []
    for line in output.splitlines():
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        index = next((i for i, p in enumerate(parts) if p.startswith("SHA256:")), None)
        if index is None:
            continue
        kind = parts[-1].strip("()") if parts[-1].startswith("(") else parts[index - 1]
        prints.append((kind.upper(), parts[index]))
    prints.sort(key=lambda p: p[0] != "ED25519")
    return prints[0][1] if prints else None


def parse_renames(output: bytes | bytearray) -> list[GitRename]:
    """Parse ``diff-tree -z --name-status``: NUL-separated ``R<score>``, old path, new path.

    Args:
        output: What ``diff-tree`` printed.

    Returns:
        The renames whose score is valid, at most ``MAX_RENAMES``.
    """
    fields = output.split(b"\0")
    renames: list[GitRename] = []
    for index in range(0, len(fields) - 2, 3):
        status, old, new = fields[index : index + 3]
        if (
            status.startswith(b"R")
            and status[1:].isdigit()
            and 0 < int(status[1:]) <= MAX_SIMILARITY
        ):
            renames.append(
                GitRename(
                    old_path=old.decode(errors="surrogateescape"),
                    new_path=new.decode(errors="surrogateescape"),
                    similarity=int(status[1:]),
                )
            )
    return renames[:MAX_RENAMES]


def tree_files(output: bytearray) -> list[str]:
    """Parse ``ls-tree -r -z`` (NUL-ended entries ``mode type sha TAB path``): blobs only.

    Walks the entries in place: a listing of a million files is never split into a list of a
    million byte strings next to the paths it gives.

    Args:
        output: What ``ls-tree`` printed.

    Returns:
        The paths of the regular files and executables, lossy-decoded.
    """
    paths = []
    start, size = 0, len(output)
    while start < size:
        end = output.find(b"\0", start)
        end = size if end < 0 else end
        tab = output.find(b"\t", start, end)
        if tab >= 0 and tab + 1 < end:
            mode, _, rest = bytes(output[start:tab]).partition(b" ")
            # Symlinks (120000) are skipped by the import, so they are not previewed either.
            if mode != b"120000" and rest.startswith(b"blob "):
                # Lossy on purpose: names are shown, never used. Two different non-UTF-8 names
                # may read alike (renames use surrogateescape, which they need to look files up).
                paths.append(output[tab + 1 : end].decode(errors="replace"))
        start = end + 1
    return paths


def checked_out(output: bytearray) -> list[str]:
    """Parse ``ls-files -z -t -s`` (``tag mode sha stage TAB path``): the files checked out.

    Args:
        output: What ``ls-files`` printed.

    Returns:
        The paths of the entries git wrote to disk (tag ``H``, not a submodule), as ``os.walk``
        names them.
    """
    paths = []
    for entry in bytes(output).split(b"\0"):
        fields, tab, path = entry.partition(b"\t")
        # The empty entry after the last NUL has no mode: pad it.
        tag, mode, *_ = [*fields.decode(errors="replace").split(" "), ""]
        if tab and tag == "H" and (mode in _FILE_MODES or mode == _LINK_MODE):
            paths.append(os.fsdecode(path))
    return paths


def proxy_trouble(stderr: str, network: OutboundNetwork) -> str | None:
    """Say how a request through the proxy failed, when git's error says so.

    Git names the URL it could not reach (``unable to access '<url>'``); when that URL goes
    through a proxy, curl talked to the proxy alone, so a connection failure, a 407, a refused
    tunnel or an untrusted certificate is the proxy's part.

    Args:
        stderr: git's lower-cased error output.
        network: The outbound settings git was given.

    Returns:
        A message naming the proxy (without credentials) and the host, or ``None``.
    """
    if (access := _UNABLE_TO_ACCESS.search(stderr)) is None:
        return None
    url = access.group(1)
    if (proxy := network.proxy_for(url)) is None:
        return None
    parts = urlsplit(url)
    try:
        port = parts.port
    except ValueError:
        port = None
    target = f"{parts.hostname}:{port or (443 if parts.scheme == 'https' else 80)}"
    for pattern, detail in _PROXY_TROUBLE:
        if (found := pattern.search(stderr)) is not None:
            code = next((group for group in found.groups() if group), "")
            return proxy_failure(proxy, target, detail.format(code))
    return None


def failure(
    stderr: str,
    *,
    ssh: bool = False,
) -> (
    RepositoryUnreachableError
    | NotAGitRepositoryError
    | RepositoryAuthRequiredError
    | HostKeyChangedError
):
    """Tell which error git's stderr means.

    Args:
        stderr: git's lower-cased stderr.
        ssh: Whether git talked ssh; only then can the host key have changed.

    Returns:
        The error to raise; ``RepositoryUnreachableError`` when nothing more specific fits.
    """
    # Only ssh's own words count: an HTTP server could print them in a "remote:" message.
    if ssh and _HOST_KEY_CHANGED.search(stderr):
        return HostKeyChangedError()
    if _AUTH.search(stderr):
        return RepositoryAuthRequiredError()
    if _NOT_A_REPO.search(stderr):
        return NotAGitRepositoryError()
    return RepositoryUnreachableError(_NO_CONNECTION)


def parse(output: str) -> RemoteRefs:
    """Parse `--symref` output: `ref: refs/heads/main<TAB>HEAD`, then `<sha><TAB><ref>` lines.

    Args:
        output: What ``ls-remote --symref`` printed.

    Returns:
        The refs, and the default branch when ``HEAD`` points at one.
    """
    default_branch = None
    refs: list[RemoteRef] = []
    for line in output.splitlines():
        if line.startswith(_SYMREF):
            target, _, source = line.removeprefix(_SYMREF).partition("\t")
            if source == "HEAD" and target.startswith(_HEADS):
                default_branch = branch_name(target.removeprefix(_HEADS))
        else:
            sha, _, name = line.partition("\t")
            if name and _SHA.fullmatch(sha):
                refs.append(RemoteRef(name=name, sha=sha))
    return RemoteRefs(default_branch=default_branch, refs=tuple(refs))
