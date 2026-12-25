"""Hand a credential to one git process: private files, askpass and the ssh command."""

import os
import shlex
from pathlib import Path

from exactdocs.ingestion.adapters.driven.git_cli._process._auth import Auth
from exactdocs.ingestion.constants._git import _ASKPASS, _ASKPASS_FILE, _KEY_FILE, _SSH_BASE
from exactdocs.ingestion.models import AccessToken


def ssh_command(known_hosts: Path | None, key: str | None = None) -> str:
    """Build the ``GIT_SSH_COMMAND`` that checks host keys against ``known_hosts``.

    Args:
        known_hosts: Remembered host keys; none are kept when None.
        key: A private key file to authenticate with; no key authentication when None.

    Returns:
        The command line, shell-quoted.
    """
    kept = ["-o", "UserKnownHostsFile=" + str(known_hosts or os.devnull)]
    if key is None:
        kept += ["-o", "PubkeyAuthentication=no"]
    else:
        kept += ["-i", key, "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none"]
    return shlex.join([*_SSH_BASE, *kept])


def _write_private(path: Path, text: str, mode: int) -> None:
    """Create ``path`` (it must not exist) with ``mode`` from the start, never wider.

    Args:
        path: The new file; a link there is not followed.
        text: Its content.
        mode: Its permission bits.
    """
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), mode
    )
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)


def offer(environment: dict[str, str], home: str, auth: Auth, known_hosts: Path | None) -> None:
    """Make the credential available to one git process through its environment and ``home``.

    Args:
        environment: The process's environment; changed in place.
        home: The call's private directory, where the credential's files go.
        auth: The credential and its scope.
        known_hosts: Remembered host keys, for a deploy key's ssh command.
    """
    credential = auth.credential
    if isinstance(credential, AccessToken):
        script = Path(home, _ASKPASS_FILE)
        _write_private(script, _ASKPASS, 0o700)
        _write_private(Path(home, "askpass.base"), auth.scope + "\n", 0o600)
        _write_private(Path(home, "askpass.user"), credential.username + "\n", 0o600)
        _write_private(Path(home, "askpass.secret"), credential.token + "\n", 0o600)
        environment["GIT_ASKPASS"] = str(script)
    else:
        key = Path(home, _KEY_FILE)
        _write_private(key, credential.private_key, 0o600)
        environment["GIT_SSH_COMMAND"] = ssh_command(known_hosts, str(key))
