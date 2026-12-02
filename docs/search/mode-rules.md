# Who may use which mode

!!! abstract "TL;DR"

    - A mode rule lists the retrieval modes that the accounts of one account role (`admin`,
      `user`) or the members of one group may use. With no rule, every account may use every mode.
    - An account that rules match may use everything those rules list, and always `bm25`.
    - A call that names another mode is refused (`mode_not_allowed`, with the allowed modes). A
      default the account may not use falls back and says so.
    - Each account can pick its own default mode among those it may use.

Modes with an LLM step cost money for every search. Mode rules let an operator keep those modes
for the people who should have them, for example `bm25` only for contractors and every mode for
the documentation team. Why rules work this way: [the decision](../decisions/retrieval-mode-rules.md).

## Rules

A rule names a **role** or a **group** and lists modes:

| Rule for | Matches |
|---|---|
| the role `user` | every account that is not an operator, local ones too |
| the role `admin` | every operator |
| a group | every member of that group, named as ExactDocs stores it (with the provider's `group_prefix`, as on a library's sharing page) |

How rules combine:

- **No matching rule, no limit.** An account that no rule matches may use every mode, as before.
- **Rules add up.** An account matched by several rules (its role's and its groups') may use
  every mode any of them lists. There is no rule that takes a mode away, so a group's rule cannot
  narrow what the role's rule allows.
- **`bm25` is always allowed**, listed or not: every fallback ends there, so a search can always
  be answered.
- **Operators are matched like everyone else.** A rule for `user` does not limit them; a rule for
  `admin` or for a group they are in does.
- **A mode that cannot run yet may be listed.** It counts once its model is configured.
- A request no person made (the command line, a stdio MCP process, a job) is never limited.

Rules apply from the next search. They also apply to the [agentic answer](../rest-api/search.md#agentic-answer),
which needs `agentic`, and to setting a library's mode: a library admin cannot give a library a
mode their own account may not use (the mode it already has can stay).

## Setting rules

In the web UI, operators set them on the **AI** page under *Retrieval modes*. From the command
line, where the server runs:

```bash
exactdocs ai modes allow bm25 --group contractors      # contractors: full-text search only
exactdocs ai modes allow bm25 hybrid --role user       # every other account: no LLM modes
exactdocs ai modes list                                # each mode's state, and the rules
exactdocs ai modes reset --group contractors           # remove a rule
```

Over REST (operators, with a session): `GET` and `PUT /api/v1/ai/mode-rules`, and
`DELETE /api/v1/ai/mode-rules?kind=group&subject=contractors`
([AI providers and spend](../rest-api/ai.md#mode-rules)).

In `exactdocs.toml`:

```toml
[ai.mode_rules.roles]
user = ["bm25", "hybrid"]

[ai.mode_rules.groups]
contractors = ["bm25"]
"corp:docs-team" = ["bm25", "hybrid", "hybrid_hyde", "agentic"]
```

Rules of the configuration file are read-only in the UI and over REST, and win over a stored rule
for the same role or group. The environment takes each table as JSON
(`EXACTDOCS_AI__MODE_RULES__GROUPS='{"contractors": ["bm25"]}'`). A role that is not `admin` or
`user`, an unknown mode or an empty list stops the server at start.

## An account's own mode

Every account can pick the mode its searches use when a call names none: **Account**, the
*Search* tab, or `PUT /api/v1/account/retrieval` with `{"mode": "hybrid"}` (`null` clears it). It
applies in the web UI and through the account's API tokens, and it must be a mode the account may
use and that can run now. `GET /api/v1/account/retrieval` lists every mode with whether it can run
(`available`, `missing_roles`) and whether the account may use it (`allowed`).

## The order of the choice

1. the call's `mode`;
2. else the account's own mode;
3. else the library's mode;
4. else the instance's (`EXACTDOCS_AI__MODE`);
5. else the best default the configured models allow (BM25 today).

Each step counts only when the mode can run and the account may use it:

| Situation | Result |
|---|---|
| the call names a mode the account may not use | 403 `mode_not_allowed` (a tool error over MCP), with the modes it may use |
| the call names a mode that cannot run | 422 `mode_unavailable`, with the missing model role |
| the account's, the library's or the instance's mode is not allowed | skipped; the next step answers, with `fallback_reason: mode_not_allowed` |
| one of them cannot run | skipped, with `fallback_reason: mode_unavailable` |

A result's `retrieval` says who chose (`source`: `call`, `account`, `library`, `instance` or
`default`) and, when a setting was skipped, which mode it named (`wanted`). Over MCP the `mode`
argument of the search tools lists only the modes the caller may use.

Searching across libraries (`search_all_docs`, `GET /api/v1/search`) has no library or instance
mode: without a `mode` it uses the account's own when that is `vector` or `hybrid`, else BM25.
