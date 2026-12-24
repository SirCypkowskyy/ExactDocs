"""An account's own retrieval mode, and the rules of which modes accounts may use."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field

from exactdocs.retrieval.dtos import (
    AccountRetrievalOut,
    GetAccountRetrievalQuery,
    ListModeRulesQuery,
    ModeRuleOut,
    ModeRulesOut,
    RemoveModeRuleCommand,
    RequestedMode,
    SaveModeRuleCommand,
    SetAccountRetrievalCommand,
)
from exactdocs.retrieval.kinds import ModeRuleKind
from exactdocs.retrieval.models import (
    RetrievalMode,
)
from exactdocs.retrieval.ports.driving import (
    GetAccountRetrieval,
    ListModeRules,
    RemoveModeRule,
    SaveModeRule,
    SetAccountRetrieval,
)
from exactdocs_kernel import MAX_NAME


class AccountRetrievalIn(BaseModel):
    """The account's own default mode, or null for none."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    mode: RequestedMode | None = None
    """A mode the account may use and that can run now. Null clears it: the library's mode
    applies again, else the instance's."""


class ModeRuleIn(BaseModel):
    """The modes one role's accounts or one group's members may use."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    kind: ModeRuleKind
    """`role` (an account role) or `group` (a group of a sign-in provider)."""
    subject: str = Field(min_length=1, max_length=MAX_NAME)
    """`admin` or `user`, or the group's name as ExactDocs stores it (with the provider's
    `group_prefix`, as on a library's sharing page)."""
    modes: list[RetrievalMode] = Field(min_length=1, max_length=len(RetrievalMode))
    """The modes allowed. `bm25` is allowed whether listed or not."""


def build_account_retrieval_router(
    *,
    get_account_retrieval: GetAccountRetrieval,
    set_account_retrieval: SetAccountRetrieval,
    caller: Callable[..., Awaitable[str]],
) -> APIRouter:
    """Build the routes of an account's own retrieval mode (#731).

    Args:
        get_account_retrieval: Reads the caller's own mode and the modes it may use.
        set_account_retrieval: Sets or clears it.
        caller: The dependency naming the request's account (a session or an API token).

    Returns:
        The router.
    """
    router = APIRouter(tags=["retrieval"])
    account = Annotated[str, Depends(caller)]

    @router.get("/account/retrieval", name="get_account_retrieval")
    async def get_own(who: account) -> AccountRetrievalOut:
        """Read your account's own retrieval mode and the modes it may use.

        `modes` lists every mode with whether it can run on this instance now (and which model
        role it lacks) and whether your account may use it: an operator can limit the modes of
        an account role or a group (`limited`).

        Args:
            who: The caller.

        Returns:
            The account's mode, the mode its searches use now and each mode's state.
        """
        return await get_account_retrieval(GetAccountRetrievalQuery(account=who))

    @router.put("/account/retrieval", name="set_account_retrieval")
    async def set_own(who: account, body: AccountRetrievalIn) -> AccountRetrievalOut:
        """Set (or clear, with null) the mode your searches use when a call names none.

        It applies to your searches in the web UI and through your API tokens, before the
        library's mode and the instance's; a call's `mode` still wins. Refused with 403
        `mode_not_allowed` for a mode your account may not use and 422 `mode_unavailable` for
        one that cannot run now; both name the modes you can choose.

        Args:
            who: The caller.
            body: The mode, or null to clear it.

        Returns:
            The account's mode, the mode its searches use now and each mode's state.
        """
        return await set_account_retrieval(SetAccountRetrievalCommand(account=who, mode=body.mode))

    return router


def build_mode_rules_router(
    *,
    list_mode_rules: ListModeRules,
    save_mode_rule: SaveModeRule,
    remove_mode_rule: RemoveModeRule,
) -> APIRouter:
    """Build the routes of the mode rules (#731), for operators.

    Args:
        list_mode_rules: Lists the rules.
        save_mode_rule: Sets a role's or a group's rule.
        remove_mode_rule: Removes one.

    Returns:
        The router.
    """
    router = APIRouter(prefix="/ai", tags=["ai"])

    @router.get("/mode-rules", name="list_mode_rules")
    async def list_rules() -> ModeRulesOut:
        """List which retrieval modes each account role and each group may use.

        An account that no rule matches may use every mode. One that rules match may use what
        its role's rule and its groups' rules list, together, and always `bm25`. Rules of the
        configuration file (`[ai.mode_rules]`) come first and are read-only. Operators only.

        Returns:
            The rules and each mode's state on this instance.
        """
        return await list_mode_rules(ListModeRulesQuery())

    @router.put("/mode-rules", name="save_mode_rule")
    async def save_rule(body: ModeRuleIn) -> ModeRuleOut:
        """Set the modes a role's accounts or a group's members may use, replacing its rule.

        It applies from the next search: a call that names another mode is refused (403
        `mode_not_allowed`), and a default the account may not use falls back
        (`fallback_reason` `mode_not_allowed`). Refused with 422 `invalid_mode_rule` for a role
        that is not `admin` or `user` and 409 `configured_mode_rule` for a rule the
        configuration file sets. Operators only.

        Args:
            body: The role or group, and its modes.

        Returns:
            The rule stored.
        """
        return await save_mode_rule(SaveModeRuleCommand(**body.model_dump()))

    @router.delete("/mode-rules", name="remove_mode_rule", status_code=status.HTTP_204_NO_CONTENT)
    async def remove_rule(
        kind: ModeRuleKind, subject: Annotated[str, Query(min_length=1, max_length=MAX_NAME)]
    ) -> None:
        """Remove the mode rule of a role or a group; what it limited ends at the next search.

        The role or group is named in the query (`?kind=group&subject=contractors`): a group's
        name may hold a slash. Refused with 404 `unknown_mode_rule` when none is stored and 409
        `configured_mode_rule` for a rule the configuration file sets. Operators only.

        Args:
            kind: `role` or `group`.
            subject: The role or the group.
        """
        await remove_mode_rule(RemoveModeRuleCommand(kind=kind, subject=subject))

    return router
