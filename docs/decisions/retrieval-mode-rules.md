# Retrieval mode rules

!!! abstract "TL;DR"
    - Operators limit retrieval modes with mode rules: one per account role (`admin`, `user`) or
      group. Retrieval keeps the rules; identity only says which role and groups an account has.
    - The rules that match an account add up, `bm25` is always allowed, and an account that no
      rule matches may use every mode. Operators get no exception.
    - The mode of a search is the call's, then the account's own, the library's, the instance's,
      the best available, each only if it can run and the account may use it.
    - A call that names a mode the account may not use is refused with the allowed modes. A
      default it may not use falls back with `fallback_reason: mode_not_allowed`.

| | |
|---|---|
| **Status** | Accepted, 2026-12-02 |
| **Scope** | Retrieval: `ModeRule`, `ModePolicy`, `ModeRegistry.choose`; identity: `GetMemberships`; see [Who may use which mode](../search/mode-rules.md) |
| **Issue** | #731 (part of #729) |
| **Decided by** | Proposed in #731 |

## Context

Before #731 the mode of a search was the call's, else the library's, else the instance's, else
the best that could run. Anyone who could read a library could ask for any mode that ran, so an
operator had no way to keep the modes with an LLM step, which cost money per search, for some
accounts. An account could not choose its own default either.

## Decision

**The rules belong to retrieval.** A rule is about modes, which only retrieval knows, so it is
stored in `retrieval_mode_rules` and checked in `ModeRegistry`. Identity gets one new driving
port, `GetMemberships` (an account's role and stored groups, from the same trusted state the
library roles use), and bootstrap bridges it to retrieval's `Searchers` port. Extending the role
rules of #577 with a "modes" grant was rejected: those rules match only accounts of one sign-in
provider, so they could never limit a local account, and identity would have had to know the mode
names.

**A rule is for an account role or a group.** The role is `admin` or `user`, which covers local
accounts. A group is named as ExactDocs stores it (with `group_prefix`), like a library shared
with a group and `[auth.library_creation].groups`. Rules per account were left out: nobody asked
for them, and a role or a group says the same for more than one person.

**Matching rules add up, and there is no deny.** An account may use every mode that any of its
matching rules lists. An explicit deny would need an order between rules and a way to show the
result; the union needs neither. The cost is that a group's rule cannot narrow what the role's
rule allows: to give contractors less than everyone else, leave `user` without a rule, or give the
other groups more.

**No matching rule means every mode.** Instances without rules behave as before, and adding a rule
for one group changes nothing for anyone else.

**`bm25` is always allowed.** It calls no model, and every fallback (a budget, the rate limit, a
failed model, a version not embedded yet) ends there. A rule that left it out could leave an
account with no mode that can answer.

**Operators get no exception.** A rule for `user` does not match them, so the usual setup leaves
them every mode. A rule for `admin`, or for a group an operator is in, limits them like anyone
else: they can change the rule, so it is a default for their own searches (and for agents using
their tokens) and not a lock.

**The order of the choice.** The call, the account's own mode, the library's, the instance's, the
best available. The account comes before the library because it is the more specific wish, as the
call is. Every step counts only when the mode can run and the account may use it.

**A refusal is an error only when the call asked.** A call that names a mode the account may not
use gets `mode_not_allowed` (403 over REST, a tool error over MCP) listing the modes it may use
that can run now, so an agent can retry. A stored default that is not allowed never fails a
search: the next step answers and the result says `fallback_reason: mode_not_allowed`. The same
split already holds for a mode that cannot run (`mode_unavailable`).

**Setting a library's mode is limited too.** A library admin cannot give a library a mode their
own account may not use, or a limited account could make everyone else's searches expensive. The
mode a library already has can stay.

**The agentic answer needs `agentic`.** `POST /answer` runs the same agent, so the same rule
covers it.

**Rules are read at every search.** A change applies at once and nothing is cached. With no rule
the cost is one small query; with rules, identity is asked for the caller's role and groups too.

## Consequences

- `[ai.mode_rules]` rules are read-only in the UI and win over a stored rule for the same role or
  group.
- OAuth (MCP) callers are matched by the groups of their verified token, as for library roles.
- A request no person made (the command line, a stdio MCP process, a job) is never limited.
- A budget of LLM steps per group is out of scope; the spend limits per account, library and
  instance stay as they are.
