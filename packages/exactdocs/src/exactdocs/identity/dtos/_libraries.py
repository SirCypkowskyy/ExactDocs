"""Library roles and grants, library creation and account memberships."""

from typing import Annotated, Literal, Self

from pydantic import (
    Field,
    StringConstraints,
    WithJsonSchema,
)

from exactdocs.identity.constants import (
    GRANT_SORT_FIELDS,
)
from exactdocs.identity.dtos._accounts import ExternalTokenIdentity
from exactdocs.identity.dtos._base import Dto, PageQuery
from exactdocs.identity.dtos._role_rules import RoleRuleSummary
from exactdocs.identity.models import (
    LibraryGrant,
    LibraryRole,
    Role,
    SubjectKind,
)
from exactdocs_kernel import (
    MAX_NAME,
    Page,
    sort_schema,
)

type GrantSort = Annotated[
    str, StringConstraints(max_length=MAX_NAME), WithJsonSchema(sort_schema(GRANT_SORT_FIELDS))
]
"""A sort of a library's grants as a request names it, by a field of ``GRANT_SORT_FIELDS``. The
value stays the text that was sent, and the use case answers an unknown field with a 422."""


class LibraryRolesQuery(Dto):
    """Ask what one authenticated caller may do with libraries."""

    account_id: str
    """The account."""
    libraries: list[str]
    """Library IDs (``/owner/repo``)."""
    external_identity: ExternalTokenIdentity | None = None
    """Trusted request identity from the token verifier; never accepted from client arguments."""


class LibraryRoles(Dto):
    """An account's effective role on each library asked about."""

    roles: dict[str, LibraryRole]
    """Library ID (lower-case) to the role. A library the account has no role on is left out."""

    def allows(self, library: str, needed: LibraryRole) -> bool:
        """Tell whether the account's role on a library is ``needed`` or higher.

        Args:
            library: The library ID, any case.
            needed: The lowest role that may do it.

        Returns:
            ``False`` when the account has no role on the library.
        """
        role = self.roles.get(library.casefold())
        return role is not None and role.allows(needed)


class ClaimLibraryCommand(Dto):
    """Make an account the creator of a new library, dropping every earlier grant on its ID."""

    account_id: str
    """The account that created the library."""
    library: str
    """The library ID."""


class MarkLibraryPrivateCommand(Dto):
    """Note whether a library is private, so a role rule for every library leaves it out."""

    library: str
    """The library ID."""
    private: bool
    """Whether ingestion stores a token or deploy key for it."""


class DropLibraryGrantsCommand(Dto):
    """Drop every grant on a library that no longer exists."""

    library: str
    """The library ID."""
    actor_id: str | None = None
    """The account that removed the library; ``None`` when the instance did (CLI, a job)."""


class LibraryGrantRequest(Dto):
    """Give a user or a group a role on a library (replacing the role they had)."""

    kind: SubjectKind
    """Whether `subject` is a username or a group name."""
    subject: str = Field(min_length=1, max_length=256)
    """The username, or the group's name as ExactDocs stores it (with the provider's prefix)."""
    role: Literal[LibraryRole.VIEWER, LibraryRole.CONTRIBUTOR, LibraryRole.ADMIN]
    """The role to give. `creator` is not given: the library's creator holds it."""


class GrantLibraryRoleCommand(LibraryGrantRequest):
    """A grant, made by a caller."""

    caller_id: str
    """The account that shares the library."""
    library: str
    """The library ID."""


class RevokeLibraryRoleCommand(Dto):
    """Take a role away from a user or a group, made by a caller."""

    caller_id: str
    """The account that stops sharing."""
    library: str
    """The library ID."""
    kind: SubjectKind
    """Whether `subject` is a username or a group name."""
    subject: str
    """The username or the group's name."""


class LibraryTransferRequest(Dto):
    """Hand a library over to another user: they become its creator."""

    username: str = Field(min_length=1, max_length=256)
    """The username of the new creator. The creator before becomes an `admin` of the library."""


class TransferLibraryCommand(LibraryTransferRequest):
    """A transfer of a library's ownership, made by a caller."""

    caller_id: str
    """The account that hands the library over."""
    library: str
    """The library ID."""


class GrantListQuery(PageQuery):
    """How a library's grants are filtered, sorted and paged."""

    sort: GrantSort | None = Field(
        default=None,
        description=(
            "The sort field; prefix `-` for descending. "
            "Default: `kind` (users, then groups, by name). `role` sorts from `viewer` up to "
            "`creator`. An unknown field is a 422."
        ),
    )
    """The sort field; its schema lists each field of ``GRANT_SORT_FIELDS``."""
    kind: list[SubjectKind] | None = Field(
        default=None, description="Only grants to users or to groups; repeat for both."
    )
    """Only grants of these kinds."""
    role: list[LibraryRole] | None = Field(
        default=None, description="Only grants of one of these roles; repeat for several."
    )
    """Only grants of these roles."""


class ListLibraryGrantsQuery(GrantListQuery):
    """List who may do what with a library, asked by a caller."""

    caller_id: str
    """The account that asks."""
    library: str
    """The library ID."""


class LibraryGrantSummary(Dto):
    """One grant as the outside world sees it."""

    kind: SubjectKind
    """Whether `subject` is a username or a group name."""
    subject: str
    """The username, or the group's name."""
    role: LibraryRole
    """The role the grant gives on the library."""

    @classmethod
    def from_model(cls, grant: LibraryGrant, *, subject: str) -> Self:
        """Map a grant to its boundary representation.

        Args:
            grant: The grant.
            subject: What to show as its subject (a user's name, not its ID).

        Returns:
            Its summary.
        """
        return cls(kind=grant.kind, subject=subject, role=grant.role)


class LibraryGrants(Dto):
    """Everyone who holds a role on a library."""

    grants: list[LibraryGrantSummary]
    """The grants: users first, then groups, by name."""


class LibraryGrantList(Dto):
    """A page of a library's grants: users first, then groups, by name unless sorted otherwise."""

    grants: list[LibraryGrantSummary]
    """The grants of this page."""
    next_cursor: str | None
    """Pass as `cursor` to get the next page; null on the last page."""
    total: int
    """How many of the library's grants match the filters, across every page."""
    caller_role: Literal[LibraryRole.ADMIN, LibraryRole.CREATOR]
    """The caller's own role on the library. Only a `creator` (or an operator) gives, changes
    or removes an `admin` and transfers the library."""
    creator: str | None
    """The username of the library's creator, whatever the filters; null for a library that has
    none (one added before roles, which operators manage)."""
    rules: list[RoleRuleSummary] = Field(default_factory=list)
    """The role rules that give a role on this library (#577), whatever the filters: their
    members hold it on top of the grants above."""

    @classmethod
    def from_page(
        cls,
        page: Page[LibraryGrantSummary],
        *,
        caller_role: Literal[LibraryRole.ADMIN, LibraryRole.CREATOR],
        creator: str | None,
        rules: list[RoleRuleSummary] | None = None,
    ) -> Self:
        """Wrap a page of grants.

        Args:
            page: The grants and the cursor of the next page.
            caller_role: The caller's role on the library.
            creator: The creator's username, if the library has one.
            rules: The role rules that give a role on the library.

        Returns:
            The page at the boundary.
        """
        return cls(
            grants=list(page.items),
            next_cursor=page.next_cursor,
            total=page.total or 0,
            caller_role=caller_role,
            creator=creator,
            rules=rules or [],
        )


class LibraryCreationQuery(Dto):
    """Ask whether an authenticated caller may create libraries on this instance."""

    account_id: str
    """The stable account ID."""
    external_identity: ExternalTokenIdentity | None = None
    """Trusted verified request identity; never client arguments."""


class MembershipsQuery(Dto):
    """Ask what an authenticated caller's account role and groups are."""

    account_id: str
    """The stable account ID."""
    external_identity: ExternalTokenIdentity | None = None
    """Trusted verified request identity; never client arguments."""


class AccountMemberships(Dto):
    """An account's role and groups now, as other domains' own rules may match them (#731)."""

    role: Role
    """The account role."""
    groups: list[str]
    """Its groups, as ExactDocs stores them (`group_prefix` included), sorted; none for a local
    account."""
