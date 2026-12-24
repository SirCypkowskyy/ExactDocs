"""The environment of a git process, built from scratch."""

import os
from pathlib import Path

from exactdocs.ingestion.adapters.driven.git_cli._process._credentials import ssh_command
from exactdocs.ingestion.constants._git import _PASSTHROUGH, ALLOWED_PROTOCOLS
from exactdocs_kernel import OutboundNetwork


def git_environment(
    home: str, known_hosts: Path | None = None, network: OutboundNetwork | None = None
) -> dict[str, str]:
    """Build git's environment from scratch: a private home, no config, no prompts.

    Args:
        home: The call's private directory.
        known_hosts: Remembered host keys; none are kept when None.
        network: The outbound settings (#538): the proxy variables (both spellings), a
            ``NO_PROXY`` that keeps loopback direct, and the CA bundle as ``GIT_SSL_CAINFO``
            (git's ``http.sslCAInfo``); none when None.

    Returns:
        The environment; of ours only ``PATH``, ``SYSTEMROOT`` and certificate folders are kept,
        and the outbound settings are added.
    """
    kept = {k: v for k, v in os.environ.items() if k.lower() in _PASSTHROUGH}
    if network is None or network.ca_bundle is None:
        # No CA bundle resolved: git's own variable, if this process has one, still applies.
        kept |= {k: v for k, v in os.environ.items() if k == "GIT_SSL_CAINFO"}
    return {
        **kept,
        **(network.environment() if network is not None else {}),
        "HOME": home,
        "USERPROFILE": home,
        "XDG_CONFIG_HOME": home,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ALLOW_PROTOCOL": ALLOWED_PROTOCOLS,
        "GIT_SSH_COMMAND": ssh_command(known_hosts),
        "LC_ALL": "C",
    }
