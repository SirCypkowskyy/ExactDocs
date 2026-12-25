"""``GithubMemberships``: organizations before teams, filters before rules."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from urllib.parse import quote

from exactdocs.identity.adapters.driven.github._answers import active_membership, member
from exactdocs.identity.adapters.driven.github._api import GithubApi
from exactdocs.identity.constants import GITHUB_MAX_TEAM_PAGES
from exactdocs.identity.errors import GithubAccessDeniedError, ProviderUnavailableError


@dataclass(frozen=True, slots=True, kw_only=True)
class GithubMemberships(GithubApi):
    """Which organizations and teams admit a person, and the groups they give."""

    allowed_orgs: tuple[str, ...]
    """Organizations with active membership that can admit a person."""
    allowed_teams: tuple[str, ...]
    """Teams in org/slug form; at least one is mandatory when configured."""
    watched: Callable[[], Awaitable[tuple[frozenset[str], frozenset[str]]]] | None = field(
        default=None, repr=False
    )
    """The organizations and ``org/team`` names role rules name (case folded), read at every
    check; their active memberships become groups without deciding admission."""

    async def _active_orgs(self, token: str) -> set[str]:
        """Check all organization filters, including organizations of allowed teams.

        Args:
            token: The verified user's access token.

        Returns:
            The active organizations, case folded.

        Raises:
            ProviderUnavailableError: An organization response cannot be read.
            GithubAccessDeniedError: No configured organization is active.
        """
        orgs = set(self.allowed_orgs) | {team.split("/", 1)[0] for team in self.allowed_teams}
        active: set[str] = set()
        # This must precede /user/teams: that endpoint silently omits restricted organizations.
        for org in sorted(orgs):
            status, _, membership = await self._get(
                f"/user/memberships/orgs/{quote(org, safe='')}", token, org=org
            )
            if status == HTTPStatus.OK and active_membership(membership):
                active.add(org.casefold())
            elif status not in {HTTPStatus.OK, HTTPStatus.NOT_FOUND}:
                raise ProviderUnavailableError
        if orgs and not active:
            message = "not a member of an allowed organization"
            raise GithubAccessDeniedError(message, refusal_code="github_org_required")
        return active

    async def _membership_groups(self, token: str, login: str) -> frozenset[str]:
        """Check organization admission before teams and map configured memberships.

        The filters (``allowed_orgs``, ``allowed_teams``) decide admission. Organizations and
        teams that role rules name only add groups: a restriction there means no group, never
        a refusal.

        Args:
            token: The verified user's access token.
            login: The current login for fallback membership calls.

        Returns:
            Verified groups: ``github:<org>`` for organizations rules name, and
            ``github:<org>/<team>`` for allowed teams and teams rules name.

        Raises:
            GithubAccessDeniedError: No configured membership admits the user.
        """
        active = await self._active_orgs(token)
        rule_orgs, rule_teams = (
            (frozenset(), frozenset()) if self.watched is None else await self.watched()
        )
        filters = {org.casefold() for org in self.allowed_orgs} | {
            team.split("/", 1)[0].casefold() for team in self.allowed_teams
        }
        wanted = rule_orgs | {team.split("/", 1)[0] for team in rule_teams}
        active |= await self._rule_orgs(token, wanted - filters)
        groups = {f"github:{org}" for org in rule_orgs if org in active}
        found = await self._listed_teams(token, rule_teams)
        if self.allowed_teams:
            allowed = {
                f"github:{team}"
                for team in self.allowed_teams
                if team.split("/", 1)[0].casefold() in active
                and await self._in_team(token, login, team, found, admits=True)
            }
            if not allowed:
                message = "not a member of an allowed team"
                raise GithubAccessDeniedError(message, refusal_code="github_team_required")
            groups |= allowed
        named = {team.casefold() for team in self.allowed_teams}
        for team in sorted(rule_teams - named):
            if team.split("/", 1)[0] in active and await self._in_team(
                token, login, team, found, admits=False
            ):
                groups.add(f"github:{team}")
        return frozenset(groups)

    async def _listed_teams(self, token: str, rule_teams: frozenset[str]) -> set[str]:
        """Read ``/user/teams`` when a team is configured or named by a rule.

        Args:
            token: The verified user's access token.
            rule_teams: The teams role rules name.

        Returns:
            The listed teams; for rule teams alone, none when the list cannot be read (each is
            then asked on its own), so a rule never blocks a sign-in the filters admit.
        """
        if self.allowed_teams:
            return await self._teams(token)
        if not rule_teams:
            return set()
        try:
            return await self._teams(token)
        except ProviderUnavailableError, GithubAccessDeniedError:
            return set()

    async def _rule_orgs(self, token: str, orgs: frozenset[str] | set[str]) -> set[str]:
        """Check the organizations only role rules name; a restricted one counts as none.

        Args:
            token: The verified user's access token.
            orgs: The organizations, case folded.

        Returns:
            Those with an active membership. An organization that refuses, cannot be read or
            answers oddly counts as none: a rule never blocks a sign-in the filters admit.
        """
        active: set[str] = set()
        for org in sorted(orgs):
            try:
                status, _, membership = await self._get(
                    f"/user/memberships/orgs/{quote(org, safe='')}", token, org=org
                )
                if status == HTTPStatus.OK and active_membership(membership):
                    active.add(org)
            except GithubAccessDeniedError, ProviderUnavailableError:
                continue
        return active

    async def _in_team(
        self, token: str, login: str, team: str, found: set[str], *, admits: bool
    ) -> bool:
        """Check one team membership: the listed teams first, then the membership API.

        Args:
            token: The verified user's access token.
            login: The current login.
            team: ``org/team-slug``.
            found: The teams ``/user/teams`` listed, case folded.
            admits: Whether the team decides admission (a restriction then refuses).

        Returns:
            Whether the membership is active.

        Raises:
            GithubAccessDeniedError: An admitting team's organization restricts access.
            ProviderUnavailableError: A membership response cannot be read.
        """
        if team.casefold() in found:
            return True
        org, slug = team.split("/", 1)
        path = (
            f"/orgs/{quote(org, safe='')}/teams/{quote(slug, safe='')}"
            f"/memberships/{quote(login, safe='')}"
        )
        try:
            status, _, membership = await self._get(path, token, org=org)
            return member(status, membership)
        except GithubAccessDeniedError, ProviderUnavailableError:
            if admits:
                raise
            return False

    async def _teams(self, token: str) -> set[str]:
        """Read configured-origin numbered team pages without trusting provider Link URLs.

        Args:
            token: The access token.

        Returns:
            Team names in case-insensitive org/slug form, or empty for an unsupported endpoint.

        Raises:
            ProviderUnavailableError: Bad response or unfinished pagination at the bound.
        """
        teams: set[str] = set()
        for page in range(1, GITHUB_MAX_TEAM_PAGES + 1):
            status, headers, body = await self._get(f"/user/teams?per_page=100&page={page}", token)
            if status == HTTPStatus.NOT_FOUND:
                return teams
            if status != HTTPStatus.OK or not isinstance(body, list):
                raise ProviderUnavailableError
            for team in body:
                if not isinstance(team, dict) or not isinstance(team.get("organization"), dict):
                    raise ProviderUnavailableError
                org, slug = team["organization"].get("login"), team.get("slug")
                if not isinstance(org, str) or not isinstance(slug, str):
                    raise ProviderUnavailableError
                teams.add(f"{org}/{slug}".casefold())
            if not any(
                'rel="next"' in link or "rel=next" in link
                for link in headers.get("link", "").split(",")
            ):
                return teams
        raise ProviderUnavailableError
