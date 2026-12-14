# Closed value sets are types

!!! abstract "TL;DR"
    - A value with a closed set of allowed values is typed as an `enum.StrEnum`, or as a
      `Literal` where an enumeration is too much. A `str` whose documentation lists the options
      is debt, and the `documented-enum` rule reports it.
    - An enum lives in the lowest layer that uses it and is re-exported from where it used to be.
    - Values never change, and inputs that were lenient stay lenient.

| | |
|---|---|
| **Status** | Accepted, 2026-12-14 |
| **Scope** | `packages/*/src`, the architecture report, the OpenAPI and MCP schemas |
| **Issue** | #916, under #802 |
| **Decided by** | The owner, 2026-12-14 |

## Context

`JobSummary.kind` was a `str` whose docstring listed eight job kinds. The type checker accepted
any string there, the OpenAPI and MCP schemas said nothing about the allowed values, and the web
client got `string`. The first scan found 53 such fields and parameters. Converting them raised
questions the rule alone does not answer: where an enum goes when `errors` needs it, what to do
when the module it belongs in is over the size limit, and what happens to inputs that accept
`BM25` today.

## Decision

1. The type enforces a closed set. `enum.StrEnum` is the default. `Literal[...]` is for a private
   helper, and for any case where a new enum class would grow a module that is already over 300
   lines. Each later split of that module promotes the `Literal` to a `StrEnum`; #916 keeps the
   list. Modules are not split for this alone.
2. An enum lives in the lowest layer that uses it. When a domain's `errors` needs an enum that
   sits in `models`, the enum moves down into `errors` and `models` re-exports it, so every
   existing import keeps working. An enum whose pickle path is pinned (`RefKind`, `JobState` and
   the others in `tests/ingestion/jobs-12-types.txt`) stays where it is. Its error constructor
   gets a small enum in `errors` only when the values are the same set.
3. Values do not change. A `StrEnum` member equals its string, so database rows, JSON and pickles
   stay compatible. A type that is pickled gets a test that loads a payload written before the
   change.
4. Lenient inputs stay lenient. A field that accepted any letter case and surrounding spaces is
   typed `Annotated[<Enum>, BeforeValidator(...)]` with a validator that strips and casefolds
   first. An unknown value still returns the domain error code it returned before, not pydantic's
   `validation_error`.
5. A private helper that takes its value from a regex group, a driver or the kernel is typed with
   a `Literal`, and each call site narrows the value with an explicit check or
   `typing.assert_never`. `cast` is not used for this.
6. The OpenAPI and MCP schemas gain `enum` lists. Each changed resource is declared in
   `tests/fixtures/archcompare/intentional-change.json` and listed in the pull request.
7. The rule also reads `type X = str` and `X: TypeAlias = str` with a docstring or a comment that
   lists the values.

## Consequences

- A new documented string fails `just arch-debt --base`. Existing ones are rows in the ledger and
  in `adopted/documented-enum.tsv` until they are converted.
- Clients see the allowed values in the schemas, and the generated TS types narrow from `string`
  to a union. Web code that passed a plain `string` has to hold the union.
- Some enums are imported from `errors` in new code and from `models` in old code. Both names are
  the same class.
- `Literal` types written because of the size limit are a second, smaller debt. The checklist in
  #916 tracks them.

## Alternatives considered

- Keeping enums in `models` and passing `.value` to the error constructors. The constructor then
  takes any string, which is what the rule reports.
- Putting enums in `constants`. The checker reports a class there as `declaration-in-interface`.
- Moving every enum the errors use, pickled ones included, and pinning `__module__`. One wrong pin
  would make stored job payloads unreadable.
