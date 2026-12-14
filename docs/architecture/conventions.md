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
  on the line after it. Pydantic models set `use_attribute_docstrings=True` (the domains' `_Dto`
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
  in `archcheck/constants.py` exempts a builder whose result a framework or `except` dictates. The
  docstring of `archcheck/_builder_tuples.py` lists what the rule misses.
- **Dependencies.** Compare `direct` imports with `resolved` origins behind re-exports. Both
  count distinct first-party modules. `domains` summarizes direct edges. `signals` highlight
  more than 10 callers or 15 dependencies for review. In bootstrap and each domain's module
  or container, the report measures every function and method. It flags more than 15 inputs
  or 15 first-party origins. Parameters of registered CLI commands are user options, so
  the input limit does not apply to those commands. The checker resolves imports through literal
  `Final[str]` module paths in constants before checking layer and peer rules.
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

## Proving a move

Run `just prove-move --base origin/develop` after committing. It compares the merge base with
`HEAD` (`--head <rev>` names another commit) and reads both trees from Git objects, so
uncommitted edits, `export-ignore` attributes and the checkout are irrelevant.

| Exit | Meaning |
|---|---|
| 0 | A pure move. |
| 1 | At least one discrepancy. They are printed with their evidence. |
| 2 | Nothing was proved: a missing revision, a head that is not ahead of the base, no changed<br/>module with a statement, a source that does not parse, a symbolic link among the sources,<br/>a module and a package sharing one import path. |

Only a comparison that ran leaves `reports/move-proof.json`; exit 2 removes an older one. It
holds `base` and `head` (commits), `mechanical`, `compared` (unchanged statements in changed
modules), `moved`, `discrepancies` and `unchecked` (changed files outside the covered sources,
also printed by name). Each entry of `moved` and `discrepancies` has a `kind`, a `name`, `base`
and `head` (`path:line` or a path, empty on the side that lacks it) and a `detail`: a unified
diff, one `name: origin -> origin` line per binding, or the statement's first line.

The proof covers `packages/*/src/**/*.py`. Each module that differs is split into its top-level
statements: functions, classes, assignments together with the docstring below them, and anything
else that runs on import, such as a registration call. A statement is paired with the one of the
same name and the same syntax tree, in its own module first and in another module otherwise. The
tree holds every field but source positions, so decorators, parameters, defaults, annotations,
docstrings and nested bodies all count. Each statement is paired once.

After pairing, every statement of every module is checked, including modules the change did not
touch, and anything the proof cannot follow is a discrepancy.

| Kind | Meaning |
|---|---|
| `changed` | The name exists on both sides with a different tree. The detail is a diff of the two sources. |
| `vanished` | A base statement has no counterpart, or an import nothing in its module read is gone,<br/>so its effect or its name went with it. A rename shows up as `vanished` and `appeared`. |
| `appeared` | A head statement has no counterpart, so it is new code. Also a new top-level package. |
| `duplicated` | A head statement copies one whose counterpart is already taken. |
| `reordered` | Statements that share their old and their new module run in another order,<br/>or the imports that run after a statement changed. |
| `rebound` | Something a statement or a module takes from its surroundings changed (list below). |
| `exports` | A module's `__all__` names another set, appeared, went away,<br/>or is not one literal list of names. |

`rebound` covers:

- a name an unchanged statement reads that resolves to another definition, through imports,
  re-exports, aliases and attributes of imported modules (`module.name`);
- a name the proof cannot resolve: a star import, or a name that is neither bound nor a builtin;
- `__file__`, `__package__`, `__name__`, `__doc__`, `globals()`, `eval` and `exec` in a statement
  whose module or file changed, which includes a module turned into a package;
- an import inside a body, relative or absolute, that leads somewhere else from the new module;
- a `global` write that now lands in another module's namespace;
- a dropped `import a.b` under a reader of `a`, and a changed `from __future__` import;
- a name a module still offers under the same spelling but bound to something else;
- a string constant that still names a removed module or a definition by the path it left
  (`"pkg.old.helper"`, `"pkg.old:helper"`).

A move may change the module a statement lives in, imports its readers no longer need, module
docstrings, comments and layout. A name that moved in the same change counts as the same name,
including through a re-export left behind in the old module. Three things need a pull request of
their own before the move: a rename (dropping a leading underscore is one), a new `__all__`, and
turning a module into a package when its bodies read `__file__` or use relative imports.

- **Not read.** Comments are not part of the tree, which includes `# conventions:` markers and
  type-checker comments. Files outside the covered sources are never read: tests, entry points
  in `pyproject.toml`, documentation. The changed ones are listed in `unchecked`.
- **Not provable from syntax.** The order in which modules import each other, so statements
  that leave one module for several, or the reverse, may run in another order. An import added
  for its effect. Names built at run time (`getattr`, `importlib.import_module`).
- **Not a behaviour check.** A passing proof says the definitions are intact and still wired
  to each other. Schemas, stored types and behaviour are still checked by
  `just compare-revisions`, the tests and the ledger.
