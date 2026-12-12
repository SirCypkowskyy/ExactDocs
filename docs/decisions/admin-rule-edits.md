# Admin rule edits

!!! abstract "TL;DR"
    A change to an `instance_admin` rule and the account roles it affects commit together.
    The caller waits for the access log after the commit.

| | |
|---|---|
| **Status** | Accepted, 2026-12-12 |
| **Scope** | Identity. Supersedes the last-admin check in [Role rules](role-rules.md). |
| **Issue** | #811 |

## Context

Two operators could each remove their own rule while counting on the other to remain an
admin. Both checks could pass. A failed account update could also leave the rule saved and
the roles unchanged. Computing roles before opening a transaction still lets a disable or
another edit invalidate the result.

## Decision

The repository stages the addition or deletion, then reads the proposed rules, accounts
and memberships under the same lock. A synchronous domain decision rechecks the operator,
applies the configured and proposed rules to the affected provider and checks the whole
batch for a remaining enabled admin. A rejection or failed write rolls back the edit.
Library rules require no account updates.

SQLite takes `BEGIN IMMEDIATE`. PostgreSQL takes the existing transaction advisory lock.
Account disables, origin creation and membership writes take the same turn. In memory we
build all replacements before publishing either change, without yielding the event loop.

## Consequences

An instance rule edit holds the write turn while reading all accounts and memberships.
Other writers may wait. Provider calls stay outside this transaction. A later sign-in
or membership refresh can still change a role.

After commit the use case awaits the access event. An error reaches the caller even though
the rule is already durable. Check the current rule list before retrying. A crash between
commit and logging can leave a missing event. Guaranteed delivery would require a separate
decision about how to store and retry events.
