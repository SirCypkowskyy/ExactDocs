"""A stand-in GitHub Enterprise Server: git over HTTP and the REST calls a GitHub App makes.

One server on 127.0.0.1 answers both, git at ``/<owner>/<name>.git`` and the API at ``/api/v3``,
so ``base_url`` alone configures ExactDocs for it. It checks the app's JWT as GitHub does and
serves a private repository to the tokens issued for it. Its page for creating an app from a
manifest, ``/settings/apps/new``, has GitHub's button. Shared by pytest, behave and the e2e test.
"""

import base64
import contextlib
import functools
import html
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
from urllib.parse import parse_qs, urlencode, urlsplit

from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import RSAKey

from fixture_repo import _handler

PAGE = {"per_page": "30", "page": "1"}
"""What GitHub takes for these when the query does not say."""
CLIENT_ID = "Iv23liStandIn"
APP_NAME = "Docs reader"
APP_OWNER = "acme"
API = "/api/v3"
LONGEST_JWT = 600
"""Seconds between now and a JWT's end that GitHub accepts."""


@functools.cache
def _key() -> RSAKey:
    """One key pair per process: generating one takes a while."""
    return RSAKey.generate_key(2048)


type Reply = tuple[int, Mapping[str, str], Mapping[str, Any] | list[dict[str, Any]]]


def _page(found: list[dict[str, Any]], query: dict[str, list[str]]) -> list[dict[str, Any]]:
    """The page of a list that a query asks for."""
    size, page = (int(query.get(name, [default])[0]) for name, default in PAGE.items())
    return found[(page - 1) * size : page * size]


@dataclass(slots=True)
class FakeRepository:
    """A repository of the server, and the app's installation on it."""

    id: int
    installation: int | None
    """None: the app is not installed on it."""
    public: bool = False
    """Git reads it without asking for a token."""
    app: str = CLIENT_ID
    """The client ID of the app that is installed."""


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
    deleted: bool = False
    """The app was deleted: GitHub knows neither it nor its key."""
    owners: dict[str, str] = field(default_factory=lambda: {CLIENT_ID: APP_OWNER})
    """The account of every app, by client ID. They share the key pair; GitHub tells them apart by
    the client ID, and so does this server."""
    people: set[str] = field(default_factory=set)
    """The accounts that are no organizations."""
    suspended: set[int] = field(default_factory=set)
    """The installations someone paused."""
    taken: set[str] = field(default_factory=set)
    """The names of other people's apps, as in the address of their page."""
    limited: set[str] = field(default_factory=set)
    """The client IDs of the apps that asked too much: GitHub answers them later."""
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
    manifests: list[dict[str, Any]] = field(default_factory=list)
    """The manifest of every app someone was asked to create."""
    codes: set[str] = field(default_factory=set)
    """The codes of apps just created, not exchanged yet."""
    created: dict[str, str] = field(default_factory=dict)
    """The client ID of the app each code is for."""
    git_seen: list[tuple[str, str | None]] = field(default_factory=list)
    """The Host and Authorization headers of every git request."""

    @property
    def pem(self) -> str:
        """The private key as GitHub's ``.pem`` file holds it."""
        return self.key.as_pem(private=True).decode()

    @property
    def page(self) -> str:
        """The app's public page."""
        return f"{self.url}/apps/docs-reader"

    def settings(self) -> dict[str, str]:
        """The ``github_app`` section for this server."""
        return {"client_id": CLIENT_ID, "private_key": self.pem, "base_url": self.url}

    def clone_url(self, name: str) -> str:
        """The URL of ``owner/name``."""
        return f"{self.url}/{name}.git"

    def add_app(self, owner: str) -> str:
        """Register another account's app; its client ID."""
        client_id = f"Iv23li{owner}"
        self.owners[client_id] = owner
        return client_id

    def install(
        self, name: str, *, installation: int | None = 7, app: str = CLIENT_ID
    ) -> FakeRepository:
        """Create ``owner/name`` on the server, with the app installed on it (unless None).

        One with an app added here is a copy of ``acme/docs``, so that git reads it too.
        """
        if app != CLIENT_ID:
            shutil.copytree(self.root / "acme" / "docs", self.root / name)
        found = FakeRepository(id=1000 + len(self.repositories), installation=installation, app=app)
        self.repositories[name.lower()] = found
        self.moved.pop(name.lower(), None)  # a new repository takes an old name over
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

    def described(self, client_id: str = CLIENT_ID) -> dict[str, Any]:
        """What GitHub says of an app."""
        owner = self.owners[client_id]
        name = APP_NAME if client_id == CLIENT_ID else f"{owner} reader"
        slug = name.lower().replace(" ", "-")
        page = f"{self.url}/apps/{slug}"
        account = {"login": owner, "type": self.kind_of(owner)}
        return {"slug": slug, "name": name, "html_url": page, "owner": account}

    def kind_of(self, account: str) -> str:
        """Whether an account is a person's or an organization."""
        return "User" if account in self.people else "Organization"

    def create(self, manifest: str, state: str, organization: str = APP_OWNER) -> str:
        """Create the app someone confirmed; the address the browser goes back to."""
        self.manifests.append(json.loads(manifest))
        code = f"code-{len(self.manifests)}"
        self.deleted = False
        self.codes.add(code)
        self.created[code] = CLIENT_ID if organization == APP_OWNER else self.add_app(organization)
        back = self.manifests[-1]["redirect_url"]
        return f"{back}?{urlencode({'code': code, 'state': state})}"

    def new_app_page(
        self, form: dict[str, str], state: str, organization: str
    ) -> tuple[HTTPStatus, dict[str, str], bytes]:
        """GitHub's page: it shows a posted manifest, and its button creates the app."""
        if "confirmed" in form:
            return (
                HTTPStatus.FOUND,
                {"Location": self.create(form["manifest"], state, organization)},
                b"",
            )
        manifest = html.escape(form["manifest"], quote=True)
        page = (
            "<!doctype html><html lang='en'><title>Create GitHub App</title>"
            "<form method='post'>"
            f"<input type='hidden' name='manifest' value='{manifest}'>"
            "<button name='confirmed' value='1'>Create GitHub App</button></form></html>"
        )
        return HTTPStatus.OK, {"Content-Type": "text/html; charset=utf-8"}, page.encode()

    def _conversion(self, code: str) -> Reply:
        """Hand over a new app's key, once."""
        if code not in self.codes:
            return HTTPStatus.NOT_FOUND, {}, {"message": "Not Found"}
        self.codes.remove(code)
        secrets = {"client_secret": "client-s3cret", "webhook_secret": "webhook-s3cret"}
        client_id = self.created.get(code, CLIENT_ID)
        app = {**self.described(client_id), "client_id": client_id, "pem": self.pem, **secrets}
        return HTTPStatus.CREATED, {}, app

    def token_for_git(self, path: str, authorization: str | None) -> str | None:
        """The token git must send for a path; None for a public repository."""
        name = "/".join(path.lstrip("/").split("/")[:2]).split(".git")[0].lower()
        found = self.repositories.get(name)
        if found is not None and found.public:
            return None
        if found is not None and found.installation in self.suspended:
            return "another token"  # the ones it issued before read nothing either
        _, _, sent = base64.b64decode((authorization or "").removeprefix("Basic ")).partition(b":")
        opened = self.opens.get(sent.decode(), set())
        return sent.decode() if found is not None and found.id in opened else "another token"

    def answer(self, method: str, path: str, authorization: str, body: dict[str, Any]) -> Reply:
        """Answer one API call; of what the query asks for, only the page is looked at."""
        self.calls.append(f"{method} {path}")
        path, _, query = path.partition("?")
        if self.next:
            return self.next.popleft()
        if match := re.fullmatch(r"/app-manifests/([^/]+)/conversions", path):
            return self._conversion(match[1])
        if match := re.fullmatch(r"/users/([^/]+)", path):
            return HTTPStatus.OK, {}, {"login": match[1], "type": self.kind_of(match[1])}
        if path == "/installation/repositories":
            return self._opened(authorization.removeprefix("Bearer "), parse_qs(query))
        if match := re.fullmatch(r"/repos/([^/]+/[^/]+)", path):
            return self._repository(match[1].lower(), authorization.removeprefix("Bearer "))
        status, headers, found = self._to_an_app(path, authorization, body)
        return status, headers, _page(found, parse_qs(query)) if isinstance(found, list) else found

    def _to_an_app(self, path: str, authorization: str, body: dict[str, Any]) -> Reply:
        """Answer a call that needs an app's proof."""
        client_id = self._proven(authorization)
        if client_id in self.limited:
            return HTTPStatus.FORBIDDEN, {"x-ratelimit-remaining": "0"}, {"message": "Rate limit"}
        if client_id == CLIENT_ID and self.deleted:
            return HTTPStatus.NOT_FOUND, {}, {"message": "Integration not found"}
        if client_id is None:
            return HTTPStatus.UNAUTHORIZED, {}, {"message": "A JSON web token could not be decoded"}
        return self._to_the_app(client_id, path, body)

    def _to_the_app(self, client_id: str, path: str, body: dict[str, Any]) -> Reply:
        """Answer a call an app made with its own proof."""
        if path == "/app":
            return HTTPStatus.OK, {}, self.described(client_id)
        if path == "/app/installations":
            return HTTPStatus.OK, {}, self._installations(client_id)
        if match := re.fullmatch(r"/repos/([^/]+/[^/]+)/installation", path):
            return self._installation(client_id, match[1].lower())
        if match := re.fullmatch(r"/repositories/(\d+)/installation", path):
            names = [name for name, r in self.repositories.items() if r.id == int(match[1])]
            return self._installation(client_id, names[0] if names else "")
        match = re.fullmatch(r"/app/installations/(\d+)/access_tokens", path)
        return self._token(client_id, int(match[1]) if match else 0, body)

    def _proven(self, authorization: str) -> str | None:
        """The client ID of the app that signed the proof; None for a proof GitHub refuses."""
        public = RSAKey.import_key(self.key.as_pem(private=False))
        try:
            claims = jwt.decode(
                authorization.removeprefix("Bearer "), public, algorithms=["RS256"]
            ).claims
        except JoseError, ValueError:
            return None
        now = self.now().timestamp()
        good = claims["iat"] <= now < claims["exp"] <= now + LONGEST_JWT
        return claims["iss"] if good and claims["iss"] in self.owners else None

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

    def _opened(self, token: str, query: dict[str, list[str]]) -> Reply:
        """List a page of what an installation token opens."""
        if token not in self.opens:
            return HTTPStatus.UNAUTHORIZED, {}, {"message": "Bad credentials"}
        found = [
            {"id": r.id, "full_name": name, "private": not r.public}
            for name, r in self.repositories.items()
            if r.id in self.opens[token]
        ]
        more = {"total_count": len(found), "repositories": _page(found, query)}
        return HTTPStatus.OK, {}, more

    def _installations(self, client_id: str) -> list[dict[str, Any]]:
        """List where an app is installed: on its owner's account, or nowhere."""
        ids = {r.installation or 0 for r in self.repositories.values() if r.app == client_id} - {0}
        owner = self.owners[client_id]
        return [
            {
                "id": number,
                "account": {"login": owner, "type": self.kind_of(owner)},
                "html_url": self.installation_page(number, owner),
                "repository_selection": "selected",
                **self._paused(number),
            }
            for number in sorted(ids)
        ]

    def _installation(self, client_id: str, name: str) -> Reply:
        if name in self.moved:
            location = f"{self.url}{API}/repositories/{self.moved[name]}/installation"
            return HTTPStatus.MOVED_PERMANENTLY, {"Location": location}, {"message": "Moved"}
        found = self.repositories.get(name)
        if found is None or found.installation is None or found.app != client_id:
            return HTTPStatus.NOT_FOUND, {}, {"message": "Not Found"}
        page = self.installation_page(found.installation, name.split("/", maxsplit=1)[0])
        more = self._paused(found.installation)
        return HTTPStatus.OK, {}, {"id": found.installation, "html_url": page, **more}

    def installation_page(self, installation: int, owner: str = APP_OWNER) -> str:
        """Where the owner of an account changes, or resumes, one installation."""
        settings = "settings" if owner in self.people else f"organizations/{owner}/settings"
        return f"{self.url}/{settings}/installations/{installation}"

    def _paused(self, installation: int) -> dict[str, str | None]:
        """When someone paused an installation, as GitHub says it."""
        paused = installation in self.suspended
        return {"suspended_at": "2027-01-01T00:00:00Z" if paused else None}

    def _token(self, client_id: str, installation: int, body: dict[str, Any]) -> Reply:
        self.asked.append(body)
        mine = {
            name: r
            for name, r in self.repositories.items()
            if (r.app, r.installation) == (client_id, installation)
        }
        if not mine:
            return HTTPStatus.NOT_FOUND, {}, {"message": "Not Found"}
        if installation in self.suspended:
            return HTTPStatus.FORBIDDEN, {}, {"message": "This installation has been suspended"}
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


def _fields(encoded: str) -> dict[str, str]:
    """The fields of a form or a query string."""
    return {name: values[0] for name, values in parse_qs(encoded).items()}


def _send(
    handler: http.server.BaseHTTPRequestHandler,
    status: int,
    headers: Mapping[str, str],
    payload: bytes,
) -> None:
    """Send a whole answer."""
    handler.send_response(status)
    for name, value in headers.items():
        handler.send_header(name, value)
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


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

        def do_HEAD(self) -> None:  # ruff: ignore[non-lowercase-function-name]
            app.calls.append(f"HEAD {self.path}")
            taken = self.path.removeprefix("/apps/") in app.taken
            _send(self, HTTPStatus.OK if taken else HTTPStatus.NOT_FOUND, {}, b"")

        def do_POST(self) -> None:  # ruff: ignore[non-lowercase-function-name]
            size = int(self.headers.get("Content-Length") or 0)
            if self.path.startswith(API):
                self._api(json.loads(self.rfile.read(size) or b"{}"))
            elif urlsplit(self.path).path.endswith("/settings/apps/new"):
                self._new_app(_fields(self.rfile.read(size).decode()))
            else:
                super().do_POST()

        def _new_app(self, form: dict[str, str]) -> None:
            state = _fields(urlsplit(self.path).query)["state"]
            organization = re.match(r"/organizations/([^/]+)/", self.path)
            owner = organization[1] if organization else APP_OWNER
            _send(self, *app.new_app_page(form, state, owner))

        def _api(self, body: dict[str, Any]) -> None:
            status, headers, answer = app.answer(
                self.command,
                self.path.removeprefix(API),
                self.headers.get("Authorization", ""),
                body,
            )
            _send(self, status, headers, json.dumps(answer).encode())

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
