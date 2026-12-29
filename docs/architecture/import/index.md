# The import: a complete version or nothing

!!! abstract "TL;DR"

    - An import fetches the pinned commit, parses and chunks the selected files, then **stores** a
      pending manifest, **indexes** its chunks and **activates** it in one transaction. Readers see
      the previous state until then.
    - It runs as durable steps: a killed import resumes at its first unfinished step, and running a
      step twice changes nothing a reader sees.
    - Content is keyed by blob SHA, so unchanged files are neither parsed nor chunked again.
    - Hard limits keep it safe: 2 MiB per article, 256 MiB of text per import, sniffed image types,
      cleaned SVG logos, no symlinks.

The `import` kind is `ImportVersionUseCase` (built by `ingestion.import_job`, which also returns its
recovery hook). Its code is in `ingestion/use_cases/_imports/_version/`: the use case runs the steps
in order, and one class does each part (`ArticleBatches` and `BatchReader` the articles,
`CheckoutAssets` the README, `context7.json` and images, `OutsideImages` the images outside the
selection, `InstructionFiles` the instruction files, `VersionRenames` the renames,
`VersionPublication` publishing and the logo). It imports the commit the job was pinned to:

1. fetch, read and parse every selected file;
2. tag and chunk;
3. **store** the articles as a pending catalog manifest;
4. **index** their chunks in retrieval;
5. **activate** the manifest.

Readers see the previous state until that last step, which is one transaction in the catalog.

## Pages

| Page | What it covers |
|---|---|
| [Chunking](chunking.md) | per-library chunking and `rechunk`, heading records, long sections, chunk identity |
| [Images and logos](images.md) | article images and `/asset`, project logos, relative links and images in the UI |

## Steps (resumable, E3-11)

The import is a sequence of durable steps:

1. read the library's chunking settings, so a resumed import cuts and labels its chunks with the
   config its first run read, even if they were edited in between (`STEPS_VERSION` `jobs-4`);
2. list the selected files;
3. parse and chunk them `EXACTDOCS_IMPORT_BATCH_FILES` (100) at a time;
4. read the README and the images;
5. fetch the images outside the selection;
6. detect renames;
7. publish (store, index, activate).

What follows the publish is no step: renewing a newer version's rename map (#216), the
README/`context7.json` text and the default version's logo (#504). It never fails the import, works
on what is imported now and replaces whole maps, so a run killed there simply does it again.

How resuming works:

- A killed import resumes at its first unfinished step. An import killed after 120 of 200 files
  (batches of 20) parses and chunks files 121 to 200 only, and the version has each article once.
- A step's result carries everything later steps and the job's progress depend on (articles with
  their chunks, problems, bytes used), so a replay rebuilds the job as the first run left it.
- The commit is fetched only when a step needs its files: a resume with only publishing left fetches
  nothing.
- Each step reads the pinned commit. What publishing writes is keyed by content (contents by blob
  SHA and parser version, chunk sets by blob SHA and chunking config) or replaced as a whole (a new
  pending manifest), so running a step twice changes nothing a reader sees.
- Each image is kept by the one step that read it.
- A step that fails stores its error, pickled by DBOS, and a resumed job raises that error again
  without running the step. Every domain error pickles as itself, with its code, message and
  attributes: the kernel's `DomainError.__reduce__` never calls a subclass's constructor (#704).

!!! note "Disk use of `jobs.sqlite`"

    The results stay in `jobs.sqlite` only while the job runs: at the peak about 3x the version's
    text on disk (the text, its chunks, pickled and base64-encoded by DBOS), plus its images. The
    workflow is deleted when the job ends and the file is compacted (`VACUUM`) once no workflow is
    left in it, so it does not keep that size.

## Steps of `reprocess`, `rechunk` and `retag`

\#61, #67, `STEPS_VERSION` `jobs-2`, then `jobs-4`.

1. First the library's versions, so a resumed job takes the same ones in the same order, even if one
   was added meanwhile.
2. Then **one step per version**:
    - `re-import <ref>` runs the refresh import inside it without steps of its own;
    - `re-chunk <ref>` runs the version's re-chunk;
    - `re-tag <ref>` runs its re-tag.

Details:

- The import's own steps are not used there. It reads the library and its credential before its
  first step, so a version that failed there and succeeded on a resume would take steps another
  version recorded.
- A version's result (files, chunk counters, problems, its failure) rebuilds the job's progress on a
  replay.
- A version killed halfway starts over (the recovery hook discards its pending manifest; a re-tag is
  safe to redo).
- The versions finished before are not done again, nor is a recorded failure retried by that job.

## Undo

- Any failure after the store (an exception or a cancellation) discards the pending chunks and then
  the pending manifest.
- The order matters: retrieval asks the catalog and only removes a manifest it is told is still
  pending.
- After a crash the recovery hook does the same for the library's pending data before the job
  resumes or runs again (a library has one running job).

## Reuse

- Content is keyed by git blob SHA and the parser version, chunk sets by blob SHA and the chunking
  config, so a blob that an earlier import chunked is not chunked again. The stored chunks are read
  back through retrieval's `GetChunkSets`.
- **Parsing is skipped too** (#164) for a file some manifest of the library holds at the same path,
  blob SHA and parser version (`FindStoredArticles`). The title and the image links depend on the
  path, the rest on the bytes and the parser.
    - The version's own active manifest is looked in first (by primary key), then the library's
      other manifests, one probe per file through the blob-SHA index. The lookup stays far cheaper
      than the parse whatever the size of the catalog.
    - Title, front matter and text are taken as stored. The tags are derived again from the stored
      front matter and the library's rules now, the image links from the text.
    - Whether a text that starts with a `---` block was malformed front matter (kept in the text,
      with a note to list again) is told from the blob SHA (`stored_front_matter_problems`, shared
      with the re-chunk).
    - A text it cannot tell (a front matter that loaded to nothing before a block YAML refuses, or
      invisible characters the parser stripped, #228) is parsed anyway.
- An article in another markup is converted at every import, and its chunks are found by
  `converted_key`: its path, text, includes and converter version. DocBook files also take entities
  and titles from each other through an index of the version, built before the first of them is
  converted. What an article took joins its key
  ([decision](../../decisions/docbook-index.md)).
- Importing a commit again changes nothing a reader can see.

## The README (#887)

The root README gives the library its title, its description and the first logo images to try
([Project logos](images.md#project-logos-504)). It is parsed behind a driven port, so that the
import never sees how a README is read:

- **Port.** `ReadmeParser.summarize(source: str) -> ReadmeSummary`
  (`ingestion/ports/driven/_markup.py`, beside `MarkupConverter`). Text in, the stored
  `ReadmeSummary` value out. It is synchronous and CPU-bound, like a converter, and may raise.
- **Import.** The import picks the file (`README.md`, else `README.mdx`, the names the git
  gateway always fetches) and reads it as it reads an article: a plain file, at most
  `EXACTDOCS_MAX_ARTICLE_BYTES`, UTF-8. Anything else, or a parser that raises, gives an empty
  summary: the articles are kept and the logo falls back to the conventional files.
- **Adapter.** `MarkdownReadmeParser` (`ingestion/adapters/driven/readme/`) holds every Markdown
  and HTML rule: the markdown-it-py tokens and the HTML events never leave it. A README in
  another markup would be another adapter, not a branch in the import.
- **Wiring.** `import_job` takes `markup: MarkupReaders`, which holds the converters of other
  markups and the README parser. Neither it nor the import has a default for the parser: a
  construction that forgot it would import every version without a title or a README logo.
  `bootstrap/_wire/ingestion/_markup.py` chooses them.
- **Its cases.** `tests/ingestion/test_readme_parser.py` runs every case from a checkout's files
  to the summary through the import's README reading and the adapter. They record what the parser
  gave before the move, odd results included, and the move changed none.

## Memory

- The selected text is held in memory until stored, and again as chunks, as DTOs in the bridges and
  as SQL parameters: several times over. The worker runs two jobs at once, and a resumed import loads
  its stored steps back into memory the same way.
- `EXACTDOCS_MAX_IMPORT_BYTES` (256 MiB) bounds the text an import takes. Above it the import fails
  with `import_too_large` instead of the process being killed.
- The CPU-heavy part of storing and indexing (DTO validation, sorting, chunk-ID hashing) runs in a
  thread so the event loop keeps serving requests.
- So does all parsing, converting and chunking. One file gets 120 seconds of its thread's processor
  time for each of those steps (`time_limit`). The parsers look at the clock as they read
  (`check_time`), so the work itself stops, and the file is listed as `unparsable`.
  The DocBook index gives each file the same time for its declarations and again for its titles. A
  file that runs out there is no target for other files, and its conversion lists it.
- Progress is stored every 100 files or 250 ms, and at the end.

## Other rules

- **Kind of ref.** `AddLibrary` records on the job whether the version is a tag, a branch or a bare
  commit, so the import never asks the remote again; a deleted tag does not break it.
- **Replays.** A crash right after the activation commits, before the publish step's result is
  stored, publishes again on resume. Storing the same commit again activates an equal manifest, so
  nothing a reader sees changes.
- **Files.**
    - Only regular files are read (a symlink could point out of the checkout), none over
      `EXACTDOCS_MAX_ARTICLE_BYTES` (2 MiB), and only valid UTF-8.
    - A skipped file (also an unreadable one or one with a file name that is not UTF-8) is recorded
      as a job problem (the first 1000) and counted as processed.
    - DocFX includes in Markdown are expanded before the article is parsed (`DocfxIncludes`, #1201).
      An article that includes a file is keyed by its text and those files, not by its blob, so it
      is stored again when only one of them changed.
    - An unexpanded Markdown `{!path!}` include stays verbatim and is recorded as a `markup`
      problem naming its target, including when the stored article is reused. No docs build runs.
      Only Markdown articles are checked: in reStructuredText or AsciiDoc, `{!path!}` is text (#862).
    - A folder that cannot be listed fails the import.
    - `done`/`total` count the selected files.
- **Bridges** (`bootstrap/bridges/`):

    | Bridge | Calls |
    |---|---|
    | `CatalogLibrarySources` | |
    | `CatalogVersionPublisher` | `StoreManifest`, `ActivateManifest`, `DiscardPendingManifests` |
    | `CatalogVersionCopier` | `CopyManifest` |
    | `RetrievalChunkIndex` | `IndexManifest`, `GetChunkSets`, `DiscardPendingChunks` |
