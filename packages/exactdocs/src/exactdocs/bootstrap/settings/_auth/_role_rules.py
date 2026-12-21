"""Role rules of the configuration file: which library roles a provider's users get."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator


class RoleRuleSettings(BaseModel):
    """A role rule of the configuration file (`[[auth.providers.<name>.rules]]`), read-only.

    Exactly one source: `group`, `role` (with `role_claim`), `github_org` or `github_team`
    (GitHub only). `grant` is `instance_admin`, `create_libraries`, or a library role
    (`viewer`, `contributor`, `admin`) on every library that is not private, or on `libraries`.
    """

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    group: str | None = None
    """A group, as the provider names it (without `group_prefix`)."""
    role: str | None = None
    """A value of the provider's `role_claim` (an Entra ID app role, a Keycloak client role)."""
    github_org: str | None = None
    """A GitHub organization: its active members."""
    github_team: str | None = None
    """A GitHub team, `org/team-slug`: its active members."""
    grant: Literal["instance_admin", "create_libraries", "viewer", "contributor", "admin"]
    """What the rule gives."""
    libraries: list[str] | None = None
    """For a library role: the libraries (`/owner/repo`) it is given on; unset for every
    library that is not private."""

    @property
    def source(self) -> tuple[Literal["group", "role", "github_org", "github_team"], str]:
        """The one source the rule names.

        Returns:
            Its kind and its value.
        """
        if self.group is not None:
            return "group", self.group
        if self.role is not None:
            return "role", self.role
        if self.github_org is not None:
            return "github_org", self.github_org
        return "github_team", self.github_team or ""

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        """Refuse a rule with no source or with several.

        Returns:
            The settings, unchanged.

        Raises:
            ValueError: Not exactly one of `group`, `role`, `github_org`, `github_team`.
        """
        named = [self.group, self.role, self.github_org, self.github_team]
        if sum(value is not None for value in named) != 1:
            message = "a rule names exactly one of group, role, github_org and github_team"
            raise ValueError(message)
        return self
