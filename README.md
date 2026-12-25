<p align="center">
  <a href="https://sircypkowskyy.github.io/ExactDocs/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo/exactdocs-lockup-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="docs/assets/logo/exactdocs-lockup-light.svg">
      <img src="docs/assets/logo/exactdocs-lockup-light.svg" alt="ExactDocs" width="320">
    </picture>
  </a>
</p>

<h3 align="center">Documentation, word for word.</h3>

<p align="center">
  A self-hosted MCP server that gives coding agents the docs of the library version you actually
  use, verbatim, with the file and commit they came from.
</p>

<p align="center">
  <a href="https://pypi.org/project/exactdocs/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/exactdocs?label=pypi&color=17171a"></a>
  <a href="https://github.com/SirCypkowskyy/ExactDocs/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/SirCypkowskyy/ExactDocs/actions/workflows/ci.yml/badge.svg?branch=develop"></a>
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-17171a"></a>
  <a href="https://www.python.org/"><img alt="Python 3.14" src="https://img.shields.io/badge/python-3.14-17171a?logo=python&logoColor=white"></a>
  <a href="docs/deployment/index.md"><img alt="Docker image on ghcr.io" src="https://img.shields.io/badge/docker-ghcr.io%2Fsircypkowskyy%2Fexactdocs-17171a?logo=docker&logoColor=white"></a>
  <a href="https://sircypkowskyy.github.io/ExactDocs/"><img alt="Documentation" src="https://img.shields.io/badge/docs-sircypkowskyy.github.io%2FExactDocs-17171a"></a>
</p>

<p align="center">
  <a href="https://sircypkowskyy.github.io/ExactDocs/"><b>Documentation</b></a> |
  <a href="#quick-start"><b>Quick start</b></a> |
  <a href="docs/mcp/index.md"><b>MCP tools</b></a> |
  <a href="docs/benchmark/index.md"><b>Benchmark</b></a> |
  <a href="https://github.com/SirCypkowskyy/ExactDocs/releases"><b>Releases and changelog</b></a> |
  <a href="CONTRIBUTING.md"><b>Contributing</b></a>
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=seKV5oIq9Is"><img width="100%" src="https://i.ytimg.com/vi/seKV5oIq9Is/maxresdefault.jpg" alt="Watch on YouTube: the ExactDocs intro film. Your version. Word for word."></a>
  <br><sub>Watch the intro film on YouTube (55 seconds): Claude Code and Codex answer one question for two versions of a library.</sub>
</p>

Coding agents answer from whatever documentation they can reach, and it is often written for a
different version than the one in your lockfile. ExactDocs imports the Markdown docs of your git
repositories at the tags, branches or commits you choose, and serves them to your agent over MCP
and to your team in a web UI. Ask about `v1.3` and you get the text of `v1.3`, word for word,
with its path and commit, or an explicit "no result". You never get a plausible paragraph from
`v1.4`.

It runs on your laptop or your own server, so private docs stay on your network. Its MCP tools and
library IDs match context7's, so an agent already set up for context7 only needs a new URL.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/reader-dark.webp">
  <img src="docs/assets/screenshots/reader-light.webp" alt="The ExactDocs reader showing the Resilience article of acme/payments v1.4.0: the version picker with commit 3fb0656, the file tree, the rendered article and its headings on the right.">
</picture>

> [!NOTE]
> This README describes the `develop` branch, which can be ahead of the
> [latest release](https://github.com/SirCypkowskyy/ExactDocs/releases).

## Why ExactDocs

- The version is a hard filter. Every library version is a git ref resolved to a commit SHA, and
  every search runs inside one version. In every configuration of the
  [benchmark](docs/benchmark/index.md), none of the 501 questions got a chunk of another version.
- Results are the original text. Markdown and MDX come back as written (Sphinx
  reStructuredText, AsciiDoc and DocBook XML are converted to Markdown on import), with the file path, the heading, the
  commit SHA and a link to the file on your git host.
- It reads your repositories, public or private: GitHub, GitLab, Bitbucket, Gitea or any git
  server. You choose the folders and files, and it imports only those.
- It is light by default. The standard image bundles no model and runs a BM25 server on SQLite.
  Embeddings, rerankers and LLMs are optional, hosted or on your CPU.
- Nothing phones home. There is no telemetry, and the only outbound connections go to the git
  hosts, model endpoints and trace collector you configure. A test checks this.

## What it looks like

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/mcp-dark.webp">
  <img src="docs/assets/screenshots/mcp-light.webp" alt="Two query-docs calls over MCP with the same question, How do I start the sandbox with Docker, one for /acme/payments/v1.3.0 and one for v1.4.0. Each reply's first chunk is shown verbatim. The lines that differ are highlighted: the source file is docs/guide/setup.md in v1.3.0 and docs/guide/install.md in v1.4.0, and the image tag is acme/payments:1.3 in one and acme/payments:1.4 in the other.">
</picture>

<sub>An agent asks two versions of the same library one question over MCP. Both replies are real
`query-docs` output from the test fixture library; the highlighted lines are the ones that
differ.</sub>

<table>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/libraries-dark.webp">
        <img width="100%" src="docs/assets/screenshots/libraries-light.webp" alt="The libraries page with two libraries, Acme Payments and Acme Store, each with its project mark, default version and commit, number of versions and articles, when it was last imported and whether it syncs.">
      </picture>
      <br><sub>Each library with its default version and commit, and how many versions and articles it has.</sub>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/library-dark.webp">
        <img width="100%" src="docs/assets/screenshots/library-light.webp" alt="The Acme Payments library at its default version, v1.4.0, with the version picker open at commit 3fb0656 and its other versions, v1.3.0 and the next branch.">
      </picture>
      <br><sub>A library and its versions, each a tag, branch or commit pinned to its SHA.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/search-dark.webp">
        <img width="100%" src="docs/assets/screenshots/search-light.webp" alt="Search results for retry across every library: 7 results in 2 libraries, the libraries with their counts on the left, and the results grouped by library and version, each with its heading path, its file and the matching text highlighted.">
      </picture>
      <br><sub>One search across the default version of every library.</sub>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/playground-dark.webp">
        <img width="100%" src="docs/assets/screenshots/playground-light.webp" alt="The search playground with the query how do I retry failed calls on /acme/payments, ranked by hybrid search and by BM25 side by side, the hybrid results with their BM25 and vector rank.">
      </picture>
      <br><sub>The search playground ranks one query in two retrieval modes side by side.</sub>
    </td>
  </tr>
</table>

<sub>`just screenshots` takes every picture here from the running UI, with the test fixture
libraries and a stand-in embedding model.</sub>

<!-- videos: all -->

<a href="https://www.youtube.com/watch?v=FT3bkMlIAno"><img width="49%" src="https://i.ytimg.com/vi/FT3bkMlIAno/maxresdefault.jpg" alt="Watch on YouTube: Setup"></a>
<a href="https://www.youtube.com/watch?v=lTyvRT_RSg0"><img width="49%" src="https://i.ytimg.com/vi/lTyvRT_RSg0/maxresdefault.jpg" alt="Watch on YouTube: Adding a library and its versions"></a>
<a href="https://www.youtube.com/watch?v=jkG2OSpWp7I"><img width="49%" src="https://i.ytimg.com/vi/jkG2OSpWp7I/maxresdefault.jpg" alt="Watch on YouTube: Reading and searching"></a>
<a href="https://www.youtube.com/watch?v=3rRsQZU1IsM"><img width="49%" src="https://i.ytimg.com/vi/3rRsQZU1IsM/maxresdefault.jpg" alt="Watch on YouTube: Connecting an agent"></a>
<a href="https://www.youtube.com/watch?v=52crGquuDo8"><img width="49%" src="https://i.ytimg.com/vi/52crGquuDo8/maxresdefault.jpg" alt="Watch on YouTube: Running it for a team"></a>

<sub>Short walkthroughs on YouTube. The voice is AI-generated.</sub>

<!-- videos: end -->

## Quick start

```bash
docker run -d --name exactdocs -p 3000:3000 -v exactdocs-data:/data ghcr.io/sircypkowskyy/exactdocs:latest
# or, without Docker, on Linux, macOS or WSL2 (needs git on your PATH)
uvx exactdocs serve
```

1. Open <http://localhost:3000> and create the admin account.
2. Choose **Add library**, paste a git URL, then pick a tag or branch and the folders to import.
3. Create an API token on the **Account** page and add the server to your agent:

   ```json
   {
     "mcpServers": {
       "exactdocs": {
         "type": "http",
         "url": "http://localhost:3000/mcp",
         "headers": { "Authorization": "Bearer <your-token>" }
       }
     }
   }
   ```

Then ask your agent something. It finds the library with `resolve-library-id` and reads it with
`query-docs`, the same way it would with context7.

`exactdocs config --client claude --new-token` prints this snippet for Claude Code,
Claude Desktop, Cursor, VS Code or Codex, with a token made for that client. It takes the server's
address from `exactdocs login http://localhost:3000`, run once before it, or from `--url`. A local
agent that only reads can run `uvx exactdocs serve --stdio` instead, with no token and no port.
[Getting started](docs/getting-started/index.md) covers the rest: the CLI, private repositories, the
sources file, webhooks, accounts and sign-in through an identity provider.

## Features

### For agents

The context7-compatible `resolve-library-id` and `query-docs`, plus tools to list,
browse, read and search one version: `list_libraries`, `list_articles`, `read_article`,
`article_outline`, `search_docs`, `search_all_docs` and `read_chunk`. In hosts with MCP Apps
(Claude, ChatGPT), `view_article` and `view_search` show an article or search results as UI.
Callers who may create libraries also get `add_docs` and `import_status` to add libraries and
versions; nothing over MCP removes anything. Agents connect over Streamable HTTP with an API token
or OAuth, or over stdio. Every tool marks what it returns as untrusted content. See
[MCP](docs/mcp/index.md).

### Search

BM25 by default, with identifiers indexed whole and by their parts (`camelCase`,
`snake_case`, `pkg.mod.fn`). Hybrid search, HyDE, a reranker (a cross-encoder or an LLM judge) and
an agentic mode, where an LLM browses the version and picks the chunks, are optional. Each mode
stays inside the version and its budgets, and falls back to a cheaper mode with a reason instead
of failing. Articles are cut at their headings, never inside a code block or a table. See
[Search and AI models](docs/search/index.md).

### For the people who run it

- A web UI to add libraries with a preview of the files, read rendered articles, switch versions,
  search and compare retrieval modes.
- Local accounts, sign-in through OpenID Connect, OAuth2 or GitHub, and libraries shared with
  viewer, contributor, admin and creator roles that hold in the UI, over REST and over MCP.
- Branches kept fresh by hand, on a schedule or by a webhook from GitHub, GitLab or Bitbucket. New
  tags can be imported as they appear.
- Libraries declared in an `exactdocs.sources.yaml` that you review like code: `sources plan`
  shows the diff and `sources apply` makes it; `sources export` writes the file from an instance.
- SQLite or PostgreSQL (with several server processes), backups, health probes, OpenTelemetry
  traces and Prometheus metrics.
- Search and vector indexes in ExactDocs' own database, or in Azure AI Search, Chroma, DuckDB,
  Elasticsearch, OpenSearch, LanceDB, libSQL, Milvus, MongoDB, Pinecone, Qdrant, Redis or Weaviate. See
  [External index backends](docs/architecture/index-backends.md).

## Benchmark

ExactDocs is measured on a [golden set](docs/benchmark/golden-set.md) of questions about the
docs of Starlette, Pydantic, TanStack Query, Zod and Electron, at three pinned versions each: 501
in the retrieval run of December 2026, 321 when the other runs below were recorded. With no model
at all, BM25 puts a section that answers first for 76.5% of the 447 answerable questions and in
the top 5 for 94.2%. Hybrid search on a small local embedding model (bge-small) reaches 82.1% and
95.3%. In the run of November, on 2 vCPUs, BM25 answered with a p95 of 120 ms. Of the hosted
models only two rerankers have run, on the 133 answerable questions the golden set's held-out part
had then, over the BM25 of the time: Jina's `jina-reranker-v3` and an LLM judge both put a
section that answers in the top 5 for 97.7%, 4.5 points above BM25's 93.2% on the same
questions. Hosted embedding models, HyDE and agentic search are not measured yet. In the
[agent benchmark](docs/benchmark/agent/index.md) (60 questions, two open-weight models on Ollama Cloud,
an LLM judge not yet checked against people), the judge checks each answer for the facts its
question asks for. An agent with the ExactDocs MCP tools answered 76.7% (`gpt-oss:120b`) and
95.0% (`kimi-k3`) of the questions right, against 23.3% and 53.3% from memory, and 3 of its 120
answers held only for another version, against 22 from memory. Against Grounded Docs
3.4.1 on the same 321 questions, in November, BM25 was ahead of its full-text search (recall@5 91.4%
against 83.5%) and showed no significant difference from its `bge-small` search (87.3%, p 0.073),
and in the agent benchmark the two are level; [Comparison with other
tools](docs/benchmark/comparison/index.md) has every arm, where ExactDocs loses and how to rerun
each run. Context7 is not in these comparisons: Upstash's terms do not allow publishing benchmarks
of its services without its permission, so the run stays unpublished until Upstash gives it
([Fairness](docs/benchmark/comparison/fairness.md#context7-version-coverage-and-query-date),
[#493](https://github.com/SirCypkowskyy/ExactDocs/issues/493)). [Benchmark](docs/benchmark/index.md)
has the method, every table and the known weak spots.

## How it works

An import fetches only the pinned commit and only the selected files, splits every article at its
headings and indexes it. A new version becomes visible in one step once it is complete, and a
re-sync of a branch re-chunks only the files that changed. The backend is a Python modular
monolith (FastAPI, FastMCP, pydantic-ai, DBOS for durable jobs) and the React UI is served by the
same process. [Architecture](docs/architecture/index.md) and [Flows](docs/flows/index.md) explain it.

The image comes in three variants: `:latest` (BM25, no model), `:latest-ai` (hosted and
self-hosted model providers) and `:latest-local` (two small local models, for instances with no
network). [Deployment](docs/deployment/index.md) covers a hardened container, reverse proxies, health
checks, upgrades, backups, PostgreSQL, Supabase and observability, and
[Configuration](docs/configuration/index.md) lists every setting.

## Roadmap

The releases already have version-pinned import and search, hybrid, vector and agentic
retrieval, PostgreSQL, user accounts with sign-in and library roles, webhooks, the sources file
and the CLI. Later: `llms.txt` and website crawling, docs resolved from package registries and
lockfiles, prebuilt index snapshots, and notebooks. The
[user stories](docs/user-stories.md) and the [delivery plan](docs/plan/index.md) have the details.

## Development

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.14), Node 26 LTS, pnpm 12 and
[just](https://just.systems).

```bash
git clone https://github.com/SirCypkowskyy/ExactDocs && cd ExactDocs
just setup        # Python workspace and web dependencies
just dev          # API and MCP on :3000, UI on :5173
just check        # everything CI runs
```

| Path | What |
|---|---|
| `packages/exactdocs/` | the app: one folder per domain, plus `bootstrap` (the composition root) |
| `packages/exactdocs-kernel/` | the shared kernel every domain uses |
| `web/` | the React UI (TanStack Router and Query, shadcn/ui), in vertical slices |
| `deploy/` | Dockerfile, smoke test, size budgets, self-hosted runner scripts |
| `docs/` | the documentation site (Zensical) |
| `.agents/skills/` | how agents work on issues, test and release |

Read [Architecture](docs/architecture/index.md) (modular monolith, ports and adapters) and
[Branching and releases](docs/releasing/index.md) before contributing.

## Contributing

Contributions are welcome. Please open an issue (Feature or Bug template) before a large change,
and see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Copyright 2026 Cyprian Gburek. Licensed under Apache-2.0: see [LICENSE](LICENSE) and
[NOTICE](NOTICE). Imported documentation stays under the license of its original repository. The
web UI bundles third-party code and fonts under their own licences, listed in
`THIRD_PARTY_NOTICES.txt` next to it (`exactdocs/_web/` in the wheel and the image; see
[web/README.md](web/README.md)).
