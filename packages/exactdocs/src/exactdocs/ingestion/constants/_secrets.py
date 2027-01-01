"""Constants of credentials and the GitHub App (the secret box is in ``exactdocs.bootstrap``)."""

import re
from collections.abc import Mapping
from datetime import timedelta
from types import MappingProxyType
from typing import Final

OPENSSH_MAGIC: Final[bytes] = b"openssh-key-v1\0"
"""How the binary body of an OpenSSH private key starts; its cipher name follows."""

TOKEN_MARGIN: Final[timedelta] = timedelta(minutes=5)
"""A kept token is replaced this long before GitHub ends it: a fetch may still be running."""
JWT_BACKDATE: Final[timedelta] = timedelta(seconds=60)
"""How far in the past the app's JWT is issued, against clock drift (GitHub's advice)."""
JWT_LIFETIME: Final[timedelta] = timedelta(minutes=9)
"""How long the app's JWT is valid: GitHub refuses more than ten minutes."""
READ_ATTEMPTS: Final[int] = 2
"""How often git reads when a token is refused or the repository turns out to have moved."""
API_ATTEMPTS: Final[int] = 2
"""How often a call is made when GitHub is unreachable, fails or limits the rate."""
API_RETRY_SECONDS: Final[float] = 1.0
"""The wait before the second attempt when GitHub names none."""
API_MAX_RETRY_SECONDS: Final[float] = 5.0
"""The longest wait GitHub may ask for that a call still sits out."""
API_TIMEOUT: Final[float] = 10.0
"""Seconds one call to GitHub may wait for a connection or for data."""
API_VERSION: Final[str] = "2022-11-28"
"""The version of GitHub's REST API the app speaks."""
MOVED_REPOSITORY: Final[re.Pattern[str]] = re.compile(r"/repositories/(\d+)/installation")
"""The end of the address GitHub redirects a renamed repository's lookup to: its ID."""

APP_INSTALLATIONS: Final[int] = 100
"""How many accounts of an app GitHub gives at once: its limit."""
APP_INSTALLATIONS_AT_ONCE: Final[int] = 10
"""How many of them are looked at side by side; a private app is on its owner's only."""
APP_REPOSITORIES: Final[int] = 100
"""How many repositories of an installation GitHub gives at once: its limit."""
APP_REPOSITORY_PAGES: Final[int] = 10
"""How many times it is asked for more of them."""

SETUP_LIFETIME: Final[timedelta] = timedelta(hours=1)
"""How long GitHub may take to send the browser back: its code is valid for an hour."""
SETUP_STATE_BYTES: Final[int] = 32
"""Random bytes of the ``state`` GitHub repeats."""
APP_NAME: Final[str] = "ExactDocs"
"""How the name GitHub's page proposes begins; the account the app belongs to follows."""
MAX_APP_NAME: Final[int] = 34
"""The longest name GitHub takes."""
APP_NAME_BYTES: Final[int] = 3
"""Random bytes of the ending of a name that is taken, or without an account, written in hex."""
APP_HOMEPAGE: Final[str] = "https://github.com/SirCypkowskyy/ExactDocs"
"""The homepage GitHub requires of every app."""
APP_DESCRIPTION: Final[str] = "Lets an ExactDocs server read the documentation it indexes."
"""What the app's page says."""
APP_PERMISSIONS: Final[Mapping[str, str]] = MappingProxyType({"contents": "read"})
"""All the app may do. GitHub adds the metadata permission itself."""
MAX_APP_KEY: Final[int] = 32768
"""Longest private key accepted, in characters."""
GITHUB_URL: Final[str] = "https://github.com"
"""The GitHub most apps are on; the only one known to be a GitHub before an app says so."""
