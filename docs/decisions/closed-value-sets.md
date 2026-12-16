# Closed value sets are types

!!! abstract "TL;DR"
    - A value with a closed set of allowed values is typed as an `enum.StrEnum`, or as a
      `Literal` when the set is local to one function or module. A `str` whose documentation
      lists the options is debt, and the `documented-enum` rule reports it.
    - An enum lives in the lowest layer that uses it, and callers import it from there. The module
      it left does not re-export it.
    - Values never change, and inputs that were lenient stay lenient.

| | |
|---|---|
| **Status** | Accepted, 2026-12-14 |
| **Scope** | `packages/*/src`, the architecture report, the OpenAPI and MCP schemas |
| **Issue** | #916, under #802 |
| **Decided by** | The owner set the rule. The maintainer decided the points below under the owner's standing autonomy, 2026-12-14 |

## Context

`JobSummary.kind` was a `str` whose docstring listed eight job kinds. The type checker accepted
any string there, the OpenAPI and MCP schemas said nothing about the allowed values, and the web
client got `string`. The scan finds 68 such fields, parameters, results and aliases. Converting them raised
questions the rule alone does not answer: where an enum goes when `errors` needs it, what to do
when the module it belongs in is over the size limit, and what happens to inputs that accept
`BM25` today.

## Decision

1. The type enforces a closed set. `enum.StrEnum` is the default. `Literal[...]` is for a set
   local to one function or module, such as the `marker` of one private helper. Where the
   standard library already has the type, use it: `http.HTTPMethod` for a request method. The
   size limit is no reason for a `Literal`. A module over 300 lines that needs a new enum first
   becomes a package by a pure rename in its own commit (`models.py` to `models/__init__.py`).
   A package `__init__` that holds code fails `missing-exports`, so a second commit moves the
   code on to `models/_unsplit.py`, or straight into its topic modules, and leaves `__init__`
   re-exporting it. Git pairs the old module with the file that keeps most of it, so its rows
   follow. The enum goes in a new private module there (`models/_job_kinds.py`), re-exported
   from `__init__`. Neither move may add or raise a ledger row. A `single-importer` row that
   disappears only because the code sits behind the package interface is hidden, not paid: it
   stays in `adopted/single-importer.tsv` (#932). `_unsplit.py` is staging, with an issue for
   its split, and nothing outside its package imports it (`tests/architecture/test_unsplit_modules.py`).
2. An enum lives in the lowest layer that uses it. When a domain's `errors` needs an enum that
   sits in `models`, the enum moves down into `errors` and every caller imports it from there.
   `models` imports it only for its own fields and does not re-export it: a second public path
   to one name is a `duplicate-export` finding ("A name has one home",
   `docs/architecture/conventions.md`). Each moved import changes in place, with no line added.
   Errors that move into an `errors` package go straight into their topic modules, never into
   `_unsplit.py`: a pickled step error records its module, so `jobs-12-errors.txt` lists the new
   paths, and a path listed there must stay importable until `STEPS_VERSION` changes. An enum
   whose pickle path is pinned (`RefKind`, `JobState` and the others in
   `tests/ingestion/jobs-12-types.txt`) stays where it is. Its error constructor gets a small
   enum in `errors` only when the values are the same set.
3. Values do not change. A `StrEnum` member equals its string, so database rows, JSON and pickles
   stay compatible. A type that is pickled gets a test that loads a payload written before the
   change.
4. Lenient inputs stay lenient. The retrieval mode fields accepted any letter case and
   surrounding spaces, and an unknown mode returned `UnavailableModeError` with the modes this
   instance offers. Only the use case knows that list, so the request field stays text:
   `Annotated[str, StringConstraints(max_length=...), WithJsonSchema(...)]`, with a schema that
   lists the `RetrievalMode` values. Nothing is converted at the boundary. The use case reads
   the name as before, a mode is echoed in an error as it was sent, and an over-long or
   non-string value fails with the same `string_too_long` and `string_type` errors as any text
   field. A union `RetrievalMode | str` changed both of those errors.
5. A private helper that takes its value from a regex group, a driver or the kernel is typed with
   a `Literal`, and each call site narrows the value with an explicit check or
   `typing.assert_never`. `cast` is not used for this. The narrowing helper goes in a small
   private module next to the adapter when the adapter is over the size limit.
6. The OpenAPI and MCP schemas gain `enum` lists. Each changed resource is declared in
   `tests/fixtures/archcompare/intentional-change.json` and listed in the pull request.
7. The rule also reads `type X = str`, `X: TypeAlias = str` and `NewType("X", str)` with a
   docstring or a comment that lists the values, and fields typed through such an alias. An alias
   of `str` with two or more constants declared with it is a closed set by structure and is
   reported without any list in its documentation. That gives `JobKind` its ledger row.
8. An enum keeps its class name as its OpenAPI component name (`Role`, `LibraryRole`), so the
   generated TS types are named like the Python ones.

## Consequences

- A new documented string fails `just arch-debt --base`. Existing ones are rows in the ledger and
  in `adopted/documented-enum.tsv` until they are converted.
- Clients see the allowed values in the schemas, and the generated TS types narrow from `string`
  to a union. Web code that passed a plain `string` has to hold the union.
- An enum that moved down is imported from `errors` everywhere, so the move changes every import
  of it.
- A conversion that needs a new enum in an oversized module waits for that module's rename into
  a package. #916 lists which rows wait for which change.

## Alternatives considered

- Keeping enums in `models` and passing `.value` to the error constructors. The constructor then
  takes any string, which is what the rule reports.
- Putting enums in `constants`. The checker reports a class there as `declaration-in-interface`.
- Moving every enum the errors use, pickled ones included, and pinning `__module__`. One wrong pin
  would make stored job payloads unreadable.
