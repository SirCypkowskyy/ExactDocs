"""The local accounts, for operators."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from exactdocs.identity.adapters.driving.http._callers import CurrentCaller, build_operator
from exactdocs.identity.constants import USERS_DESCRIPTION
from exactdocs.identity.dtos import (
    CreateUserCommand,
    NewPassword,
    PasswordReset,
    ResetPasswordCommand,
    SetUserDisabledCommand,
    UserList,
    UserListQuery,
    UserSummary,
)
from exactdocs.identity.ports.driving import CreateUser, ListUsers, ResetPassword, SetUserDisabled


def build_users_router(
    *,
    list_users: ListUsers,
    create_user: CreateUser,
    set_user_disabled: SetUserDisabled,
    reset_password: ResetPassword,
    session_caller: CurrentCaller,
) -> APIRouter:
    """Expose ``/users``: the operator's users page. There is no self-signup route.

    Every route needs a signed-in session (an API token is refused with 401, as for ``/tokens``:
    a leaked token must not be able to create accounts) of an ``admin``; anyone else gets 403.

    Args:
        list_users: The driving port that lists the accounts.
        create_user: The driving port that creates an account.
        set_user_disabled: The driving port that disables or enables an account.
        reset_password: The driving port that sets an account's password.
        session_caller: The dependency that requires a signed-in session.

    Returns:
        The router.
    """
    operator = build_operator(caller=session_caller, action="manages user accounts")
    router = APIRouter(tags=["identity"], dependencies=[Depends(operator)])

    @router.get(
        "/users",
        description=f"List the local accounts, disabled ones included, oldest first unless "
        f"`sort` says otherwise, a page at a time. Filter with `q`, `role`, `disabled` and "
        f"`provider`; `total` counts every match. Each account shows when it was last active "
        f"(to the hour), where it signs in and how many live API tokens it holds; every "
        f"account's tokens are at `GET /users/tokens`. {USERS_DESCRIPTION}",
    )
    async def get_users(query: Annotated[UserListQuery, Query()]) -> UserList:
        """List a page of the local accounts, disabled ones included.

        Args:
            query: The filters, the sort, the page size and the cursor of the previous page.

        Returns:
            The page of accounts, its next cursor and the total.
        """
        return await list_users(query)

    @router.post("/users", status_code=201)
    async def add_user(command: CreateUserCommand) -> UserSummary:
        """Create a local account with a password the operator passes on to its owner.

        Operators only, with a session (see `GET /users`).

        Args:
            command: The new account's username, password and role.

        Returns:
            The new account.
        """
        return await create_user(command)

    @router.post("/users/{user_id}/disable")
    async def disable_user(user_id: str) -> UserSummary:
        """Disable an account: its sessions end, its tokens are revoked, and it cannot sign in.

        The last enabled admin cannot be disabled (409 `last_operator`). Disabling a disabled
        account changes nothing. Operators only, with a session (see `GET /users`).

        Args:
            user_id: The account's id.

        Returns:
            The account as it is now.
        """
        return await set_user_disabled(SetUserDisabledCommand(id=user_id, disabled=True))

    @router.post("/users/{user_id}/enable")
    async def enable_user(user_id: str) -> UserSummary:
        """Let a disabled account sign in again, with its password unchanged.

        Its revoked API tokens stay revoked. Operators only, with a session (see `GET /users`).

        Args:
            user_id: The account's id.

        Returns:
            The account as it is now.
        """
        return await set_user_disabled(SetUserDisabledCommand(id=user_id, disabled=False))

    @router.put("/users/{user_id}/password")
    async def set_user_password(user_id: str, body: NewPassword) -> PasswordReset:
        """Set a new password: every session of the account ends and its tokens are revoked.

        The username's sign-in throttle count is dropped too, so its owner can sign in with the
        new password at once (`throttle` says whether that worked). Operators only, with a
        session (see `GET /users`).

        Args:
            user_id: The account's id.
            body: The new password.

        Returns:
            The account, and what became of its sign-in throttle count.
        """
        return await reset_password(ResetPasswordCommand(id=user_id, password=body.password))

    return router
