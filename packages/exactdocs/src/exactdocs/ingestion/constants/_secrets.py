"""Constants of credentials and the GitHub App (the secret box is in ``exactdocs.bootstrap``)."""

import re
from datetime import timedelta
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
