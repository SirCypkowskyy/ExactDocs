"""The order of the sign-in providers' checks: which one refuses first, and what is never asked.

Every check has its own test beside this file. Here an answer fails several checks at once, so a
check that moved behind another one, or behind a request, shows.
"""

import json
import logging
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from exactdocs.identity.adapters.driven.github import GithubProvider
from exactdocs.identity.adapters.driven.oauth2 import OAuth2Provider
from exactdocs.identity.adapters.driven.oidc import OidcProvider
from exactdocs.identity.errors import (
    ExternalSignInFailedError,
    GithubAccessDeniedError,
    ProviderAccessRevokedError,
    ProviderUnavailableError,
)
from exactdocs_kernel import SystemClock
from fake_github import FakeGithub
from fake_oidc import CLIENT_ID, CLIENT_SECRET, ISSUER, FakeIssuer, signed_by_stranger

REDIRECT = "https://docs.example.com/callback"
TENANT = "11111111-2222-3333-4444-555555555555"
TEMPLATE = f"{ISSUER}/{{tenantid}}/v2.0"


class Recorder(httpx2.AsyncBaseTransport):
    """Hands every request on and keeps its path."""

    def __init__(self, inner: httpx2.AsyncBaseTransport) -> None:
        self.inner = inner
        self.paths: list[str] = []

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        self.paths.append(request.url.path)
        return await self.inner.handle_async_request(request)


def scripted(answers: dict[str, httpx2.Response]) -> Recorder:
    """A provider that answers each path with a fixed response."""
    return Recorder(httpx2.MockTransport(lambda request: answers[request.url.path]))


# ---------------------------------------------------------------- OpenID Connect


def oidc(transport: httpx2.AsyncBaseTransport, issuer: str = ISSUER) -> OidcProvider:
    return OidcProvider(
        issuer=issuer,
        discovery_url=f"{ISSUER}/.well-known/openid-configuration",
        client_id=CLIENT_ID,
        client_secret=lambda: CLIENT_SECRET,
        redirect_uri=REDIRECT,
        scopes=("openid",),
        client=httpx2.AsyncClient(transport=transport),
        clock=SystemClock(),
    )


async def oidc_sign_in(provider: OidcProvider, issuer: FakeIssuer) -> Any:
    url = await provider.authorization_url(state="s", nonce="n", code_verifier="v" * 64)
    code = parse_qs(urlsplit(issuer.authorize(url, "u-1")).query)["code"][0]
    return await provider.exchange(code=code, code_verifier="v" * 64, nonce="n")


ID_TOKEN_FAULTS: list[tuple[str, dict[str, Any], str]] = [
    ("signature", {}, "ID token refused (BadSignatureError)"),
    ("times", {"exp": "soon"}, "ID token refused (exp is not an integer)"),
    ("tenant", {"tid": "contoso"}, "ID token refused (no tenant ID)"),
    ("nonce", {"nonce": "another"}, "ID token refused (InvalidClaimError)"),
    ("azp", {"azp": "another"}, "ID token refused (azp is not this client)"),
]
"""A fault for each check of an ID token, in the order of the checks, and what the log says."""


@pytest.mark.parametrize("first", range(len(ID_TOKEN_FAULTS)), ids=[f[0] for f in ID_TOKEN_FAULTS])
async def test_an_id_token_is_refused_by_the_first_check_it_fails(
    caplog: pytest.LogCaptureFixture, first: int
) -> None:
    """The token has this fault and every later one. Userinfo is not asked about any of them."""
    caplog.set_level(logging.INFO)
    issuer = FakeIssuer(discovered_issuer=TEMPLATE, token_issuer=TEMPLATE, groups_in_id_token=False)
    issuer.add_user("u-1", "alice", tenant=TENANT)
    faults = ID_TOKEN_FAULTS[first:]

    def tamper(header: dict[str, Any], claims: dict[str, Any]) -> str | None:
        for _, changes, _ in faults:
            claims.update(changes)
        return signed_by_stranger(header, claims) if faults[0][0] == "signature" else None

    issuer.tamper = tamper
    recorder = Recorder(issuer.transport())

    with pytest.raises(ExternalSignInFailedError):
        await oidc_sign_in(oidc(recorder, TEMPLATE), issuer)

    refusals = [r.getMessage() for r in caplog.records if "refused" in r.getMessage()]
    assert refusals == [f"OIDC {TEMPLATE}: {faults[0][2]}"]
    assert recorder.paths == ["/.well-known/openid-configuration", "/token", "/jwks"]


async def test_a_sign_in_asks_for_tokens_then_keys_then_userinfo() -> None:
    issuer = FakeIssuer(groups_in_id_token=False)
    issuer.add_user("u-1", "alice", groups=["payments"])
    recorder = Recorder(issuer.transport())

    grant = await oidc_sign_in(oidc(recorder), issuer)

    assert grant.claims.groups == {"payments"}
    assert recorder.paths == ["/.well-known/openid-configuration", "/token", "/jwks", "/userinfo"]


async def test_a_refused_code_is_refused_whatever_else_the_answer_holds() -> None:
    issuer = FakeIssuer()
    token = issuer.id_token(issuer.add_user("u-1", "alice"), nonce="n")
    recorder = scripted(
        {
            "/.well-known/openid-configuration": httpx2.Response(200, json=discovery()),
            "/token": httpx2.Response(400, json={"error": "invalid_grant", "id_token": token}),
        }
    )

    with pytest.raises(ExternalSignInFailedError):
        await oidc(recorder).exchange(code="c", code_verifier="v" * 64, nonce="n")

    assert recorder.paths == ["/.well-known/openid-configuration", "/token"]


async def test_a_refresh_compares_userinfo_with_the_token_before_the_account(
    caplog: pytest.LogCaptureFixture,
) -> None:
    issuer = FakeIssuer(groups_in_id_token=False)
    issuer.add_user("u-1", "alice")
    provider = oidc(issuer.transport())
    grant = await oidc_sign_in(provider, issuer)

    with pytest.raises(ExternalSignInFailedError):
        await provider.refresh(grant.refresh_token, subject="u-9")
    issuer.userinfo_subject = "u-2"
    with pytest.raises(ExternalSignInFailedError):
        await provider.refresh(grant.refresh_token, subject="u-9")

    assert [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING] == [
        f"OIDC {ISSUER} refreshed the claims of another subject",
        f"OIDC {ISSUER} userinfo describes another subject",
    ]


def discovery(**changes: Any) -> dict[str, Any]:
    return {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/authorize",
        "token_endpoint": f"{ISSUER}/token",
        "jwks_uri": f"{ISSUER}/jwks",
        **changes,
    }


DISCOVERY_FAULTS: list[tuple[str, dict[str, Any], str]] = [
    ("status", {}, "discovery answered 404"),
    ("issuer", {"issuer": "https://evil.example"}, "discovery names another issuer"),
    (
        "endpoint",
        {"jwks_uri": "http://idp.example.com/jwks"},
        "discovery lacks an endpoint, or one is not HTTPS",
    ),
    (
        "algorithms",
        {"id_token_signing_alg_values_supported": ["HS256"]},
        "no asymmetric ID token algorithm advertised",
    ),
]
"""A fault for each check of the discovery document, in the order of the checks."""


@pytest.mark.parametrize(
    "first", range(len(DISCOVERY_FAULTS)), ids=[f[0] for f in DISCOVERY_FAULTS]
)
async def test_a_discovery_is_refused_by_the_first_check_it_fails(
    caplog: pytest.LogCaptureFixture, first: int
) -> None:
    faults = DISCOVERY_FAULTS[first:]
    document = discovery(**{k: v for _, changes, _ in faults for k, v in changes.items()})
    status = 404 if faults[0][0] == "status" else 200
    recorder = scripted(
        {"/.well-known/openid-configuration": httpx2.Response(status, json=document)}
    )

    with pytest.raises(ProviderUnavailableError):
        await oidc(recorder).authorization_url(state="s", nonce="n", code_verifier="v" * 64)

    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings == [f"OIDC {ISSUER}: {faults[0][2]}"]


# ---------------------------------------------------------------- GitHub


def github(
    transport: httpx2.AsyncBaseTransport,
    *,
    allowed_orgs: tuple[str, ...] = ("zeta",),
    rules: tuple[set[str], set[str]] = (set(), set()),
) -> GithubProvider:
    async def watched() -> tuple[frozenset[str], frozenset[str]]:
        return frozenset(rules[0]), frozenset(rules[1])

    return GithubProvider(
        base_url="https://github.example.com",
        api_url="https://github.example.com/api/v3",
        client_id=CLIENT_ID,
        client_secret=lambda: CLIENT_SECRET,
        redirect_uri=REDIRECT,
        allowed_orgs=allowed_orgs,
        allowed_teams=("acme/docs-readers",),
        client=httpx2.AsyncClient(transport=transport),
        watched=watched,
    )


@pytest.fixture
def fake() -> FakeGithub:
    fake = FakeGithub(issuer="https://github.example.com")
    fake.add_user("123", "alice")
    fake.access_tokens["token"] = "123"
    return fake


def asked(recorder: Recorder) -> list[str]:
    return [path.removeprefix("/api/v3") for path in recorder.paths]


async def test_github_reads_the_person_the_filters_the_rules_and_then_the_teams(
    fake: FakeGithub,
) -> None:
    fake.orgs |= {"beta", "zeta"}
    fake.fallback_active = True
    recorder = Recorder(fake.transport())
    provider = github(recorder, rules=({"beta"}, {"beta/writers", "acme/admins"}))

    claims = await provider.verify_id_token("token")

    assert claims.groups == {"github:acme/docs-readers", "github:beta"}
    assert asked(recorder) == [
        "/user",
        "/user/memberships/orgs/acme",
        "/user/memberships/orgs/zeta",
        "/user/memberships/orgs/beta",
        "/user/teams",
        "/orgs/acme/teams/admins/memberships/alice",
        "/orgs/beta/teams/writers/memberships/alice",
    ]


async def test_a_malformed_github_person_is_refused_before_any_membership(
    fake: FakeGithub,
) -> None:
    fake.numeric_id = 0
    fake.restricted = "app"
    recorder = Recorder(fake.transport())

    with pytest.raises(ExternalSignInFailedError):
        await github(recorder).verify_id_token("token")

    assert asked(recorder) == ["/user"]


async def test_a_github_person_outside_the_organizations_is_refused_before_teams_and_rules(
    fake: FakeGithub,
) -> None:
    fake.orgs = {"beta"}
    recorder = Recorder(fake.transport())

    with pytest.raises(GithubAccessDeniedError, match="not a member of an allowed organization"):
        await github(recorder, rules=({"beta"}, set())).verify_id_token("token")

    assert asked(recorder) == [
        "/user",
        "/user/memberships/orgs/acme",
        "/user/memberships/orgs/zeta",
    ]


async def test_a_github_refresh_checks_the_memberships_before_the_account(
    fake: FakeGithub,
) -> None:
    fake.orgs.clear()

    with pytest.raises(GithubAccessDeniedError):
        await github(fake.transport()).refresh("token", subject="456")


@pytest.mark.parametrize(
    ("headers", "error", "message"),
    [
        (
            {"retry-after": "60", "x-github-sso": "required; url=https://github.example.com"},
            ProviderUnavailableError,
            None,
        ),
        (
            {"x-github-sso": "required; url=https://github.example.com"},
            GithubAccessDeniedError,
            "authorize SSO for acme",
        ),
        ({}, GithubAccessDeniedError, "organization acme has not approved this app"),
    ],
    ids=["rate limit", "sso", "app restrictions"],
)
async def test_a_github_refusal_is_a_rate_limit_then_sso_then_app_restrictions(
    headers: dict[str, str], error: type[Exception], message: str | None
) -> None:
    recorder = scripted(
        {
            "/api/v3/user": httpx2.Response(200, json={"id": 123, "login": "alice"}),
            "/api/v3/user/memberships/orgs/acme": httpx2.Response(
                403, headers=headers, json={"message": "OAuth App access restrictions"}
            ),
        }
    )

    with pytest.raises(error, match=message):
        await github(recorder).verify_id_token("token")


async def test_github_refuses_an_answer_with_an_error_even_with_a_token() -> None:
    recorder = scripted(
        {
            "/login/oauth/access_token": httpx2.Response(
                200, json={"error": "bad_verification_code", "access_token": "token"}
            )
        }
    )

    with pytest.raises(ExternalSignInFailedError):
        await github(recorder).exchange(code="c", code_verifier="v" * 64, nonce="n")

    assert recorder.paths == ["/login/oauth/access_token"]


# ---------------------------------------------------------------- OAuth2


def oauth2(transport: httpx2.AsyncBaseTransport) -> OAuth2Provider:
    return OAuth2Provider(
        issuer=ISSUER,
        authorization_endpoint=f"{ISSUER}/authorize",
        token_endpoint=f"{ISSUER}/token",
        userinfo_endpoint=f"{ISSUER}/userinfo",
        client_id=CLIENT_ID,
        client_secret=lambda: CLIENT_SECRET,
        redirect_uri=REDIRECT,
        scopes=("offline_access",),
        client=httpx2.AsyncClient(transport=transport),
    )


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (400, {"error": "invalid_grant", "access_token": "a"}, ProviderAccessRevokedError),
        (200, {"error": "invalid_grant", "access_token": "a"}, ProviderAccessRevokedError),
        (200, {"error": "server_error", "access_token": "a"}, ProviderUnavailableError),
        (200, {}, ExternalSignInFailedError),
    ],
    ids=["revoked", "revoked with 200", "another error with 200", "no token"],
)
async def test_an_oauth2_refresh_is_judged_before_userinfo_is_asked(
    status: int, body: dict[str, str], error: type[Exception]
) -> None:
    recorder = scripted({"/token": httpx2.Response(status, json=body)})

    with pytest.raises(error):
        await oauth2(recorder).refresh("old", subject="u-1")

    assert recorder.paths == ["/token"]


@pytest.mark.parametrize("body", [{"error": "invalid_grant", "access_token": "a"}, {}])
async def test_an_oauth2_code_is_judged_before_userinfo_is_asked(body: dict[str, str]) -> None:
    recorder = scripted({"/token": httpx2.Response(200, json=body)})

    with pytest.raises(ExternalSignInFailedError):
        await oauth2(recorder).exchange(code="c", code_verifier="v" * 64, nonce="n")

    assert recorder.paths == ["/token"]


@pytest.mark.parametrize(
    ("status", "error"),
    [(401, ProviderAccessRevokedError), (500, ProviderUnavailableError)],
)
async def test_oauth2_userinfo_is_judged_by_its_status_before_its_subject(
    status: int, error: type[Exception]
) -> None:
    recorder = scripted({"/userinfo": httpx2.Response(status, content=json.dumps({"sub": ""}))})

    with pytest.raises(error):
        await oauth2(recorder).verify_id_token("access")
