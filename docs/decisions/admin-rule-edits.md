# Admin rule edits

!!! abstract "TL;DR"
    A change to an `instance_admin` rule and the account roles it affects commit together.
    The caller waits for the access log after the commit.

| | |
|---|---|
| **Status** | Accepted, 2026-12-12 |
| **Scope** | Identity. Supersedes the last-admin check in [Role rules](role-rules.md). |
| **Issue** | #811 |
| **Decided by** | Proposed in #816 |

## Context

Two operators could each remove their own rule while counting on the other to remain an
admin. Both checks could pass. A failed account update could also leave the rule saved and
the roles unchanged. Computing roles before opening a transaction still lets a disable or
another edit invalidate the result. A sign-in could read the old rules, wait for a removal
to commit and then grant the removed role again. A stale demotion could also undo a promotion
that made the account the only enabled admin.

## Decision

The repository stages the addition or deletion, then reads the proposed rules, accounts
and memberships under the same lock. A synchronous domain decision rechecks the operator,
applies the configured and proposed rules to the affected provider and checks the whole
batch for a remaining enabled admin. A rejection or failed write rolls back the edit.
Library rules require no account updates.

SQLite takes `BEGIN IMMEDIATE`. PostgreSQL takes the existing transaction advisory lock.
Account disables, origin creation and membership writes take the same turn. In memory we
build all replacements before publishing either change, without yielding the event loop.

The provider call finishes before the write turn. First sign-in, returning sign-in and
revalidation then read the current stored rules under the lock. The domain combines those
rules with configuration and fresh claims. A sign-in returns the role the transaction
committed. A refresh still checks that the claimed link and account are current before
changing them.

The same predicate protects the last enabled admin across rule edits, provider role changes
and in-memory disables. When a provider stops granting the only admin its role, the role write
rolls back. The use case ends access and refuses sign-in or reports a revoked refresh.
Keeping the account enabled preserves the admin record. It does not entitle the person to
another session.

## Consequences

An instance rule edit holds the write turn while reading all accounts and memberships.
Other writers may wait. Provider writes need only the affected account, the enabled admins,
the rules and the new claims. Keep an independent local admin for recovery. If no other
admin can sign in, restore the provider entitlement before trying again.

After commit the use case awaits the access event. An error reaches the caller even though
the rule is already durable. Check the current rule list before retrying. A crash between
commit and logging can leave a missing event. Guaranteed delivery would require a separate
decision about how to store and retry events.
