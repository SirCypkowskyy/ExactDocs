"""The identity tables, as the SQL adapters query them."""

from sqlalchemy import Column, ForeignKey, Integer, MetaData, Table, Text

# The identity tables, prefixed `identity_`. The schema itself is created by an Alembic revision
# in `exactdocs.bootstrap`; this is only the adapter's query-side description of it.
metadata = MetaData()
accounts = Table(
    "identity_accounts",
    metadata,
    Column("id", Text, primary_key=True),
    Column("username", Text, nullable=False, unique=True),
    Column("password_hash", Text),  # NULL for an account of an identity provider
    Column("role", Text, nullable=False),
    Column("created_at", Text, nullable=False),  # ISO 8601 with offset
    Column("disabled_at", Text),  # see `to_stamp`; NULL while the account may sign in
    Column("last_active_at", Text),  # an hour, see `to_stamp`; NULL while never active
)
sessions = Table(
    "identity_sessions",
    metadata,
    Column("token_hash", Text, primary_key=True),
    Column(
        "account_id", Text, ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False
    ),
    Column("created_at", Text, nullable=False),  # see `to_stamp`
    Column("last_used_at", Text, nullable=False),
)
api_tokens = Table(
    "identity_api_tokens",
    metadata,
    Column("id", Text, primary_key=True),
    Column(
        "account_id", Text, ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False
    ),
    Column("name", Text, nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("prefix", Text, nullable=False),
    Column("created_at", Text, nullable=False),  # see `to_stamp`
    Column("expires_at", Text),
    Column("last_used_at", Text),
    Column("library_ids", Text),
)

failed_sign_ins = Table(
    "identity_failed_sign_ins",
    metadata,
    Column("key", Text, primary_key=True),  # `address:...` or `username:...`
    Column("failures", Integer, nullable=False),
    Column("last_at", Text, nullable=False),  # see `to_stamp`
    Column("previous_at", Text),
)
external_identities = Table(
    "identity_external_identities",
    metadata,
    Column("issuer", Text, primary_key=True),
    Column("subject", Text, primary_key=True),
    # One identity per (account, provider), and one origin (`linked_at` NULL) per account: both
    # are unique indexes of the revision, not described here.
    Column(
        "account_id", Text, ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False
    ),
    Column("provider", Text, nullable=False),
    Column("sealed_tokens", Text),  # the refresh token, sealed; NULL when there is none
    Column("signed_in_at", Text, nullable=False),  # see `to_stamp`
    Column("checked_at", Text, nullable=False),
    Column("next_check_at", Text, nullable=False),
    Column("access_until", Text, nullable=False),
    Column(
        "linked_at", Text
    ),  # see `to_stamp`; NULL for the origin, the identity it was created by
)
account_groups = Table(
    "identity_account_groups",
    metadata,
    Column(
        "account_id",
        Text,
        ForeignKey("identity_accounts.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("name", Text, primary_key=True),
)
account_roles = Table(
    "identity_account_roles",
    metadata,
    Column(
        "account_id",
        Text,
        ForeignKey("identity_accounts.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("name", Text, primary_key=True),  # a role claim value, as the provider sends it
)
role_rules = Table(
    "identity_role_rules",
    metadata,
    Column("id", Text, primary_key=True),  # a UUIDv7: sorts in the order of creation
    Column("provider", Text, nullable=False),
    Column("source", Text, nullable=False),  # `github_org`, `github_team`, `group` or `role`
    Column("value", Text, nullable=False),
    Column("grant", Text, nullable=False),
    Column("libraries", Text),  # a JSON array of library IDs; NULL for every library
    Column("created_by", Text),  # an account ID; no foreign key, like the access log's actor
    Column("created_at", Text, nullable=False),  # see `to_stamp`
)
private_libraries = Table(
    "identity_private_libraries",
    metadata,
    Column("library", Text, primary_key=True),  # `/owner/repo`, lower-case
)
library_grants = Table(
    "identity_library_grants",
    metadata,
    Column("library", Text, primary_key=True),  # `/owner/repo`, lower-case
    Column("kind", Text, primary_key=True),  # `user` or `group`
    Column("subject", Text, primary_key=True),  # an account ID, or a group name
    Column("role", Text, nullable=False),
)
sign_in_attempts = Table(
    "identity_sign_in_attempts",
    metadata,
    Column("binding_hash", Text, primary_key=True),
    Column("provider", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("nonce", Text, nullable=False),
    Column("code_verifier", Text, nullable=False),
    Column("return_to", Text, nullable=False),
    Column("created_at", Text, nullable=False),  # see `to_stamp`
    Column("link_session_hash", Text),  # a link's session; NULL for a sign-in
)
access_events = Table(
    "identity_access_events",
    metadata,
    Column("id", Text, primary_key=True),  # a UUIDv7: sorts in the order of recording
    Column("library", Text, nullable=False),  # `/owner/repo`, lower-case
    Column("at", Text, nullable=False),  # see `to_stamp`
    Column("actor", Text),  # an account ID; NULL when the instance did it. No foreign key: the
    # log outlives what it names.
    Column("change", Text, nullable=False),
    Column("kind", Text),  # NULL for a deletion, like `subject` and `role`
    Column("subject", Text),
    Column("role", Text),
    Column("previous_role", Text),
    Column("rule", Text),  # a rule event's rule as JSON (`_rule_json`); NULL otherwise
)
known_sign_ins = Table(
    "identity_known_sign_ins",
    metadata,
    Column("key", Text, primary_key=True),  # `<username>@address:...`
    Column("signed_in_at", Text, nullable=False),  # see `to_stamp`
)
account_preferences = Table(
    "identity_preferences",
    metadata,
    Column(
        "account_id",
        Text,
        ForeignKey("identity_accounts.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("preferences", Text, nullable=False),  # a JSON object, one key per preference
)
# The identity an account was created through (the others were linked from Account settings).
origin = external_identities.c.linked_at.is_(None)
