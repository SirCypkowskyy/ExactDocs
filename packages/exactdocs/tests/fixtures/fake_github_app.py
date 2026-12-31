"""A stand-in GitHub Enterprise Server: git over HTTP and the REST calls a GitHub App makes.

One server on 127.0.0.1 answers both, git at ``/<owner>/<name>.git`` and the API at ``/api/v3``,
so ``base_url`` alone configures ExactDocs for it. It checks the app's JWT as GitHub does and
serves a private repository to the tokens issued for it. Shared by pytest and behave.
"""

import base64
import contextlib
import functools
import http.server
import json
import re
import shutil
import threading
from collections import deque
from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Any

from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import RSAKey

from fixture_repo import _handler

CLIENT_ID = "Iv23liStandIn"
API = "/api/v3"
LONGEST_JWT = 600
"""Seconds between now and a JWT's end that GitHub accepts."""


@functools.cache
def _key() -> RSAKey:
    """One key pair per process: generating one takes a while."""
    return RSAKey.generate_key(2048)


type Reply = tuple[int, Mapping[str, str], Mapping[str, Any]]


@dataclass(slots=True)
class FakeRepository:
    """A repository of the server, and the app's installation on it."""

    id: int
    installation: int | None
    """None: the app is not installed on it."""
    public: bool = False
    """Git reads it without asking for a token."""


@dataclass(slots=True)
class FakeGitHubApp:
    """What the server knows, what it was asked, and what it answers next."""

    root: Path
    """The repositories, as ``<owner>/<name>``."""
    url: str = ""
    """The server's address: ``base_url``."""
    key: RSAKey = field(default_factory=_key)
    """The app's key pair."""
    repositories: dict[str, FakeRepository] = field(default_factory=dict)
    """By ``owner/name``, lower-case."""
    moved: dict[str, int] = field(default_factory=dict)
    """Old names of renamed repositories, and their IDs."""
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    """The server's time."""
    lifetime: timedelta = timedelta(hours=1)
    """How long an issued token lasts."""
    issued: list[str] = field(default_factory=list)
    """Every token issued."""
    opens: dict[str, set[int]] = field(default_factory=dict)
    """The repositories each token still valid opens, by ID."""
    asked: list[dict[str, Any]] = field(default_factory=list)
    """The body of every request for a token."""
    calls: list[str] = field(default_factory=list)
    """Every API call, as ``METHOD path`` without the prefix."""
    next: deque[Reply] = field(default_factory=deque)
    """Answers given to the next calls in place of the real ones."""
    git_seen: list[tuple[str, str | None]] = field(default_factory=list)
    """The Host and Authorization headers of every git request."""

    @property
    def pem(self) -> str:
        """The private key as GitHub's ``.pem`` file holds it."""
        return self.key.as_pem(private=True).decode()

    def settings(self) -> dict[str, str]:
        """The ``github_app`` section for this server."""
        return {"client_id": CLIENT_ID, "private_key": self.pem, "base_url": self.url}

    def clone_url(self, name: str) -> str:
        """The URL of ``owner/name``."""
        return f"{self.url}/{name}.git"

    def install(self, name: str, *, installation: int | None = 7) -> FakeRepository:
        """Create ``owner/name`` on the server, with the app installed on it (unless None)."""
        found = FakeRepository(id=1000 + len(self.repositories), installation=installation)
        self.repositories[name.lower()] = found
        return found

    def uninstall(self, name: str) -> None:
        """Remove the app from ``owner/name``; GitHub revokes its tokens."""
        self.repositories[name.lower()].installation = None
        self.opens.clear()

    def rename(self, old: str, new: str) -> None:
        """Rename ``owner/name``; its ID stays."""
        moved = self.repositories.pop(old)
        self.repositories[new] = moved
        self.moved[old] = moved.id
        if (self.root / old).exists():
            (self.root / old).rename(self.root / new)

    def token_for_git(self, path: str, authorization: str | None) -> str | None:
        """The token git must send for a path; None for a public repository."""
        name = "/".join(path.lstrip("/").split("/")[:2]).split(".git")[0].lower()
        found = self.repositories.get(name)
        if found is not None and found.public:
            return None
        _, _, sent = base64.b64decode((authorization or "").removeprefix("Basic ")).partition(b":")
        opened = self.opens.get(sent.decode(), set())
        return sent.decode() if found is not None and found.id in opened else "another token"

    def answer(self, method: str, path: str, authorization: str, body: dict[str, Any]) -> Reply:
        """Answer one API call."""
        self.calls.append(f"{method} {path}")
        if self.next:
            return self.next.popleft()
        if match := re.fullmatch(r"/repos/([^/]+/[^/]+)", path):
            return self._repository(match[1].lower(), authorization.removeprefix("Bearer "))
        if not self._proves_the_app(authorization):
            return HTTPStatus.UNAUTHORIZED, {}, {"message": "A JSON web token could not be decoded"}
        if match := re.fullmatch(r"/repos/([^/]+/[^/]+)/installation", path):
            return self._installation(match[1].lower())
        if match := re.fullmatch(r"/repositories/(\d+)/installation", path):
            names = [name for name, r in self.repositories.items() if r.id == int(match[1])]
            return self._installation(names[0])
        match = re.fullmatch(r"/app/installations/(\d+)/access_tokens", path)
        return self._token(int(match[1]) if match else 0, body)

    def _proves_the_app(self, authorization: str) -> bool:
        public = RSAKey.import_key(self.key.as_pem(private=False))
        try:
            claims = jwt.decode(
                authorization.removeprefix("Bearer "), public, algorithms=["RS256"]
            ).claims
        except JoseError, ValueError:
            return False
        now = self.now().timestamp()
        return (
            claims["iss"] == CLIENT_ID and claims["iat"] <= now < claims["exp"] <= now + LONGEST_JWT
        )

    def _repository(self, name: str, token: str) -> Reply:
        """Describe a repository to an installation token that may see it."""
        if token not in self.opens:
            return HTTPStatus.UNAUTHORIZED, {}, {"message": "Bad credentials"}
        if name in self.moved:
            location = f"{self.url}{API}/repositories/{self.moved[name]}"
            return HTTPStatus.MOVED_PERMANENTLY, {"Location": location}, {"message": "Moved"}
        found = self.repositories.get(name)
        if found is None or not (found.public or found.id in self.opens[token]):
            return HTTPStatus.NOT_FOUND, {}, {"message": "Not Found"}
        return HTTPStatus.OK, {}, {"id": found.id, "full_name": name}

    def _installation(self, name: str) -> Reply:
        if name in self.moved:
            location = f"{self.url}{API}/repositories/{self.moved[name]}/installation"
            return HTTPStatus.MOVED_PERMANENTLY, {"Location": location}, {"message": "Moved"}
        found = self.repositories.get(name)
        if found is None or found.installation is None:
            return HTTPStatus.NOT_FOUND, {}, {"message": "Not Found"}
        return HTTPStatus.OK, {}, {"id": found.installation}

    def _token(self, installation: int, body: dict[str, Any]) -> Reply:
        self.asked.append(body)
        mine = {n: r for n, r in self.repositories.items() if r.installation == installation}
        if not mine:
            return HTTPStatus.NOT_FOUND, {}, {"message": "Not Found"}
        names, ids = body.get("repositories"), body.get("repository_ids")
        chosen = {
            name: r
            for name, r in mine.items()
            if (names is None and ids is None)
            or name.split("/")[1] in [n.lower() for n in names or []]
            or r.id in (ids or [])
        }
        if not chosen:
            return HTTPStatus.UNPROCESSABLE_ENTITY, {}, {"message": "Not accessible"}
        token = f"ghs_{len(self.issued)}_" + "x" * 900  # longer than the classic 40 characters
        self.issued.append(token)
        self.opens[token] = {r.id for r in chosen.values()}
        expires = (self.now() + self.lifetime).strftime("%Y-%m-%dT%H:%M:%SZ")
        return (
            HTTPStatus.CREATED,
            {},
            {
                "token": token,
                "expires_at": expires,
                "permissions": body.get("permissions"),
                "repositories": [{"id": r.id, "full_name": n} for n, r in chosen.items()],
            },
        )


def github_handler(app: FakeGitHubApp) -> type[http.server.BaseHTTPRequestHandler]:
    """The handler of the stand-in: the API under ``/api/v3``, git everywhere else."""

    request = threading.local()
    """What the thread's request asks for: the git handler's ``token`` takes no argument."""
    git_handler: Any = _handler(
        app.root,
        token=lambda: app.token_for_git(request.path, request.authorization),
        seen=app.git_seen,
    )

    class GitHubHandler(git_handler):
        def _cgi(self, body: bytes) -> None:
            request.path, request.authorization = self.path, self.headers.get("Authorization")
            super()._cgi(body)

        def do_GET(self) -> None:  # ruff: ignore[non-lowercase-function-name]
            if self.path.startswith(API):
                self._api({})
            else:
                super().do_GET()

        def do_POST(self) -> None:  # ruff: ignore[non-lowercase-function-name]
            if self.path.startswith(API):
                size = int(self.headers.get("Content-Length", 0))
                self._api(json.loads(self.rfile.read(size)))
            else:
                super().do_POST()

        def _api(self, body: dict[str, Any]) -> None:
            status, headers, answer = app.answer(
                self.command,
                self.path.removeprefix(API),
                self.headers.get("Authorization", ""),
                body,
            )
            payload = json.dumps(answer).encode()
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return GitHubHandler


@contextlib.contextmanager
def fake_github_app(source: Path | None, root: Path) -> Generator[FakeGitHubApp]:
    """Serve copies of the fixture repository as ``acme/docs`` (app installed) and ``acme/secret``.

    Without a ``source`` only the API answers.

    Yields:
        The server; the app is on ``acme/docs`` only.
    """
    app = FakeGitHubApp(root=root)
    if source is not None:
        for name in ("acme/docs", "acme/secret"):
            shutil.copytree(source, root / name)
    app.install("acme/docs")
    app.install("acme/secret", installation=None)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), github_handler(app))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    app.url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        yield app
    finally:
        server.shutdown()
        server.server_close()
