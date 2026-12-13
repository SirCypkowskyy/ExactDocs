# Server, imports and the CLI

!!! abstract "TL;DR"

    - `serve` binds `127.0.0.1:3000`; the Docker image binds `0.0.0.0`.
    - Import limits: 2 MiB per file, 256 MiB per import, 32 MiB of images per version.
    - Repository limits: a 64 MiB file list for the preview, 250,000 files and 2 GiB on disk per
      fetch (`EXACTDOCS_MAX_TREE_LISTING_BYTES`, `EXACTDOCS_MAX_FETCH_FILES`,
      `EXACTDOCS_MAX_FETCH_BYTES`); a `repository_too_large` error names the one it hit.
    - The command-line client reads `EXACTDOCS_URL`, `EXACTDOCS_TOKEN` and `EXACTDOCS_CLIENT_CONFIG`.

## Server and imports

| Variable | Default | What it does |
|---|---|---|
| `EXACTDOCS_HOST`, `EXACTDOCS_PORT` | `127.0.0.1`, `3000` | The address `serve` binds; the Docker image binds `0.0.0.0`. `--host` and `--port` override them |
| `EXACTDOCS_MAX_ARTICLE_BYTES` | `2097152` (2 MiB) | An import skips a file above this size, unread, and reports it as `too_large` |
| `EXACTDOCS_MAX_IMPORT_BYTES` | `268435456` (256 MiB) | An import whose selected text adds up to more fails with `import_too_large` instead of exhausting memory |
| `EXACTDOCS_MAX_TREE_LISTING_BYTES` | `67108864` (64 MiB) | A preview fails with `repository_too_large` when the repository's file list (`git ls-tree -r` of the commit) is longer.<br/>Costs memory: a preview holds the list and the paths parsed from it, up to about twice this (a 64 MiB list of a million short paths peaks at 127 MiB), and two previews run at once, so up to about four times this per server process.<br/>elastic/kibana's list is 20.9 MB (137,672 entries), nodejs/node's 6.1 MB (57,246 entries), measured 2026-12-01 |
| `EXACTDOCS_MAX_FETCH_FILES` | `250000` | A preview or import fails with `repository_too_large` when its fetch folder (`.git` and the checked-out files) holds more files.<br/>Only the selected paths are checked out: elastic/kibana with every file selected holds 135,932 |
| `EXACTDOCS_MAX_FETCH_BYTES` | `2147483648` (2 GiB) | A preview or import fails with `repository_too_large` when its fetch folder holds more bytes.<br/>Costs disk under `<data dir>/work`: two import fetches and two preview fetches may run at once, each held to this limit, so up to four times this per server process (8 GiB at the default; each process on a shared PostgreSQL database has its own). A preview fetches no file contents, so its folder stays at a few MiB in practice.<br/>With every file selected elastic/kibana takes 1.0 GiB and nodejs/node 0.8 GiB; with their docs selected, about 35 MiB |
| `EXACTDOCS_MAX_IMAGE_BYTES` | `2097152` (2 MiB) | An image an article references above this size is skipped, unread |
| `EXACTDOCS_MAX_IMAGES_BYTES` | `33554432` (32 MiB) | A version keeps images until they add up to this many bytes; later ones are skipped and listed as problems.<br/>Images are held in memory and in the database, about 8 times over at the peak |
| `EXACTDOCS_IMPORT_BATCH_FILES` | `100` | Files an import parses and chunks per durable step.<br/>An import interrupted by a crash, `kill -9` or a deploy resumes on the next start after its last completed step, so it loses at most this many files of work[^dbos] |
| `EXACTDOCS_JOB_POLL_SECONDS` | `1` | How often the job worker looks for a queued job to start (at most 60).<br/>An idle server polls no more often than this; lower it only if a second of delay before an import starts matters |
| `EXACTDOCS_AUTO_SYNC_SCHEDULE` | `0 * * * * *` | When the scheduled check ticks (a DBOS cron expression, seconds first).<br/>Each tick checks the libraries whose own interval is up (`PUT /api/v1/libraries/{owner}/{repo}/auto-sync`): new matching tags are imported, old automatic versions pruned and branches re-synced.<br/>Paused while no library has a schedule.<br/>An invalid expression stops startup |
| `EXACTDOCS_UPDATE_CHECK` | unset (off) | `true`: ask PyPI once a day, through the [outbound proxy](outbound.md), for the latest ExactDocs release, and show operators a banner when it is newer.<br/>Unset, an operator switches it on *Overview* in the web UI; set, the web UI cannot change it.<br/>See [Hearing about a new release](../deployment/upgrading.md#hearing-about-a-new-release) |
| `EXACTDOCS_QUERY_DOCS_TOKEN_BUDGET` | unset | Size of one whole `query-docs` answer, and of `search_docs`' text, in tokens, counted as characters / 4; at least `500`. Unset: `1000` when a reranker reordered the chunks, else `3000`, and the best chunk comes whole up to an answer of 10,000 tokens.<br/>See [MCP](../mcp/index.md#the-query-docs-budget) |

[^dbos]: DBOS keeps the steps in `<data dir>/jobs.sqlite`, or in the `dbos` schema on PostgreSQL.
    They take about three times the version's text while the import runs and are compacted once no
    job runs.

## Command-line client

These are read by the CLI commands that talk to a server (`login`, `add`, `sync` and the rest), not
by the server.

| Variable | What it does |
|---|---|
| `EXACTDOCS_URL` | The server, when `--url` is not given |
| `EXACTDOCS_TOKEN` | The API token, when `--token` is not given; also what `exactdocs config` snippets refer to |
| `EXACTDOCS_CLIENT_CONFIG` | Another file instead of `config.json` in your user config directory |

The client follows the [outbound connections](outbound.md) settings too (the standard
variables and their `EXACTDOCS_` overrides, from its own environment): a remote server is reached
through the proxy unless `NO_PROXY` lists it, a server on `localhost` or a loopback address never
is, and the CA bundle is trusted.
