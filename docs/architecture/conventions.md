# Python conventions

!!! abstract "TL;DR"

    - Ports are `Protocol`s, never ABCs; everything is a frozen, slotted, keyword-only dataclass
      unless a marked comment says why not.
    - Constants live in `constants.py`, typed `Final` and documented; a set made of a closed set
      of values may live beside it in `kinds.py`. Everything else is private unless re-exported.
    - Every function, field and MCP tool is documented in Google style, and a checker enforces it.
    - The rules are enforced by tests, ruff, ty and fallow ([What enforces it](#what-enforces-it)).

## Rules

- **`Protocol`, not ABC.** Ports are structural. Adapters and use cases never inherit from them;
  `ty` checks conformance where they are wired (`CatalogModule.build(repository=...)`).
  Importing `abc.ABC` is banned by ruff.
- **Composition before inheritance.** A class holds its collaborators as fields. Errors, enums,
  DTOs, ports, a library's extension point and variants of an index backend may inherit. So may
  one class cut across private modules of its own package: one line of dataclasses, no overrides,
  and only the last one is built or exported. Past three classes, say why in the pull request
  ([record](../decisions/inheritance.md)).
- **Immutable by default.** `@dataclass(frozen=True, slots=True, kw_only=True)` for entities,
  value objects, use cases, modules and adapters; `ConfigDict(frozen=True, extra="forbid")` for
  DTOs. A dataclass that cannot follow it says why on its decorator line, with a non-empty reason
  (several markers are comma-separated):

    | Marker | Drops | Example |
    |---|---|---|
    | `# conventions: allow-mutable-dataclass -- <reason>` | `frozen` | |
    | `allow-positional` | `kw_only` | a one-field value object built like a conversion,<br/>Starlette middleware |
    | `allow-dict` | `slots` | |
- **Constants in `constants.py`.** A module-level constant (an `UPPER_CASE` name, or anything
  `Final`) lives only in its package's `constants.py`, or in a private topic module of a
  `constants/` package (`constants/_git.py`, see `ingestion`). The package's `__init__.py`
  re-exports the names read outside the domain, and the domain's own modules import the rest from
  the topic module ([record](../decisions/domain-constants.md)). Bootstrap's subpackages each
  keep their own `constants.py`, and nothing re-exports them
  ([record](../decisions/bootstrap-constants.md)).
    - Each is typed `Final[<type>]` and followed by an attribute docstring:

        ```python
        SESSION_IDLE: Final[timedelta] = timedelta(days=7)
        """Idle time after which a web session expires."""
        ```

    - `constants` is a domain's innermost layer: it imports only the kernel and the standard
      library, so a value that needs a domain type is keyed by the enum's values (`"queued"`, not
      `JobState.QUEUED`) or becomes a method.
    - Module-level framework objects (SQLAlchemy tables and clauses, a `TypeAdapter`, a parser, a
      lock) are not constants: they stay with the adapter that uses them and are named in lower
      case.
    - Lower case is reserved for such objects. A fixed value (a number, a string, a pattern, a set
      or mapping of literals) is a constant whatever its name. The report flags lower-case
      fixed data as well as uppercase and `Final` declarations. The existing mandatory checks
      retain their scope until the baseline is in place.
    - Enum members and `__all__` are not constants.
    - The one other home for a `Final` is a domain's `kinds` module, next to the closed value set
      it is made of: `IMPORT_KINDS: Final[frozenset[JobKind]]` lives in `ingestion/kinds.py` with
      `JobKind`. `kinds` holds `StrEnum`s and such sets only, no other class and no function, and
      sits between `constants` and `errors` in the layer order. Its enums hold members only, and
      a `Final` there whose annotation names none of the module's enums is a
      `misplaced-constant` (`docs/decisions/closed-value-sets.md`, decision 11).
    - A chained assignment (`A = B = 1`) and an assignment in a module-level `if`/`try`/`with`
      block define constants too.
- **Narrow, named packages.** A package directory holds at most 9 modules beside its
  `__init__.py`; past that, group them into subpackages. Subpackages and anything under
  `migrations` do not count.
    - Three or more siblings that share a first word (`ai_endpoint.py`, `ai_models.py`,
      `ai_sdk.py`) belong in a subpackage named after it (`ai/endpoint.py`, `ai/models.py`,
      `ai/models_sdk.py`). A leading underscore is ignored. A first word that is a verb or a negation
      names one use case per module and no package, so `no`, `get`, `list`, `check`, `save`,
      `delete`, `set`, `find`, `make` and `build` are skipped.
    - A module name does not repeat its package, in singular or plural: `cli/cli_library.py`
      becomes `cli/library.py` and `providers/get_provider.py` becomes `providers/get.py`.
    - The last word of a module name says something. `wiring`, `utils`, `util`, `helpers`,
      `helper`, `misc`, `common`, `stuff` and `impl` do not, alone (`utils.py`) or after
      other words (`text_utils.py`).
    - The report calls these `package-width`, `module-family` and `module-name`. Existing cases
      are in the debt ledger and can only shrink; the first two count modules, so a ledger
      row's number is how many modules are over the limit.
- **Private by default.** A private module belongs to its domain. For example, ingestion may
  import its own `constants._asciidoc` and `models._user`. A private constant can be imported
  within the domain. Other private symbols stay in the defining module. For callers outside
  a domain, including bootstrap, an import is public when neither the imported name nor any
  module path segment starts with an underscore. Python dunder names such as `__version__`
  are metadata and exempt from the private-name and constant checks. Bootstrap can import
  `ProviderProfile` directly from `exactdocs.retrieval.models`. Package re-exports still need
  to match `__all__`. Empty package markers need no export list. Layer and peer rules apply
  independently, so domains still cannot import peers.
- **Docstrings everywhere, Google style.** Every function, method and nested function has one,
  private ones included (ruff's own rules skip them). It lists every parameter under `Args:`
  (`self`/`cls` excluded), the result under `Returns:` (`Yields:` for a generator; a property
  describes the attribute instead) and raised domain errors under `Raises:`.
- **MCP tool descriptions come from a constant.** FastMCP publishes a tool function's docstring
  as the tool's description, `Args:` and `Returns:` included. So a new tool passes
  `description=` from a `Final` string in its domain's `constants.py` (written for the agent that
  picks the tool) and keeps a full Google docstring on the function, as `article_outline` does.
  The conventions test fails on any undocumented tool function.
- **Field docstrings.** Every dataclass field and every pydantic field has an attribute docstring
  on the line after it. Pydantic models set `use_attribute_docstrings=True` (the domains' DTO
  bases do), so the docstring is the field's description in OpenAPI and the MCP tool schemas;
  `Field(description=...)` is only for descriptions shared through a constant.
- **Use cases are callables.** `await catalog.list_libraries()` reads like the port name, and any
  `async def` with the same signature is a valid test double.
- **Explicit composition root, no DI container.** `bootstrap/container.py` builds everything
  once, in plain code. Tests build modules directly with in-memory adapters.
- **Python 3.14 idioms.** Lazy annotations (PEP 649, no `from __future__` and no
  `TYPE_CHECKING` blocks), `type` aliases (PEP 695), `typing.Self`, `NewType` for identifiers.
- **Errors.** Domains raise kernel error subclasses (`NotFoundError`...). The HTTP adapter maps
  them to status codes in one place (`bootstrap/http.py`); MCP returns them as tool errors.
- **Async all the way.** Ports are `async`; synchronous libraries are wrapped in adapters.

## Source architecture report

Run `just arch-report` from the repository root. Read `reports/architecture-python.json`
and `reports/architecture-web.json`. Run `just arch-debt` to check the committed list and
`just arch-debt --base "$(git merge-base origin/develop HEAD)"` to check for growth.
The [debt policy](../decisions/debt.md) explains how to record a reduction or a split. `just arch` still enforces the existing Python rules, checks the checker itself and verifies
bridge directions and optional backend factories. Run
`pnpm test scripts/architecture.test.mjs` in `web/` for the TypeScript fixtures.

- **Scope.** Python includes `packages/*/src` except the bundle at
  `packages/exactdocs/src/exactdocs/_web/`. Alembic
  migrations still count for size and dependencies. Their historical values and required
  metadata stay in the migration. The constants check also exempts `__version__`, type
  declarations and empty mutable registries. The web inventory covers TS and TSX in
  `web/src`, excluding `*.test.ts(x)`, `*.spec.ts(x)` and `web/src/test/setup.ts`. Helpers in test
  directories still count.
- **Size.** Count each LF and one final nonempty unterminated line. A CRLF counts once.
  Comments and blank lines count. The ceiling is 300 physical lines, even for one definition.
  The two generated web files still appear in the report. Only `src/routeTree.gen.ts` and
  `src/shared/lib/api-schema.d.ts` are exempt from size debt. The two analyzers read shared
  thresholds from `web/scripts/constants.json`, which also lists the exact paths and reasons.
- **Web directory width.** A directory under `web/src` holds at most 9 source files
  (`MAX_MODULES` in `web/scripts/constants.json`, pinned to the Python package limit). The
  files directly in it count; test files, `web/src/test/setup.ts`, the two generated files
  and subdirectories do not. `web/src/routes` counts like any other directory: each route
  module directly in it is one file, so a new route goes into a route directory
  (`routes/_app/…`, which TanStack Router reads the same way) once `routes` is over the limit.
  The report calls it `package-width` with the file count as its value; the directories
  over the limit when the rule came are in the debt ledger and can only shrink.
- **Responsibilities.** Keep one class per file and keep free functions separate from classes.
  A Python declaration module may group related models, DTOs, Protocols or errors by capability.
  Models may expose public pure business functions alongside classes. Private helpers can
  live in a functions-only module. A DTO file containing classes has no free functions.
  Settings sections in bootstrap follow the DTO rule. The kernel's listing, pagination and
  network modules follow the model rule. Error reasons and warnings may accompany related
  errors. Reviewers judge purity and whether declarations share one topic.
- **Web constants and privacy.** Put fixed data, enums and static constants in `constants.ts`,
  `constants.tsx`, a `constants/` directory or `src/shared/config/`. Private modules can be
  imported anywhere inside their own feature or shared area. Other areas use public modules.
- **Builder results.** In bootstrap and each domain's module or container, return named records
  for two or more fields. A positional pair such as `tuple[bytes, bytes]` can silently swap
  the two keys. The report counts each returned tuple display of two or more items, including
  one bound to a local name above the return, or one fixed-size annotation when a builder
  forwards the result. It follows type aliases, `NewType`, nullable types, `Annotated` and
  awaitables. A slice of a display (`(a, b)[::-1]`), a sum of displays (`(a,) + (b,)`) and
  `tuple(...)` or `builtins.tuple(...)` of one count as the display. A display counts under
  `tuple[T, ...]` too, because two keys of one type fit that annotation. A forwarded
  `tuple[T, ...]`, a display with a starred item and a display returned under `Sequence`,
  `Iterable` or another abstract collection remain collections. `DICTATED_RESULTS` in
  `archcheck/constants/_results.py` exempts a builder whose result a framework or `except`
  dictates; a test pins its entries and fails when one no longer names a function. The
  docstring of `archcheck/builders/_tuples.py` lists what the rule misses.
- **Closed value sets.** When a value has a closed set of allowed values, its type says so: an
  `enum.StrEnum`, or a `Literal` for a set local to one function or module. The report flags
  text (`str`, `str | None`, a collection of `str`, or an alias or `NewType` of `str`) whose
  documentation lists two or more code-quoted values as alternatives: joined by "or", `/` or
  `|`, or after "one of", "either" or "allowed values". It reads attribute docstrings, `Args:`,
  `Returns:` and `Yields:` entries, property docstrings, `self.x: str` in a method, any call's
  `description=` or `help=` (`Field`, `Query`, `Parameter`), also through a module constant, an
  f-string or `+`, and the docstring or comments of an alias. An f-string that joins a tuple
  constant, such as `{', '.join(USER_SORT_FIELDS)}`, reads as that constant's values in code
  quotes, whichever module declares it (`archcheck/closed_sets/_text_tuples.py`). An alias of `str` with two
  or more constants declared with it (`A: Final[X] = X("a")`, `A = X("a")`, and `A: X = ...` in
  a module; in a class body only `Final`, `ClassVar` and unannotated constants count, since any
  other annotated assignment there is a field default) is reported whatever its
  documentation says (`archcheck/closed_sets/_text_aliases.py`). Examples ("e.g."), open sets
  ("`admin` or `user`, or the group's name") and formats such as `/owner/repo` do not count.
  `DOCUMENTED_ENUM_EXCEPTIONS` in `archcheck/constants/_documented_enums.py` lists the reviewed
  false positives as `domain/module:Owner.field` with a reason each, and a test fails an entry
  that no longer matches a finding. A real closed set never goes there. The rule does not read
  `dict` keys, `*args` and `**kwargs`, lists joined by "and", bare comma lists or values in
  double quotes; the docstrings of `archcheck/closed_sets/_documented_enums.py` and
  `archcheck/closed_sets/_value_lists.py` list these limits.
  [Closed value sets are types](../decisions/closed-value-sets.md) says where an enum goes and
  when a `Literal` is enough.
- **Docstrings that stay.** A change keeps the docstrings its merge base had. The debt job
  takes one diff against the merge base and reads both sides of each changed Python file
  under `packages/*/src`: module docstrings, classes, functions and the string under a
  constant, a field or a `type` alias, also inside a module-level `if` or `try`. A place
  that lost its docstring is `docstring-removed` and fails, and a docstring without a word
  counts as lost. A docstring with fewer words is `docstring-shortened`. It passes, and the
  reviewer decides. Cutting an explanation to fit a module under 300 lines shows up there.
    - A docstring follows its definition: the same name in the same file, then the same
      name in another changed file when it is documented there or has the same signature
      and body, then a function or class with the same signature and body under a new
      name. Docstrings are left out of the body that is compared, and so is a leading
      underscore on a name, because `_Dto` becomes `Dto` once its subclasses sit in other
      modules. An undocumented, different definition that shares a name is no move. A
      file keeps its place through a rename, and the module docstring of `x.py` belongs to
      `x/__init__.py` once that exists. Moving code with its text intact reports nothing.
    - Of two definitions with one name, each is paired once and keeps its own text.
    - A documented definition that found no pair is `docstring-gone`. That covers deleted
      code and a definition renamed and edited in one change. It passes, with the text shown.
    - On GitHub each finding is an annotation on its file in the Files changed view, and the
      findings that pass are appended to the job summary with the lost lines. The findings
      are printed before the ledger is checked, so a ledger failure does not hide them.
    - Word count is the whole measure of shortening, so filler of the same length passes
      unseen. The docstring of `archcheck/docstrings.py` lists the other limits.
- **Exposure.** A public module-level function that exactly one other module of its domain
  uses is `single-importer`: move it next to that importer, or make it private there.
  `tag_sources` in `catalog/use_cases/text.py` with one caller in `catalog/use_cases/` is the
  example. A use counts through an alias, a module attribute and a package facade. A facade
  that only re-exports is no importer, and neither are tests or evals.
    - Some single importers need the public name and are not reported. One is an importer in
      another domain. The other concerns a function in a private module (`_x.py`, or
      anything under a `_pkg/`). Take the package that holds the outermost private part of
      its path. An importer inside that package needs the public name, because
      `private-symbol` forbids a private name across modules. An importer outside that
      package is reported, whether it reads the function from the package's `__init__.py` or
      from the private module (#932). Otherwise moving `models.py` to `models/_unsplit.py`
      behind a re-exporting `__init__.py` would clear its findings with no function moving.
      The checker's own tools (`archcheck`, `moveproof`) leave this rule out of their
      self-checks: one orchestrator calls each check through its subpackage's `__init__.py`.
    - A function in a package `__init__.py` or in a constants module is checked like any
      other. A public alias of a private function (`run = _run`, `run = partial(_run, 1)`)
      and a public lambda count as functions. Another call that takes a function, such as
      `ROUTES = register(_handler)`, binds something else and is not checked. Classes are left alone, because a class keeps a file of its own.
    - The message recommends the move only when the importer sits in the same layer and
      stays within `MAX_LINES` with the function added. Otherwise it names the importer and
      stops.
    - A name has one home. A module that lists an imported name in `__all__`, or that another
      module imports the name from, is a second path: `duplicate-export`, reported on the
      module that passes the name on. A transport that re-exports text helpers from a sibling
      is the example. A package `__init__.py` may export what is defined below it, at any
      depth. A constants module may bind another constant under a new name, and nothing else;
      the renamed constant is its own, so a `constants/` package passes it on from below.
    - A `dtos` or `ports` module (`BOUNDARY_LAYERS`) may pass on a name from an inner layer
      of its own domain while only driving adapters and other domains read it there. Those
      readers may not import the inner layer, so `catalog/dtos/__init__.py` re-exporting a
      model enum for a bridge is not a finding. A use case or a driven adapter that reads the
      name from the same place can import its home, so that makes it a second path.
    - `EXTERNAL_CONTRACTS` in `archcheck/constants/_contracts.py` and the stored step types in
      `tests/ingestion/jobs-*-types.txt` and `jobs-*-errors.txt` exempt names that something
      outside the source reaches by path. The lists are read when the report runs, and a
      report without any of them fails.
    - Known limits: a second module that only binds the function (`_KEEP = tag_sources`) is a
      second importer, because uses are counted and calls are not told apart from other
      reads. A finding sits on the definition, so removing one of two callers reports a file
      the change did not touch. The docstring of `archcheck/dependencies/_exposure.py` lists
      the rest.
- **Rule names.** Every rule name is a member of `Rule` in `archcheck/rules.py`, a `StrEnum`.
  Checker code names a rule through it, and the ledger and reports keep the plain text.
- **Dependencies.** Compare `direct` imports with `resolved` origins behind re-exports. Both
  count distinct first-party modules. `domains` summarizes direct edges. `signals` highlight
  more than 10 callers or 15 dependencies for review. In bootstrap and each domain's module
  or container, the report measures every function and method. It flags more than 15 inputs
  or 15 first-party origins. Parameters of registered CLI commands are user options, so
  the input limit does not apply to those commands. The checker resolves imports through literal
  `Final[str]` module paths in constants before checking layer and peer rules.
- **Builder origins.** A builder is charged for the modules it names and for those named by
  every function and class of its own module that it reaches, at any depth. Moving a
  constructor call into a helper or a local class therefore leaves the count unchanged.
  Naming a helper reaches it, whether the builder calls it, binds it to another name or passes
  it on. A class stands for its body and every method, so building it reaches `__init__` and
  `__post_init__`, and so does a parameter or class field annotated with it. `self` and `cls`
  reach the one method or annotated field they name. A module reached twice counts once. A
  helper in another module counts as that module alone, so moving wiring into a sibling
  module is the intended way to bring a builder under the limit, as #853 and #857 did for
  the container. A record field the builder reads counts too (#980): reading
  `catalog.searchable` on a parameter or local annotated with a first-party class (a record,
  wherever it is defined) charges the modules that the field's annotation names, as a
  parameter annotated with them would. A field annotated with one record continues the read,
  so `shared.backends.chunks` charges the module of `Backends` and that of the chunk
  repository. A record the builder passes on without reading a field counts once, as before.
  The report gives three lists per builder: `origins`, `expanded_origins`, and
  `field_origins`, the origins only record fields bring. The finding names the modules
  reached only through helpers and says how many came only through record fields. The
  docstrings of `archcheck/builders/_reach/_follow.py` and
  `archcheck/builders/_records/_reads.py` list what the rule misses and where it counts too
  much.
- **Boundaries.** ArchUnit and the report share framework patterns. A capability port without
  a direction, such as `ports/_search.py`, follows the driven restriction on importing DTOs.
  A `ports/__init__.py` may re-export both sides. The checker reads bridge names from
  `bootstrap/bridges/__init__.py` (`__all__`) and checks them wherever they move.
  For other bootstrap classes the report looks for both sides on annotated fields.
- **Limits.** The analyzers parse source without loading the app. Computed imports are flagged
  when recognized. Arbitrary runtime aliases and monkeypatches can change the graph.
  The web script uses the locked TypeScript 5.9 compiler API through the development alias
  `ts-compiler`. The app still builds with the TypeScript 7 CLI.

## What enforces it

| Rule | Enforced by |
|---|---|
| Domain isolation, layer direction, adapter rules, framework-free core,<br/>no cycles, kernel purity | ArchUnitPython,<br/>`packages/exactdocs/tests/architecture/test_architecture.py` |
| Fixed module set per domain, driving/driven split | same file (filesystem check) |
| Registered bridges form an acyclic graph of approved domain pairs;<br/>each bridge sits under its consumer | `test_bridge_direction.py` |
| No domain imports `cryptography` (the secret box is bootstrap's) | `test_architecture.py` |
| No `abc.ABC`, no relative imports, every ruff rule incl. preview,<br/>Google docstrings that document every returned value and raised exception | ruff[^ruff] |
| Constants placement, `Final` and docstrings; docstrings on every function<br/>with complete `Args:` / `Returns:`; field docstrings; `use_attribute_docstrings`;<br/>dataclass flags and exception markers | `test_conventions.py`[^conventions] |
| A `str` whose documentation lists its allowed values is an enumeration (`documented-enum`) | the architecture report (`archcheck/closed_sets/_documented_enums.py`) and the<br/>[debt ratchet](../decisions/debt.md), `just arch-debt` |
| At most 9 modules per package directory, no three siblings with one first word,<br/>no module name that repeats its package or ends in a filler word | the architecture report (`archcheck/shape/_package_layout.py`) and the<br/>[debt ratchet](../decisions/debt.md), `just arch-debt` |
| A change removes no docstring; shortened ones are printed for review | `check_debt.py --base` (`archcheck/docstrings.py`),<br/>the *Architecture debt* job, `just arch-debt --base` |
| A public function has more than one importer, or one that needs the public name;<br/>a name is exported from one module | the architecture report (`archcheck/dependencies/_exposure.py`) and the<br/>[debt ratchet](../decisions/debt.md), `just arch-debt` |
| Every package's `__init__.py` says what it holds | ruff `D104` for public packages;<br/>`test_every_private_package_says_what_it_holds` for `_` ones |
| Each domain's `README.md` matches its docstrings; every module and top-level subpackage<br/>of a domain, bootstrap and the kernel has a docstring (`test_every_module_has_a_docstring`);<br/>docs-site links in them point at existing pages. After a merge conflict in a README, rerun<br/>`just readmes` | `test_readmes.py` |
| Protocol conformance, types | ty |
| Web: features don't import each other; `shared` imports no feature;<br/>routes use feature public APIs | fallow (`web/.fallowrc.json`) + Biome `noRestrictedImports` |

[^ruff]: `select = ["ALL"]`, `preview = true`, pydocstyle `google`, pydoclint `DOC201` / `DOC501`
    on `packages/*/src`, `deploy/` and `evals/`. Tests and features are exempt from `D` and `DOC`.

[^conventions]: An AST checker over `packages/*/src`, with a bad and a good fixture per rule. Every
    function must be documented.

## Comparing a move

Run `just compare-revisions "$(git merge-base origin/develop HEAD)" HEAD` after committing.
The [required CI comparison](../decisions/pr-comparison.md) uses the PR's merge base and head.
Use trusted local commits. Each runs in a separate interpreter against the same dependencies,
fixture and workload. Uncommitted application edits are invisible. CI compares every pull
request into `develop`. It skips the release PR into `main`, whose changes were each compared
and declared on their own PR.

The comparison covers generated OpenAPI, MCP definitions keyed by tool name and three calls,
then every retrieval question. It checks ordered BM25 hits and packed responses with hybrid
configured and no model available. The fixture fixes the import clock. No remote model is used.
Last it adds two libraries and calls `resolve-library-id` once per case in `RESOLVE_CASES`
(`archcompare/constants.py`): ranking rules 1 to 6, each name tier and every stop word. Rule 7,
the ID as the last tie-break, has no case, because the names reach the ranking sorted by ID.
The catalog cleans titles and version refs before it stores them, so the listing's flattening
is checked on a description only. A change to long text is printed as a diff of its lines.

The probe records `WEB_DIST`, `MIGRATIONS` and `SKILL_PATH` relative to the extracted packages.
It hashes committed resources including migration Python files. Other Python source, bytecode
and uncommitted web builds stay out of those hashes. All probe imports must resolve on both
revisions, including the bridges, importer and driven adapters used by `fixture_import.py`.
A missing import identifies the affected revision and fails the comparison.

For a move, fix every reported difference. For an intentional behavior change, review the
fields, copy the printed JSON to `packages/exactdocs/tests/fixtures/archcompare/intentional-change.json`
and fill in `reason`. Commit that file and rerun. CI requires the exact fields and digest of
the changed values. A declaration inherited from the base grants no permission.

Run `just arch` and the ingestion tests in `test_step_results.py` and `test_step_errors.py`
as well. The named compatibility exception is `tests/ingestion/jobs-13-types.txt` under
`packages/exactdocs`. Only the replay test may resolve the listed private step classes
dynamically to verify historical pickle paths. A stored type change requires an explicit
[job upgrade](jobs/index.md) decision. `tests/bootstrap/test_model_free.py` checks startup
imports separately.

## Proving a move

Run `just prove-move --base origin/develop` after committing. It compares the merge base with
`HEAD` (`--head <rev>` names another commit) and reads both trees from Git objects, so
uncommitted edits, `export-ignore` attributes and the checkout are irrelevant.

The proof looks for anything a move of top-level statements would not do. It complements review
and does not replace it. Python lets a module change what it does in ways no reading of its
syntax can follow, so a run without findings ends with `No move discrepancies found`, which
means exactly that. [The limits](#what-the-proof-cannot-see) are listed below.

A mechanical pull request over 1,500 changed lines is allowed only with all four of:

1. a proof without discrepancies (`just prove-move` exits 0);
2. green CI;
3. the [contract comparison](#comparing-a-move) at 0 differences, or with every difference
   declared;
4. a review by someone who did not write the change.

| Exit | Meaning |
|---|---|
| 0 | No discrepancy found. |
| 1 | At least one discrepancy. They are printed with their evidence. |
| 2 | Nothing was compared: a missing revision, a head that is not ahead of the base, no changed<br/>module with a statement, a source that does not parse or decode, a symbolic link, a submodule<br/>or a compiled module (`.so`, `.pyd`, `.pyc`, `.pyo`, `.pth`) below the source roots, a module<br/>and a package sharing one import path, or any error in the proof itself. |

Only a comparison that ran leaves `reports/move-proof.json`; exit 2 removes an older one. It
holds `base` and `head` (commits), `passed`, `compared` (unchanged statements in changed
modules), `moved`, `discrepancies` and `unchecked` (changed files outside the covered sources,
also printed by name). Each entry of `moved` and `discrepancies` has a `kind`, a `name`, `base`
and `head` (`path:line` or a path, empty on the side that lacks it) and a `detail`: a unified
diff, one `name: origin -> origin` line per binding, or the statement's first line.

### What it compares

The proof covers `packages/*/src/**/*.py`. Each module that differs is split into its top-level
statements: functions, classes, assignments together with the docstring below them, and anything
else that runs on import, such as a registration call. A statement is paired with the one of the
same name and the same syntax tree: in its own file first, then in the file git says that file
was renamed to, and in any other module otherwise. The tree holds every field but source
positions, so decorators, parameters, defaults, annotations, docstrings and nested bodies all
count. Each statement is paired once.

The recipe asks git which files were renamed (`git diff -M`). A module whose file was renamed
is the same module under its new name: an alias of it (`from pkg import old as lib`) still leads
to it, its names are compared with the names it had, and a module that imported it is looked for
under its own new name. When another file takes the old name, as `cli/__init__.py` does after
`cli.py` became `cli/main.py`, the old name stays with that file.

Every module has one table of its names, built from the compiler's symbol table of each of its
statements. A name leads to the import that binds it and on through re-exports, or to the module
itself when the module defines or assigns it. The value does not matter: two aliases of one type
are two names. When a module binds a name more than once, the last binding that stands directly
in its body is the one that counts, and bindings under an `if` or a `try` below it are kept as
alternatives in their order. An import under `if TYPE_CHECKING:` is its own kind of origin and
never equals an import that runs. After pairing, every statement of every module is checked
against these tables, including modules the change did not touch, and anything the proof cannot
follow is a discrepancy.

| Kind | Meaning |
|---|---|
| `changed` | The name exists on both sides with a different tree. The detail is a diff of the two sources. |
| `vanished` | A base statement has no counterpart, an import nothing in its module read is gone,<br/>a module lost its docstring, its `__getattr__` or its `__dir__`, or a package lost its<br/>`__init__.py` and kept its modules. A renamed definition shows up as `vanished` and `appeared`. |
| `appeared` | A head statement has no counterpart, so it is new code. Also a new top-level package,<br/>an `__init__.py` added to a folder that already had modules, and a `__getattr__` or<br/>`__dir__` an existing module gained. |
| `duplicated` | A head statement copies one whose counterpart is already taken. |
| `unloaded` | A statement that acts on import moved to a module that some module which loaded<br/>its old module no longer loads. The detail names the first such module. |
| `reordered` | Statements that share their old and their new module run in another order, the<br/>imports that run after a statement changed, statements that act run in another order, or a<br/>statement that reads state on import may run before one that acted above it or before a<br/>module that an import above it loaded. |
| `loaded` | An import in a module that exists on both sides loads a module it did not load before. |
| `rebound` | Something a statement or a module takes from its surroundings changed (list below). |
| `exports` | A module's `__all__` names another set, appeared, went away,<br/>or is not one literal list of names. |

`rebound` covers:

- a name an unchanged statement reads that resolves to another definition, through imports,
  re-exports and attributes of imported modules (`module.name`), whether the read is in a body,
  in a class body before the class assigns the name, or in a quoted annotation;
- a name the proof cannot resolve: any name of a module with a star import, an import of a
  name its module does not have, or a name that is neither bound nor a builtin;
- `__file__`, `__package__`, `__name__`, `__doc__`, `globals()`, `locals()`, `vars()`, `dir()`,
  `eval` and `exec` in a statement whose module or file changed, which includes a module turned
  into a package. `dir(thing)` and `vars(thing)` read their argument and do not count;
- an import inside a body, relative or absolute, that leads somewhere else from the new module,
  and an attribute read from a module imported there;
- a `global` write that now lands in another module's namespace;
- a dropped `import a.b` under a reader of `a`, a changed `from __future__` import and a changed
  encoding declaration;
- a name a module still offers under the same spelling but bound to something else;
- a new submodule named like something its package binds, or bound before the change;
- a string constant that still names a removed module or a definition by the path it left
  (`"pkg.old.helper"`, `"pkg.old:helper"`).

### Statements that act

A statement acts on import unless it is a function, a class or an assignment to plain names
whose decorators, calls and base classes are all known to register nothing. That list is `INERT`
in `moveproof/constants.py`: dataclasses, pydantic models and fields, `re.compile`,
`logging.getLogger`, builtin containers and exceptions and a few more. A class of this
repository counts when its own bases do and it binds no `__init_subclass__`, by `def` or by
assignment. A method of a literal counts too, and a method of what it returned, as in
`", ".join(names).upper()`. Everything else acts: a call, an unknown decorator or base class, an assignment to
an attribute or an item, and any `if`, `for`, `try` or `with` block.

A statement that acts and moved has to be loaded by an import in the body of the module it
left. Failing that, every module that imported the old one has to load the new one, and the old
module may hold nothing else that acts. An importer whose file is gone is looked for in the
module its file was renamed to and in the modules its statements went to. Statements that act
and come from one module keep their order: one that stayed runs at its line, one that left runs
at the line of the import that loads its new module.

A statement that only defines something may still read state when it runs.
`SUPPORTED = frozenset(PARSERS)` evaluates `PARSERS` on import, and so does a default argument
or a class body. Such a statement has to run after every statement that acted above it in its
old module, by the same lines. It also has to run after every module the imports above it
loaded, directly or in turn, when that module holds a statement that acts: the import may have
filled what the statement reads. Those modules must be loaded by the imports above the reader in
its new module, or by the imports above the one that brings it back into its old module. A
module that only defines things fills nothing and is not asked for. A module that was renamed,
or whose statements left, is looked for where they went.

A name counts as state unless it is a module, a builtin, or bound once to a function, a class,
a literal or a value annotated with a type that cannot change (`IMMUTABLE` in the constants:
`str`, `int`, `tuple`, `frozenset`, `Path` and a few more). A value built from literals that
cannot change afterwards counts as a literal: a tuple of literals, `frozenset` or `tuple` given
a display of them, and `MappingProxyType` given a dictionary written out in place. A dictionary,
a list or a set stays state, and so does a copy or a view of a name. A class is fixed as a name
only. What is read from it is state (`Plugin.registry`, `Plugin.__subclasses__`), unless the
class is an enumeration or its body binds the attribute once to a literal or a function and no
statement anywhere in the sources assigns to an attribute of that name. An attribute of a
function is state. So is an attribute or an item read from the result of a call, as in
`logging.getLogger("app").level`, unless the call builds a value of an `IMMUTABLE` type
(`Path("/srv").parent`) or is a method of a literal. Outside the repository a module imported
whole and the entries of `INERT` are known, and a name of the standard library is looked up:
`re.DOTALL` is fixed, `os.environ` is state. Any other name of an installed package counts as
state. Plain functions and classes are free to move.

### What a module loads

For each module that exists on both sides the proof follows its body imports and reports a
module that importing it did not load before: an existing module of the repository, a new one
whose statements were not loaded, or an installed package nothing in reach imported. This is how
an eager import added to a package's `__init__.py` shows up, with the optional dependency behind
it. A new module that received statements which were already loaded is followed through its own
imports instead, and so is a package on the way whose `__init__.py` holds only imports. The
standard library is always there and is not reported.

A move into a module that already existed, with an import left behind, makes the old module
load the destination. That is not reported when the destination holds no statement that acts
or reads state and took statements from a module the importer already loaded. A reader of state
in the destination would run earlier than it did. What the destination imports is
still followed. A destination that acts is reported as `loaded`, and such a move needs a reviewer
to accept the finding.

### What may change

A move may change the module a statement lives in, imports its readers no longer need, the
wording of module docstrings, comments and layout. A name that moved in the same change counts as
the same name, including through a re-export left behind in the old module. That re-export may
stand anywhere among the imports, as long as it comes before the statements that used to run
after the definition. A new module may create its own logger with `logging.getLogger(__name__)`,
and a statement that reads its module's logger reads the one of the module it moved to.

A file may be renamed along with the modules that import it. Three things need a pull request
of their own before the move: renaming a definition (dropping a leading underscore is one), a
new `__all__`, and turning a module into a package when its bodies read `__file__` or use
relative imports.

### What the proof cannot see

- **Not read.** Comments are not part of the tree, which includes `# conventions:` markers and
  type-checker comments. Files outside the covered sources are never read: tests, entry points
  in `pyproject.toml`, documentation. The changed ones are listed in `unchecked`.
- **Import order between modules.** The proof places a moved statement at the import that
  loads its new module from the old one. If something else imports the new module first, the
  statement runs earlier, and the proof does not see it.
- **Imports that may not run.** Only imports that stand directly in a module body count as
  loading something. One under `try`, `if` or inside a function is followed for its names and
  not for what it loads. For an installed package the proof compares the module an import names,
  so `from pkg import submodule` is judged as `pkg`.
- **Names built at run time.** `getattr`, `importlib.import_module`, `sys.modules`, what a
  module `__getattr__` answers, and strings other than annotations and dotted paths. Names in
  the type given to `cast` and in annotations of local variables only keep their import from
  being reported as dropped. Attributes are followed on imported modules only: after
  `m = module`, `m.helper` is not.
- **Reads between two bindings.** A module's table holds what a name leads to once the module
  has run. A statement in the same body that reads the name before a later binding replaces it
  is compared against the later one.
- **What an expression does.** Operators, subscripts and attribute reads are taken to compute a
  value and nothing else. The `INERT` and `IMMUTABLE` lists are claims about the listed
  libraries and types that the proof does not check. To tell a constant of the standard library
  from a container it imports that one module of the standard library, and nothing else. A
  read-only view of a dictionary counts as fixed whatever its values hold, and an attribute set
  with `setattr` is not seen as assigned.
- **Which files were renamed.** Git decides that from how similar two files are. A rename it
  misses costs findings: the module is then compared as a deleted one and a new one. A rename it
  reports stands for the module as a whole, and the statements and names are still compared one
  by one.
- **Type-checking guards.** Only `if TYPE_CHECKING:` and `if typing.TYPE_CHECKING:` are read as
  such. Any other spelling is an ordinary branch.
- **Loggers.** A logger named after its module gets another name when the statement moves, and
  the proof accepts that.
- **Not a behaviour check.** A run without discrepancies says the definitions are intact and
  still wired to each other as far as the syntax shows. Schemas, stored types and behaviour are
  still checked by `just compare-revisions`, the tests and the ledger.
