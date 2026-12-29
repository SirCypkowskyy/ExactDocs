# Sources file

!!! abstract "TL;DR"
    - `exactdocs.sources.yaml` declares an instance's libraries in a file you review and keep in
      git.
    - `exactdocs sources plan` shows the diff and writes nothing; `exactdocs sources apply` makes
      the change and is idempotent.
    - What an entry leaves out is not managed, and nothing is removed without `--prune`.
    - `exactdocs sources export` writes the file from an instance's libraries, so an instance
      set up by hand can be put under version control or rebuilt.
    - Only operators (the `admin` role) may plan or apply. The file has no credential field.

`exactdocs.sources.yaml` declares the libraries an instance should have.

- The set of imported docs goes through code review like the rest of your infrastructure.
- A second instance (staging, a fresh volume after a restore) can be rebuilt from it.
- `exactdocs sources plan` shows what would change; `exactdocs sources apply` makes the change.
- `exactdocs sources export` writes the file an existing instance would declare.

```yaml
# yaml-language-server: $schema=https://raw.githubusercontent.com/SirCypkowskyy/ExactDocs/main/docs/schemas/exactdocs.sources.schema.json
version: 1
libraries:
  - url: https://github.com/SirCypkowskyy/acme-payments
    refs: [main, v1.4.0]          # tags, branches or full commit SHAs
    include_paths: [docs/]
    exclude_paths: [docs/archive/]
    tag_rules:
      - {pattern: "docs/api/**", tag: api}
    chunking: {split_level: 2}
    title: Payments            # default: named after the repository's README
    description: Payment APIs and the ledger.
    auto_sync: {tag_pattern: "v*", keep_last: 3}
  - url: https://git.example.com/acme/ledger.git  # a made-up address: put your own here
    id: /acme/ledger-docs         # default: the ID derived from the URL, as when adding a library
    refs: ["2.1"]                 # quote what YAML would read as a number
    auto_sync: false              # turn the scheduled check off
```

The JSON Schema is generated from the server's model:

- committed as [`docs/schemas/exactdocs.sources.schema.json`](schemas/exactdocs.sources.schema.json)
  (`just sources-schema` regenerates it; a test fails when it drifts);
- served at `GET /api/v1/sources/schema`.

With the `yaml-language-server` modeline above, which points at the committed file on GitHub,
editors that use it (VS Code's YAML extension, for one) complete and check the file.

!!! tip "Pin the schema to the version you run"
    Point the modeline at a copy of the file in your repository instead (a relative path works).
    Do not point it at your instance: the endpoint is operator-only like plan and apply, and the
    editor sends no session or token.

!!! note "Operators only"
    Only operators (accounts with the `admin` role) may plan or apply a sources file, with a
    session or an API token; anyone else gets 403 (CLI exit code 5).

## What the file says

- `version: 1` and `libraries`, a list of at most 300 entries. Unknown keys are
  refused, so a typo is a 422 naming the field (CLI exit code 2).
- Each entry has a `url` and `refs` (at least one).
    - A commit is declared by its full SHA: 40 hex characters, or 64 in a SHA-256 repository, in
      any letter case.
    - A short SHA is refused because the version would be named after the full SHA and every plan
      would show it again.
    - `id` defaults to the ID derived from the URL; one ID may appear once.
- `include_paths`, `exclude_paths`, `tag_rules`, `chunking`, `title`,
  `description` and `auto_sync` are optional.
    - **What an entry leaves out is not managed**: plan never reports it and apply never changes
      it, so a library can be tuned in the UI for the settings the file does not declare.
    - Path lists and tag rules are compared as sets after the server's normalization: reordering
      them or spelling a tag in other letter case is no change.
    - A declared empty `include_paths` means every file: the repository's `context7.json` does not
      fill it in.
- `title` (one line, at most 120 characters) and `description` (at
  most 500; empty means none) name a library that the repository README would name wrongly, for
  example six libraries from one repository limited by `include_paths`.
    - A declared value is stored like an edit by hand (`PATCH /libraries/{owner}/{repo}`, with the
      same cleaning), so a later import keeps it.
    - Plan shows a changed one as an update of the library, and it queues no job.
    - Left out, the README (or `context7.json`) still names and describes the library.
- Supported formats: Markdown (`.md`, `.mdx`), reStructuredText (`.rst`, the Sphinx source
  of `doc/build/` or `docs/`), AsciiDoc (`.adoc`, `.asciidoc`: Keycloak's `docs/guides`,
  Spring, Hibernate, Quarkus) and DocBook XML (`.sgml`: PostgreSQL's `doc/src/sgml`).
    - A `.txt` file is read as reStructuredText, but only when an `include_paths` entry names
      `.txt` (`doc/**/*.txt`), so a folder never brings in `requirements.txt`. Likewise an `.xml`
      file is read as DocBook only when an entry names `.xml` (`docs/**/*.xml`), so a folder never
      brings in `pom.xml`; an `.xml` or `.sgml` file whose root element is not DocBook's is
      skipped, and the job says which element it found.
    - Upgrading docutils leaves stored articles unchanged. The next import that reads a
      reStructuredText file converts it again and builds fresh chunks because the article key
      includes the docutils version. This also applies to selected `.txt` files.
    - Every format in one library is imported into the same version.
    - Files that reStructuredText `include` / `literalinclude` or AsciiDoc `include::` name must be
      inside the selected paths to be read; one that is not is listed as a `markup` problem and the
      article is imported without it (an AsciiDoc article also says `Not included: ...` where it
      was).
    - Markdown: DocFX's `[!INCLUDE [title](path)]` (Microsoft's documentation) is replaced by the
      file it names, without its front matter and with its links still right. That file must be
      inside the selected paths too; one that cannot be read leaves the directive in the article
      as it was written, also when it came with an included file, and a `markup` problem that names
      the missing file and the included file that asked for it. A path that starts with `~/` is
      read from the root of the repository. A directive in code stays. An article stored before this
      is stored again at the next import that reads it.
    - AsciiDoc attributes (`:name: value`, also from an included file such as Keycloak's
      `document-attributes.adoc`) are substituted for `{name}`; one the repository does not define
      stays as written. `ifdef` / `ifndef` / `ifeval` are evaluated on them. Nothing is run:
      Asciidoctor extensions and attributes set by a build (`-a name=value`) are not known.
    - AsciiDoc and reStructuredText: a table whose spans, repeated cells or short rows would write
      far more than its source holds is kept as its source text, with a `markup` problem. The
      limit is the budget of 2,097,152 characters an article has for repeated text.
    - DocBook: each file is its own article, its titled sections (`chapter`, `sect1`...,
      `refentry`, `refsect1`...) the outline and the chunk boundaries. The entities its own
      DOCTYPE declares, those the book's DOCTYPE declares (PostgreSQL's `&zwsp;`) and HTML's
      character entities (`&mdash;`) are expanded. Any other entity stays as written and is
      named in a `markup` problem. A `SYSTEM` entity (a chapter's file) stays as written too, and
      is named only when its file is not among the selected ones.
    - DocBook: files a DOCTYPE reads declarations from (`<!ENTITY % version SYSTEM "version.sgml">`)
      must be inside the selected paths. Nothing is fetched, and a file that the project's
      build makes is not in the repository: PostgreSQL's `&version;` stays as written.
    - DocBook: a cross reference shows its target's title and links to its section, in the same
      file or another selected one. One to an `id` that no selected file has shows the `id`.
      An `id` and a DocBook 5 `xml:id` count alike. XInclude is not followed. SGML that is not XML (PostgreSQL 10 and older) is
      imported as plain text with a `markup` problem, and so is a file whose elements nest more
      than 32 deep or whose Markdown would pass 4,194,304 characters. The titles that entities and cross
      references repeat share one budget of 2,097,152 characters; past it a cross reference is not linked.
    - DocBook: a table cell that spans columns or rows has its text in the first of them; the
      others are empty, as Markdown tables have no merged cells. A table with more than 64 columns
      is written as a list of its rows. A listing's `language` is kept when it is one word of
      letters, digits and `_ + # . -`.
    - A release that changes how AsciiDoc, reStructuredText or DocBook is written changes stored
      articles at the next import that reads them, which gives all articles of that format in the
      version new chunks and vectors. Until then they stay as they are. A branch is imported again
      when it has a new commit. For a tag, change the library's paths or remove the version and add
      it again.
    - On upgrade to the release that reads DocBook, a library with no paths, or with paths that
      already cover `.sgml` files, gets those files as articles at its next import; until then
      they were not imported. `.xml` files arrive only once a path names `.xml`.
- `chunking` takes the fields of the library settings' `chunking` as a whole set: what it
  leaves out takes its default, `split_level` 3 and `max_chars` 4,000 since #381 (6 and no bound
  before).
    - A file that declares only `split_level: 2` therefore means `max_chars` 4,000 now, and `plan`
      shows the change for a library stored without a bound.
    - Declare `max_chars: null` to keep none.
- `auto_sync` takes the fields of `PUT /libraries/{owner}/{repo}/auto-sync` as a whole set
  (what it leaves out takes its default), or `false` to turn the check off. `auto` versions belong
  to the check and are never listed.
- There is no credential field: secrets do not belong in a reviewed file. Add a private library in the
  UI with its credential, then manage it with the file.

## Export

```bash
uvx exactdocs sources export                                   # print the file
uvx exactdocs sources export --output exactdocs.sources.yaml   # write it; --force replaces it
```

Export writes a sources file from the libraries your session or token can see, so an instance
set up in the UI or with `exactdocs add` can be put under version control, rebuilt or moved
([to PostgreSQL](deployment/sqlite-or-postgresql.md#moving-an-existing-instance), for one).
Except for what the comments below name as left out, `exactdocs sources plan` with the exported
file against the same instance plans no change.

- Libraries are sorted by ID, so a later export diffs cleanly against the committed file.
- Each entry declares every setting the file manages:
    - `include_paths`, `exclude_paths`, `tag_rules` and `chunking` as stored;
    - `auto_sync` from the scheduled check, or `false` when it is off.
- `refs` lists only the `manual` versions, the default version first. `auto` versions come back
  from the scheduled check.
- `id` is written only when the URL does not give it.
- `title` and `description` are written only when an owner typed them (or a sources file
  declared them): `title_edited` and `description_edited` in `GET /libraries/{owner}/{repo}`.
  Text from the README is left out, so it keeps following the README.
- No credential is written. A private library's entry has a comment above it: add the library in
  the UI with its credential, under the same URL and ID, before `apply`.
- A comment above an entry names what the file does not carry and why (each comment also goes to
  stderr):
    - a library with no ref to declare is not exported: no version yet (its first import is
      queued, running or failed), only `auto` versions, or only refs the file refuses;
    - a ref the file refuses, with its reason (a tag that reads as a short commit SHA, a ref
      longer than 255 characters);
    - `manual` versions beyond the 100 refs an entry holds: the default version and the newest
      are kept, and the others are named;
    - a chunking size above 8,000 characters, stored before that bound existed;
    - a pinned default version, which a sources file does not manage: pin it again after `apply`;
    - imports still queued or running: their versions are not in the file yet.
- Export while no import is queued or running (or export again once they finish), so every
  version is in the file.
- More than 300 exportable libraries, the most a file declares, is refused and nothing is written
  (exit code 2).
- `--output` refuses to replace an existing file unless `--force` is given (exit code 2).

!!! warning "`--prune` removes what the export left out"
    `exactdocs sources apply --prune` with an exported file removes every library and `manual`
    version the file does not declare, including those a comment says were left out. Read the
    comments before you prune, or apply without `--prune`.

## Plan

```bash
uvx exactdocs sources plan exactdocs.sources.yaml            # readable diff
uvx exactdocs sources plan exactdocs.sources.yaml --json     # the server's answer
```

The CLI reads the YAML locally and sends it as JSON to `POST /api/v1/sources/plan`; the server
never parses YAML.

- The file may be at most 1 MB.
- It may not use anchors or aliases (`&a`, `*a`): a few hundred bytes of nested aliases expand to
  gigabytes, and a sources file has no use for them (exit code 2).
- Plan writes nothing and queues nothing, and it does not ask the git remote, so it is fast and
  works offline: a ref that does not exist fails at apply.

The diff has four parts:

- `create`: declared libraries that do not exist.
- `update`: per library,
    - each managed setting that changes (before and after);
    - the refs to add;
    - the scheduled-check change;
    - the job the settings change queues (`reprocess`, `rechunk` or `retag`);
    - the `manual` versions the file does not declare.
- `unchanged`.
- `undeclared`: libraries the file does not declare.

`errors` lists entries apply leaves alone, such as `source_mismatch`: the `id` exists with another
repository URL.

- A trailing `/` or `.git` and the letter case of the scheme and host do not count.
- The path's letter case does, because forges differ on whether it matters.
- A declared ref counts as present when it is a version or its import is queued or running.

## Apply

```bash
uvx exactdocs sources apply exactdocs.sources.yaml
uvx exactdocs sources apply exactdocs.sources.yaml --prune   # also removes what is undeclared
```

Apply computes the plan again and applies it one library at a time, in this order:

1. **Creations.** The first ref is imported with the declared paths, tag rules and chunking, then
   the other refs are added, then the scheduled check is set.
2. **Updates.**
3. **Removals, only with `--prune`** (`"prune": true`): undeclared libraries and undeclared
   `manual` versions. Without it nothing is ever removed.

- When a setting changes, the settings the file does not manage are sent as stored.
- One library failing does not stop the others. Each result has its `action` (`created`,
  `updated`, `unchanged`, `removed`, `failed`), the jobs it queued and its `error`.
- The CLI exits 1 when any library failed.

Apply is idempotent: a second apply of the same file, also while the first one's imports are still
queued or running, reports every library as unchanged and writes nothing. Apply does not wait for
the imports; follow them in the UI or with `GET /api/v1/jobs/{id}`.

!!! note "How long the CLI waits"
    The server answers once the whole file is applied, about a second or two per new library, so
    the CLI's `sources plan` and `sources apply` wait 15 s plus 15 s per declared library for that
    answer (other commands wait 15 s). If even that runs out, the server may still be applying the
    file: run `sources plan` to see what is left, or `sources apply` again.

Out of scope for now:

- a drift check between plan and apply;
- a lock against two concurrent applies;
- waiting for the queued jobs;
- the pinned default version;
- retrieval settings;
- manual tags;
- webhooks.
