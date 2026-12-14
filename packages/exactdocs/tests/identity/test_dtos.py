"""The identity DTOs' schema descriptions name the limits the domain enforces."""

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from exactdocs.identity.constants import (
    MAX_PASSWORD_LENGTH,
    MAX_TOKEN_NAME_INPUT,
    MAX_TOKEN_NAME_LENGTH,
    MAX_USERNAME_LENGTH,
    MIN_PASSWORD_LENGTH,
)
from exactdocs.identity.dtos import (
    AccessEventSummary,
    AccountMemberships,
    AccountSummary,
    CreateFirstAdminCommand,
    CreateTokenCommand,
    GrantListQuery,
    LibraryGrantSummary,
    LoginForTokenCommand,
    ResetPasswordCommand,
    UserListQuery,
)
from exactdocs.identity.models import (
    AccessChange,
    AccessEvent,
    LibraryGrant,
    LibraryRole,
    Role,
    SubjectKind,
)


def field_schema(model: type[BaseModel], name: str) -> dict[str, Any]:
    return model.model_json_schema()["properties"][name]


def test_the_first_admins_username_description_names_the_length_limit() -> None:
    description = field_schema(CreateFirstAdminCommand, "username")["description"]

    assert f"1 to {MAX_USERNAME_LENGTH} characters" in description


@pytest.mark.parametrize("model", [CreateFirstAdminCommand, ResetPasswordCommand])
def test_a_new_passwords_description_names_the_length_limits(model: type[BaseModel]) -> None:
    schema = field_schema(model, "password")

    assert f"{MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters" in schema["description"]
    assert (schema["minLength"], schema["maxLength"]) == (MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH)


@pytest.mark.parametrize("model", [CreateTokenCommand, LoginForTokenCommand])
def test_a_token_names_description_agrees_with_its_schema_limit(model: type[BaseModel]) -> None:
    schema = field_schema(model, "name")

    assert schema["maxLength"] == MAX_TOKEN_NAME_INPUT
    assert f"1 to {MAX_TOKEN_NAME_LENGTH} characters once trimmed" in schema["description"]
    assert f"`maxLength` ({MAX_TOKEN_NAME_INPUT}) only caps the raw input" in schema["description"]


@pytest.mark.parametrize(
    ("model", "fields"),
    [
        (AccountSummary, {"id": "a1", "username": "alice", "role": "owner"}),
        (AccountMemberships, {"role": "owner", "groups": []}),
        (LibraryGrantSummary, {"kind": "user", "subject": "alice", "role": "owner"}),
        (LibraryGrantSummary, {"kind": "team", "subject": "alice", "role": "viewer"}),
        (UserListQuery, {"role": ["owner"]}),
        (GrantListQuery, {"role": ["owner"]}),
        (GrantListQuery, {"kind": ["team"]}),
    ],
)
def test_a_value_outside_the_closed_set_is_refused(
    model: type[BaseModel], fields: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(fields)


def test_the_filters_hold_enum_members() -> None:
    users = UserListQuery.model_validate({"role": ["admin", "user"]})
    grants = GrantListQuery.model_validate({"role": ["creator"], "kind": ["group"]})

    assert users.role == [Role.ADMIN, Role.USER]
    assert (grants.role, grants.kind) == ([LibraryRole.CREATOR], [SubjectKind.GROUP])


def test_the_json_of_the_role_fields_is_the_plain_value() -> None:
    account = AccountSummary(id="a1", username="alice", role=Role.ADMIN)
    memberships = AccountMemberships(role=Role.USER, groups=["docs"])
    grant = LibraryGrantSummary(kind=SubjectKind.GROUP, subject="docs", role=LibraryRole.CREATOR)

    assert account.model_dump_json() == (
        '{"id":"a1","username":"alice","role":"admin","has_password":false}'
    )
    assert memberships.model_dump_json() == '{"role":"user","groups":["docs"]}'
    assert grant.model_dump_json() == '{"kind":"group","subject":"docs","role":"creator"}'


def test_a_grant_and_an_access_event_keep_their_values_in_json() -> None:
    grant = LibraryGrant(
        library="/acme/docs", kind=SubjectKind.USER, subject="a1", role=LibraryRole.VIEWER
    )
    event = AccessEvent(
        id="e1",
        library="/acme/docs",
        at=datetime(2026, 12, 14, tzinfo=UTC),
        actor=None,
        change=AccessChange.GRANTED,
        kind=SubjectKind.USER,
        subject="a1",
        role=LibraryRole.ADMIN,
        previous_role=LibraryRole.VIEWER,
    )

    shown = LibraryGrantSummary.from_model(grant, subject="alice").model_dump(mode="json")
    logged = AccessEventSummary.from_model(event, actor=None, subject="alice").model_dump(
        mode="json"
    )

    assert shown == {"kind": "user", "subject": "alice", "role": "viewer"}
    assert (logged["kind"], logged["role"], logged["previous_role"]) == ("user", "admin", "viewer")
