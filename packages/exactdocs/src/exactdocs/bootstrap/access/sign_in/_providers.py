"""The identity providers, their policies and their HTTP client, built from the settings."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from types import MappingProxyType

import httpx2

from exactdocs.bootstrap.access.constants import GOOGLE_AUTHORIZATION_PARAMS
from exactdocs.bootstrap.access.sign_in._settings import (
    client_secret_reader,
    configured_rules,
    provider_icon,
)
from exactdocs.bootstrap.network.outbound import routed_transport
from exactdocs.bootstrap.serving.constants import V1_PREFIX
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.adapters.driven.cloudflare_access import CloudflareAccessVerifier
from exactdocs.identity.adapters.driven.github import GithubProvider, github_api_url
from exactdocs.identity.adapters.driven.oauth2 import OAuth2ClaimNames, OAuth2Provider
from exactdocs.identity.adapters.driven.oidc import OidcClaimNames, OidcProvider
from exactdocs.identity.constants import OIDC_TIMEOUT
from exactdocs.identity.models import (
    AccessPolicy,
    BuiltInIcon,
    SignInPolicy,
    Username,
    github_rule_targets,
)
from exactdocs.identity.ports.driven import RoleRuleRepository, SignInProvider
from exactdocs_kernel import Clock, OutboundNetwork


@dataclass(frozen=True, slots=True, kw_only=True)
class SignInStandIns:
    """What tests put in place of the identity domain's time and its providers' network."""

    clock: Clock | None = None
    """The identity domain's time (sessions, sign-in attempts, revalidation)."""
    transport: httpx2.AsyncBaseTransport | None = None
    """Carries the calls to the identity providers (an in-process fake issuer)."""


def sign_in_client(
    transport: httpx2.AsyncBaseTransport | None = None, network: OutboundNetwork | None = None
) -> httpx2.AsyncClient:
    """Return the HTTP client every identity provider is called through.

    It follows the outbound settings (#538): an IdP is often reached through the corporate
    proxy, an internal one directly through ``NO_PROXY``, and a company CA may sign either.
    Discovery, the token, user-info and JWKS calls all go through it; redirects are never
    followed, and a failure on the way through the proxy names the proxy and the host.

    Args:
        transport: Replaces the network (tests: an in-process fake issuer).
        network: The outbound settings; direct, with the system's trust, when None.

    Returns:
        The client; the caller closes it.
    """
    if transport is None:
        transport = routed_transport(network or OutboundNetwork())
    return httpx2.AsyncClient(
        timeout=OIDC_TIMEOUT, transport=transport, follow_redirects=False, trust_env=False
    )


def sign_in_providers(
    settings: Settings,
    client: httpx2.AsyncClient,
    clock: Clock,
    rules: RoleRuleRepository | None = None,
) -> tuple[dict[str, SignInProvider], dict[str, SignInPolicy]]:
    """Build the configured identity providers and their policies, by name.

    Args:
        settings: The runtime configuration (``auth.providers`` and ``public_url``).
        client: The HTTP client the providers are called through.
        clock: The current time.
        rules: The stored role rules, whose GitHub organizations and teams a GitHub provider
            checks too; ``None`` for the configured ones only.

    Returns:
        The providers and their policies, under the same names.
    """
    providers: dict[str, SignInProvider] = {}
    policies: dict[str, SignInPolicy] = {}
    for name, config in settings.auth.providers.items():
        icon = config.built_in_icon
        policies[name] = SignInPolicy(
            name=name,
            display_name=config.display_name or name,
            allowed_groups=frozenset(config.allowed_groups),
            allow_any_user=config.admits_anyone,
            admin_groups=frozenset(config.admin_groups),
            group_prefix=config.group_prefix,
            revalidate_every=timedelta(minutes=config.revalidate_minutes),
            grace=timedelta(minutes=config.revalidate_grace_minutes),
            auto_create_users=config.creates_accounts,
            icon=None if icon is None else BuiltInIcon(icon),
            icon_file=None if config.icon_file is None else provider_icon(name, config.icon_file),
            github=config.kind == "github",
            reads_roles=config.role_claim is not None,
            rules=configured_rules(name, config),
            configured_rules_only=config.configured_rules_only,
        )
        if config.protocol == "github":
            providers[name] = GithubProvider(
                base_url=config.base_url.rstrip("/"),
                api_url=github_api_url(config.base_url, config.api_url),
                client_id=config.client_id,
                client_secret=client_secret_reader(name, config),
                redirect_uri=f"{settings.public_url}{V1_PREFIX}/auth/{name}/callback",
                allowed_orgs=tuple(config.allowed_orgs),
                allowed_teams=tuple(config.allowed_teams),
                client=client,
                watched=_github_watch(policies[name], rules),
            )
            continue
        if config.protocol == "oauth2":
            providers[name] = OAuth2Provider(
                issuer=config.issuer,
                authorization_endpoint=config.authorization_url or "",
                token_endpoint=config.token_url or "",
                userinfo_endpoint=config.userinfo_url or "",
                client_id=config.client_id,
                client_secret=client_secret_reader(name, config),
                redirect_uri=f"{settings.public_url}{V1_PREFIX}/auth/{name}/callback",
                scopes=tuple(config.scopes),
                claims=OAuth2ClaimNames(
                    subject=config.subject_claim,
                    username=config.username_claim,
                    email=config.email_claim,
                    groups=config.groups_claim,
                    roles=config.role_claim,
                ),
                client_auth_method=config.client_auth_method,
                client=client,
            )
            continue
        providers[name] = OidcProvider(
            issuer=config.issuer,
            client_id=config.client_id,
            client_secret=client_secret_reader(name, config),
            redirect_uri=f"{settings.public_url}{V1_PREFIX}/auth/{name}/callback",
            scopes=tuple(config.scopes),
            claims=OidcClaimNames(
                username=config.username_claim,
                email=config.email_claim,
                groups=config.groups_claim,
                roles=config.role_claim,
            ),
            client=client,
            clock=clock,
            discovery_url=config.discovery_url,
            authorization_params=GOOGLE_AUTHORIZATION_PARAMS if config.kind == "google" else {},
        )
    return providers, policies


def _github_watch(
    policy: SignInPolicy, rules: RoleRuleRepository | None
) -> Callable[[], Awaitable[tuple[frozenset[str], frozenset[str]]]]:
    """Return what tells a GitHub provider which organizations and teams the rules name.

    Args:
        policy: The provider's policy, with its configured rules.
        rules: The stored rules; ``None`` for none.

    Returns:
        A function giving the organizations and teams, case folded, read at every check.
    """

    async def watched() -> tuple[frozenset[str], frozenset[str]]:
        """Read the rules in force for this provider.

        Returns:
            Their organizations and teams.
        """
        stored = [] if rules is None or policy.configured_rules_only else await rules.stored()
        return github_rule_targets([*policy.rules, *stored], policy.name)

    return watched


def cloudflare_access(
    settings: Settings, client: httpx2.AsyncClient, clock: Clock
) -> tuple[CloudflareAccessVerifier, AccessPolicy] | None:
    """Build the Cloudflare Access verifier and policy, when ``[auth.cloudflare_access]`` is set.

    Args:
        settings: The runtime configuration.
        client: The HTTP client the team's certs are fetched through.
        clock: The current time.

    Returns:
        The verifier and the policy; ``None`` while Access is not configured.
    """
    config = settings.auth.cloudflare_access
    if config is None:
        return None
    policy = AccessPolicy(
        team_domain=config.team_domain,
        admin_emails=frozenset(config.admin_emails),
        auto_create_users=config.auto_create_users,
        service_tokens=MappingProxyType(
            {client_id: Username(name) for client_id, name in config.service_tokens.items()}
        ),
    )
    verifier = CloudflareAccessVerifier(
        team_domain=policy.team_domain,
        audiences=frozenset(config.audience),
        client=client,
        clock=clock,
    )
    return verifier, policy
