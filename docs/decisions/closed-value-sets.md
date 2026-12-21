# Closed value sets are types

!!! abstract "TL;DR"
    - A value with a closed set of allowed values is typed as an `enum.StrEnum`, or as a
      `Literal` when the set is local to one function or module. A `str` whose documentation
      lists the options is debt, and the `documented-enum` rule reports it.
    - An enum lives in the lowest layer that uses it, and callers import it from there; one that
      `errors` needs lives in the domain's `kinds` module. The module
      it left keeps the name only when the old path is a stored contract, a pickled path or an
      OpenAPI key: the enum then pins `__module__` to that path, as `RefKind` does.
    - Values never change, and inputs that were lenient stay lenient.

| | |
|---|---|
| **Status** | Accepted, 2026-12-14; amended 2026-12-16 (decisions 1, 2, 9, 10 and 11) |
| **Scope** | `packages/*/src`, the architecture report, the OpenAPI and MCP schemas |
| **Issue** | #916, under #802 |
| **Decided by** | The owner set the rule. The maintainer decided the points below under the owner's standing autonomy, 2026-12-14, and the amendments of 2026-12-16 |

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
   size limit is no reason for a `Literal`. A new enum goes in the domain's `kinds` module
   (decision 11). A module over 300 lines that has to change for it, `kinds` included, first
   becomes a package by a pure rename in its own commit (`models.py` to `models/__init__.py`).
   A package `__init__` that holds code fails `missing-exports`, so a second commit moves the
   code on to `models/_unsplit.py`, or straight into its topic modules, and leaves `__init__`
   re-exporting it. Git pairs the old module with the file that keeps most of it, so its rows
   follow. Neither move may add or raise a ledger row. A `single-importer` row does not
   disappear because the code sits behind the package interface: an interface that hands out
   the whole module is no reason to keep a function public (#932). `_unsplit.py` is staging, with an issue for
   its split, and nothing outside its package imports it (`tests/architecture/test_unsplit_modules.py`).
2. An enum lives in the lowest layer that uses it. When a domain's `errors` needs an enum that sits
   in `models`, the enum moves down into that domain's `kinds` (decision 11), and `errors`, `models`
   and callers import it from there. An error constructor takes the full shared enum, never a subset
   enum: which members one error can carry is a runtime rule, not a second type. By default `models`
   imports a moved enum only for its own fields and does not re-export it: a second public path to
   one name is a `duplicate-export` finding ("A name has one home",
   `docs/architecture/conventions.md`). Each moved import changes in place, with no line added. The
   exception is an enum whose old `models` path is a stored contract: the path is in a stored pickle
   list (`tests/ingestion/jobs-13-types.txt`), or the enum's OpenAPI key is built from it. That enum
   pins `__module__` to the old path, `models` keeps the name resolvable, and a test loads a pickle
   written before the move. `duplicate-export` already exempts a path in a stored list. `RefKind`
   moved this way into `ingestion/kinds.py` (#916), and `VersionOrigin` after it (#877): their paths
   are in `jobs-13-types.txt`, and `RefKind`'s OpenAPI key is
   `exactdocs__ingestion__models__RefKind`. The same check applies to `JobState`. Its path is in no
   stored list and its OpenAPI key is `JobState`, so today it would get no re-export.
   `ManifestState`, which #945 had moved down into `catalog/errors`, moved on into
   `catalog/kinds.py` (#916) with neither a pin nor a re-export: no stored list names it and no
   schema has its key.
   Errors that move into an `errors` package go straight into their topic modules, never into
   `_unsplit.py`: a pickled step error records its module, so `jobs-13-errors.txt` lists the new
   paths, and a path listed there must stay importable until `STEPS_VERSION` changes.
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
9. An open set stays text. A field that carries any error's code, such as
   `SyncedVersion.error_code`, is not typed as an enum of the codes its docstring happened to
   name. Its docstring says the set is open and gives its values as examples. A type for error
   codes is used where the codebase has one.
10. `JobKind` and `RepositoryUrl.transport` become `StrEnum`s in a small public module that
    `models` imports, and the `NewType` with its `Final` constants is deleted. The pickled job
    types keep their module paths because they do not move. A stored job holds `kind` as a plain
    `str`, and a member equals its string, so a test loads a job pickled before the change and
    compares its `kind` with the enum.
11. That small module is `kinds`, an optional standard module of every domain, between `constants`
    and `errors` in the layer order. The owner's rule makes a closed set a type, and a set that
    `errors` needs has to live below it, where `constants` cannot hold a class. `kinds` may import
    `constants`, not the other way round. It holds closed value sets as `StrEnum`s and the
    module-level `Final` sets made of them (`IMPORT_KINDS`, `JOB_KINDS`, `CHANGE_JOBS`). It holds no
    other class and no function. An enum there holds its members only, each with its docstring, and
    at most a `__module__` pin; it may extend another enum of the same module. An enum that needs a
    method or a property stays in `models`, because `kinds` holds the set of values and `models` the
    logic around them. A `Final` there names one of the module's enums in its annotation
    (`frozenset[JobKind]`, `dict[str, JobKind]`, `JobKind`); any other fixed value, such as a limit,
    belongs in `constants`. Code uses the members themselves (`JobKind.IMPORT`), not aliases of
    them. Readers import those sets from `kinds`; `constants` does not pass them on. The
    architecture checker enforces this: another class, a function or a method on an enum in `kinds`
    is a `wrong-declaration`, and a value there that is not `Final`, or whose annotation names none
    of the module's enums, a `misplaced-constant`. `docs/architecture/domains.md` and
    `conventions.md` describe the module.

## Consequences

- A new documented string fails `just arch-debt --base`. Existing ones are rows in the ledger and
  in `adopted/documented-enum.tsv` until they are converted.
- Clients see the allowed values in the schemas, and the generated TS types narrow from `string`
  to a union. Web code that passed a plain `string` has to hold the union.
- An enum that moved down is imported from `kinds`, so the move changes every import of it. A
  pinned enum's old path also stays valid, for stored pickles and the OpenAPI document.
- A conversion that needs a new enum in an oversized module waits for that module's rename into
  a package. #916 lists which rows wait for which change.
- `JobFinishedError` still takes text. Moving `JobState` into `kinds` means
  `ingestion/adapters/driving/mcp.py` imports it from there: one more line in a module over the
  size limit, and `models` cannot pass the name on, because no stored contract names its
  `models` path (decision 2). It waits for that adapter's split.

## Alternatives considered

- Keeping enums in `models` and passing `.value` to the error constructors. The constructor then
  takes any string, which is what the rule reports.
- Putting enums in `constants`. The checker reports a class there as `declaration-in-interface`.
  Decision 11 gives them `kinds` instead, so `constants` stays free of classes.
- Putting `JobKind` in `errors`, the lowest layer that may hold a class before decision 11. It is
  not an error, and the sets made of it would still have nowhere to live.
- Moving every enum the errors use, pickled ones included, and pinning `__module__`. One wrong pin
  would make stored job payloads unreadable. Amended by decision 2: a public enum may move with a
  pin and an old-pickle test, one enum at a time.
- A subset enum for an error constructor (`succeeded`, `failed`, `cancelled` for
  `JobFinishedError`). Rejected on 2026-12-16: it is a second type for one set.
