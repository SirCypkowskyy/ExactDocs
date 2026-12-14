# Python conventions

!!! abstract "TL;DR"

    - Ports are `Protocol`s, never ABCs; everything is a frozen, slotted, keyword-only dataclass
      unless a marked comment says why not.
    - Constants live in `constants.py`, typed `Final` and documented. Everything else is private
      unless re-exported.
    - Every function, field and MCP tool is documented in Google style, and a checker enforces it.
    - The rules are enforced by tests, ruff, ty and fallow ([What enforces it](#what-enforces-it)).

## Rules

- **`Protocol`, not ABC.** Ports are structural. Adapters and use cases never inherit from them;
  `ty` checks conformance where they are wired (`CatalogModule.build(repository=...)`).
  Importing `abc.ABC` is banned by ruff. The only inheritance in the codebase is exceptions.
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
  `Final`) lives only in its package's `constants.py`, or in a `constants/` package whose
  `__init__.py` re-exports the public ones from private topic modules (`constants/_git.py`, see
  `ingestion`).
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
    - A chained assignment (`A = B = 1`) and an assignment in a module-level `if`/`try`/`with`
      block define constants too.
- **Narrow, named packages.** A package directory holds at most 9 modules beside its
  `__init__.py`; past that, group them into subpackages. Subpackages and anything under
  `migrations` do not count.
    - Three or more siblings that share a first word (`ai_endpoint.py`, `ai_models.py`,
      `ai_sdk.py`) belong in a subpackage named after it (`ai/endpoint.py`, `ai/models.py`,
      `ai/sdk.py`). A leading underscore is ignored. A first word that is a verb or a negation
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
  forwards the result. It follows type aliases, nullable types, `Annotated` and awaitables.
  A display counts under `tuple[T, ...]` too, because two keys of one type fit that annotation.
  A forwarded `tuple[T, ...]`, a display with a starred item and a display returned under
  `Sequence`, `Iterable` or another abstract collection remain collections. `DICTATED_RESULTS`
  in `archcheck/constants/_results.py` exempts a builder whose result a framework or `except`
  dictates. The docstring of `archcheck/_builder_tuples.py` lists what the rule misses.
- **Exposure.** A public module-level function that exactly one other module of its domain
  uses is `single-importer`: move it next to that importer, or make it private there.
  `tag_sources` in `catalog/use_cases/text.py` with one caller in `catalog/use_cases/` is the
  example. A use counts through an alias, a module attribute and a package facade. A facade
  that only re-exports is no importer, and neither are tests or evals.
    - Some single importers need the public name and are not reported. One is an importer in
      another domain. The other is a function in a private module (`_x.py`, or anything under
      a `_pkg/`) whose importer sits in the package that holds the outermost private part:
      `private-symbol` forbids a private name across modules, so a split forces the helper
      to be public. An importer outside that package is reported.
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
      depth. A constants module may bind another constant under a new name, and nothing else.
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
      the change did not touch. The docstring of `archcheck/_exposure.py` lists the rest.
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
  the container. The report gives both lists per builder, `origins` and `expanded_origins`,
  and the finding names the modules reached only through helpers. The docstring of
  `archcheck/_reach/_follow.py` lists what the rule misses and where it counts too much.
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
| At most 9 modules per package directory, no three siblings with one first word,<br/>no module name that repeats its package or ends in a filler word | the architecture report (`archcheck/_package_layout.py`) and the<br/>[debt ratchet](../decisions/debt.md), `just arch-debt` |
| A public function has more than one importer, or one that needs the public name;<br/>a name is exported from one module | the architecture report (`archcheck/_exposure.py`) and the<br/>[debt ratchet](../decisions/debt.md), `just arch-debt` |
| Every package's `__init__.py` says what it holds | ruff `D104` for public packages;<br/>`test_every_private_package_says_what_it_holds` for `_` ones |
| Each domain's `README.md` matches its docstrings; only the modules in `NO_DOCSTRING_YET`<br/>lack one; docs-site links in them point at existing pages. After a merge conflict in a<br/>README, rerun `just readmes` | `test_readmes.py` |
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
as well. The named compatibility exception is `tests/ingestion/jobs-12-types.txt` under
`packages/exactdocs`. Only the replay test may resolve the listed private step classes
dynamically to verify historical pickle paths. A stored type change requires an explicit
[job upgrade](jobs/index.md) decision. `tests/bootstrap/test_model_free.py` checks startup
imports separately.
