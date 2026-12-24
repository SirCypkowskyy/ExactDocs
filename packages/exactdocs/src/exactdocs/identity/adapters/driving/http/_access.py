"""Role rules and the access log of every library, for operators."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from exactdocs.identity.adapters.driving.http._callers import CurrentCaller, build_operator
from exactdocs.identity.constants import ACCESS_LOG_ACTION, ROLE_RULES_ACTION
from exactdocs.identity.dtos import (
    AccessLogPage,
    AccessLogQuery,
    AccountSummary,
    AddRoleRuleCommand,
    ListAccessLogQuery,
    ListRoleRulesQuery,
    RemoveRoleRuleCommand,
    RoleRuleList,
    RoleRuleRequest,
    RoleRuleSummary,
)
from exactdocs.identity.ports.driving import (
    AddRoleRule,
    ListAccessLog,
    ListRoleRules,
    RemoveRoleRule,
)


def build_role_rules_router(
    *,
    list_role_rules: ListRoleRules,
    add_role_rule: AddRoleRule,
    remove_role_rule: RemoveRoleRule,
    session_caller: CurrentCaller,
) -> APIRouter:
    """Expose ``/role-rules`` (#577): who gets which role from their provider memberships.

    Every route needs a signed-in session of an ``admin`` (an API token is refused with 401, as
    for ``/users``); anyone else gets 403.

    Args:
        list_role_rules: The driving port that lists the rules.
        add_role_rule: The driving port that adds one.
        remove_role_rule: The driving port that removes one.
        session_caller: The dependency that requires a signed-in session.

    Returns:
        The router.
    """
    operator = build_operator(caller=session_caller, action=ROLE_RULES_ACTION)
    router = APIRouter(tags=["identity"], dependencies=[Depends(operator)])
    account = Annotated[AccountSummary, Depends(session_caller)]

    @router.get("/role-rules", name="list_role_rules")
    async def get_role_rules(who: account) -> RoleRuleList:
        """List every role rule, the configuration file's first, and the providers they can name.

        A rule gives everyone with one membership at a sign-in provider (a group, a role value,
        a GitHub organization or team) instance admin, library creation, or a library role on
        every library that is not private or on chosen ones. Configured rules (`configured`)
        are read-only here. Operators only, with a session.

        Args:
            who: The caller.

        Returns:
            The rules and the providers.
        """
        return await list_role_rules(ListRoleRulesQuery(caller_id=who.id))

    @router.post("/role-rules", status_code=201, name="add_role_rule")
    async def post_role_rule(who: account, request: RoleRuleRequest) -> RoleRuleSummary:
        """Add a role rule; library roles follow at the next request, instance admin at once.

        Refused with 404 `unknown_provider` for a provider that is not configured, 409
        `rules_configured_only` for one that takes only the configuration file's rules, 409
        `role_rule_exists` for a duplicate and 422 `invalid_role_rule` for a source the provider
        cannot have (GitHub names need a GitHub provider, role values a `role_claim`). The
        change is in the access log. Operators only, with a session.

        Args:
            who: The caller.
            request: The rule.

        Returns:
            The rule stored.
        """
        return await add_role_rule(
            AddRoleRuleCommand(caller_id=who.id, **request.model_dump(exclude_unset=True))
        )

    @router.delete("/role-rules/{rule_id}", status_code=204, name="remove_role_rule")
    async def delete_role_rule(who: account, rule_id: str) -> None:
        """Remove a stored role rule; what it gave ends at once.

        Refused with 409 `configured_rule` for a rule of the configuration file, 404
        `unknown_role_rule` for an unknown ID, and 409 `last_operator` when no enabled admin
        would remain. The change is in the access log. Operators only, with a session.

        Args:
            who: The caller.
            rule_id: The rule's ID.
        """
        await remove_role_rule(RemoveRoleRuleCommand(caller_id=who.id, rule_id=rule_id))

    return router


def build_access_log_router(
    *, list_access_log: ListAccessLog, session_caller: CurrentCaller
) -> APIRouter:
    """Expose ``/access-log``: the operator's log of every library's access changes.

    It needs a signed-in session of an ``admin`` (an API token is refused with 401, as for
    ``/users``); anyone else gets 403. Removed libraries' events stay in it.

    Args:
        list_access_log: The driving port that reads the log.
        session_caller: The dependency that requires a signed-in session.

    Returns:
        The router.
    """
    operator = build_operator(caller=session_caller, action=ACCESS_LOG_ACTION)
    router = APIRouter(tags=["identity"], dependencies=[Depends(operator)])
    account = Annotated[AccountSummary, Depends(session_caller)]

    @router.get("/access-log", name="list_access_log")
    async def get_access_log(
        who: account, query: Annotated[AccessLogQuery, Query()]
    ) -> AccessLogPage:
        """List the access changes of every library, newest first. Operators only.

        Creations, grants (a new role, or another one), revocations, ownership transfers and
        removals, each with who made it and when; a removed library's events stay. Filter with
        `library`, `change`, `actor`, `subject`, `at_after` and `at_before`, and order with
        `sort`; `total` counts every match.

        Args:
            who: The caller.
            query: The filters, the sort, the page size and the cursor of the previous page.

        Returns:
            The page of events, its next cursor and the total.
        """
        return await list_access_log(
            ListAccessLogQuery(caller_id=who.id, **query.model_dump(exclude_unset=True))
        )

    return router
