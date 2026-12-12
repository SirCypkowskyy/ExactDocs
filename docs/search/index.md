# Search and AI models

!!! abstract "TL;DR"

    - Every search is BM25 by default, pinned to one version, with no model and no network.
    - Models are opt-in: vectors, a reranker, HyDE, or an agent.
    - A mode that cannot answer falls back to a cheaper one and says why in `fallback_reason`.
    - BM25 stays the default until the eval suite shows another mode beats it.

By default every search is BM25, pinned to one version, with no model and no network. If you
configure model endpoints, or run the bundled local models, a search can also use vectors, a
reranker, an LLM that writes a hypothetical answer, or an agent that browses the docs. Each of
these is opt-in, and each one falls back to a cheaper mode rather than failing the search.

Which configuration to pick (no models, local models or hosted models), with the benchmark numbers
behind it, is on [Recommended defaults](../benchmark/defaults.md).

## Which page do I need

| You want to | Read |
|---|---|
| Change how articles are cut into chunks, or tag them | [Chunks and tags](chunks.md) |
| Connect a model endpoint and assign roles | [AI providers and model roles](providers.md) |
| Make the LLM think less (or more) | [Thinking level](thinking.md) |
| Embed the versions for hybrid search | [Background embedding](embedding.md) |
| Cap what models may spend | [Budgets and rate limits](budgets.md) |
| Limit modes per role or group, or pick your own default | [Who may use which mode](mode-rules.md) |
| Rerank results with a cross-encoder or an LLM | [Reranker and LLM judge](reranking.md) |
| Know when a reranked search found nothing that matches well | [Weak matches](weak-matches.md) |
| Let an agent browse the docs | [Agentic search](agentic.md) |
| Answer repeated questions from a cache | [Re-asked questions](answer-cache.md) |
| Run models with no network | [Local models](local-models.md) |

## Retrieval modes

| Mode | Needs | What it does |
|---|---|---|
| `bm25` | nothing | Full-text search: SQLite FTS5, or on PostgreSQL `pg_search` or full-text search.<br/>Identifiers are indexed whole and by their parts (`camelCase`, `snake_case`, `pkg.mod.fn`).<br/>On SQLite a word of four characters or more also finds the longer words it begins (`tokenizer` finds `tokenizers`) |
| `vector` | an embedding model | Vector search alone: the version's chunks nearest to the query's embedding, with no BM25 half.<br/>Never a default; for comparing what the embedding model finds on its own |
| `hybrid` | an embedding model | BM25 and vector search fused by their scores, each scaled to 0..1 and weighed evenly (the top 50 of each), within the version |
| `hybrid_hyde` | an embedding model and an LLM | HyDE: the LLM writes a short hypothetical answer, whose embedding searches the vector half while BM25 keeps the query.<br/>Cached per query, version and model |
| `agentic` | an LLM | A pydantic-ai agent browses the version's tree and returns the chunks that answer the question, each with a reason.<br/>Never a default; see [Agentic search](agentic.md) |

### Quoted phrases

A query's words are alternatives: `too large` finds every chunk that says "too" or "large",
ranked by how well it matches. That is what lets `retryPolicy` find prose that says "retry
policy". Put words in double quotes to ask for those words in that order, next to each other:
`"too large"` finds "the file is too large to import" and not "large files are skipped, which is
too bad" (#695). Straight quotes (`"too large"`) and curly ones (`“too large”`, as a chat window
or a word processor types them) both work.

- **Free words and phrases mix.** `import "too large"` returns only chunks that hold "too large",
  ranked as `import too large` ranks them. Several phrases must all be there.
- **Where.** In a section's own heading, its parent headings or its text, never across two of
  them.
- **A single quoted word is that word.** `"repository_too_large"` returns what
  `repository_too_large` returns.
- **A quote that is never closed is a plain character.** `"too large` is the query `too large`.
- **Every mode.** In `bm25` the full-text index keeps only the chunks that hold the phrase. In
  `vector`, `hybrid`, `hybrid_hyde` and `agentic`, every result is checked too, the vectors' and
  the agent's picks included: someone who typed quotes expects every result to hold the phrase.
  `vector` first ranks 200 chunks deep, so the limit still fills when enough chunks hold the
  phrase; `hybrid` and `hybrid_hyde` fuse the best 50 of each half as always, and their BM25 half
  holds only chunks with the phrase. A phrase few chunks hold can leave fewer results than the
  limit, or none. The agentic explorer is told that quoted words are an exact phrase, and a
  cached agentic answer is only reused for a question with the same phrases.
- **Every index backend.** On an [external index backend](../configuration/index-backends/index.md)
  the backend ranks by the words and ExactDocs keeps the hits that hold the phrase, from the
  backend's best 200. When fewer of them hold it than the search asks the index for, the
  database's own index (which the backend sits beside) is asked too, and the chunks it finds are
  added: chunks that hold the phrase but rank low by its words are still found, and so are those
  only the database's engine matches (on SQLite, `"cafe creme"` finds "café crème", which the
  phrase rule does not). A match is never dropped because the database's index misses it.
  Which of the two ranks a quoted query: the backend, when enough of its best 200 hold the
  phrase, or when the database's index finds nothing more; the database's index, when it finds
  every chunk the backend kept and more; when each finds chunks the other does not, the
  backend's come first, in its order, then the database index's others. So the same quoted
  query can be ranked by the backend at one limit and by the database's index at a larger one,
  and their top results can differ; every result holds the phrase. Unquoted queries are always
  ranked by the backend. The matches per library (`search_all_docs`' facets) are the database
  index's count, so they can be lower than the results when the backend holds a chunk the
  database's index misses (on SQLite, "too large...." with four dots); a library whose only
  matches are such chunks shows results but no facet. When both indexes add chunks, those the
  database's index adds score at most the backend's last result, so sorting by score keeps
  the order.
- **The same everywhere.** The REST search, `search_docs`, `search_all_docs`, `query-docs` and the
  web UI share the search, so quotes mean the same in each. A phrase is part of the query, so the
  1000-character limit of a query bounds it.

#### How a phrase reads words

One rule, which the in-memory index, the external backends and the check of the vector modes
follow exactly, and the database indexes as closely as their tokenizers allow. On an external
backend, the chunks the database's index adds (above) are matched with its engine's
differences (the table below):

- A word is a run of letters, digits, marks, `_`, `.` and `-`, as the index cuts words. An
  identifier is one word: `"retry_policy first"` matches `retry_policy first`, but `"policy
  first"` does not, because `retry_policy` is not the two words "retry" and "policy" here.
- Letter case and spacing do not count: `"Too   LARGE"` matches "too large", and `"Straße groß"`
  matches "STRASSE GROSS" (case folding, as for unquoted words; a dotted capital `İ` reads as
  `i`).
- Dots before a word and dots or dashes after it do not count: `"env file"` matches "the .env
  file", and `"too large"` matches "... is too large." and "too large...". An underscore does:
  `"foo bar"` does not match "foo_ bar".
- Accents count: `"cafe creme"` does not match "café crème".

Where an engine differs:

| | SQLite (FTS5) | PostgreSQL, `pg_search` |
|---|---|---|
| Accents | ignored, for every word (FTS5's `unicode61` removes them): `"cafe creme"` matches "café crème" | counted |
| Case folding that changes a word's length | the text is only lowercased: `"Straße groß"` finds "STRASSE GROSS", but `"STRASSE GROSS"` does not find "Straße groß" | the same |
| Dots and dashes | only before the phrase's first word (one dot) and after its last (up to three dots: "too large...." does not match) are left out; a word inside the phrase written `.env` or `large.` in the text matches only written so in the quotes, and a run of dots or dashes between two words (`too ... large`) separates them | not counted, as the rule says |
| Identifiers | as the rule | an underscore and a hyphen inside a word are the same (`"retry-policy first"` matches "retry_policy first", and the other way round); a dot is not, nor is no separator (`retry.policy`, `retrypolicy`) |
| Non-ASCII letters in the C locale | as the rule | a database in the `C` locale lowercases ASCII letters only: `"istanbul city"` does not find "İstanbul city" (the case folding of the quoted words still applies) |

On top of any mode, a search can be reranked by a cross-encoder ([Reranker](reranking.md#reranker)) or by an
LLM judge ([LLM judge](reranking.md#llm-judge)).

Every mode stays pinned to the version asked for. When a mode cannot answer, the search answers with
a cheaper one and says why in `fallback_reason`:

| Mode | Falls back when | `fallback_reason` |
|---|---|---|
| `vector`, `hybrid` | the version is not embedded yet | `embedding_in_progress` |
| `vector`, `hybrid` | the embedding model fails on the query | `embedding_unavailable` |
| `vector`, `hybrid`, `hybrid_hyde` | the vector store's extension cannot be loaded | `vector_store_unavailable` |
| `hybrid_hyde` | a budget is used up, the caller hit the LLM rate limit, or the LLM failed or timed out | `llm_budget_reached`, `llm_rate_limited`, `llm_unavailable` |
| `agentic` | a limit, a budget, a loop or a failure ended the run | `agent_limit_reached`, `llm_budget_reached`, `agent_loop_detected`, `agent_failed` |
| any | the library's or instance's mode cannot run (its model was removed) | `mode_unavailable` |
| any | the account's, library's or instance's mode is one the account may not use | `mode_not_allowed` |

### Which mode answers

```mermaid
flowchart TD
    q["A search"] --> named{"Does the call name a mode?"}
    named -- yes --> runs{"Can that mode run?"}
    runs -- no --> err["Error: mode_unavailable,<br/>naming the missing model role<br/>(mode_not_allowed when the account may not use it)"]
    runs -- yes --> answer["Search in that mode"]
    named -- no --> own{"Did the account pick its own mode?"}
    own -- yes --> chosen["That mode"]
    own -- no --> lib{"Does the library have a mode?"}
    lib -- yes --> chosen
    lib -- no --> inst{"Is EXACTDOCS_AI__MODE set?"}
    inst -- yes --> chosen
    inst -- no --> auto["The best default the configured models allow<br/>(BM25 today)"]
    chosen --> can{"Can it run, and may the account use it?"}
    can -- yes --> answer
    can -- no --> next["The next mode answers,<br/>with fallback_reason: mode_unavailable<br/>or mode_not_allowed"]
```

A mode becomes a default only once the [eval suite](../evals/index.md) shows that it beats BM25. None has
yet, so BM25 is the default: set `EXACTDOCS_AI__MODE=hybrid`, or a library's mode, to use hybrid
search. A library's mode is set with `PUT /api/v1/libraries/{owner}/{repo}/retrieval`, and setting
one whose model is not configured is refused.

An operator can limit the modes of an account role or a group, and every account can pick its own
default among the modes it may use: [Who may use which mode](mode-rules.md).

A call that asks for a mode that cannot run fails, but a library or instance mode that cannot run
never fails a search. `vector_store_unavailable` means the hybrid modes cannot load the vector
store's extension (sqlite-vec on SQLite, pgvector's `vector` on PostgreSQL); `/healthz` names it in
`vector_store_missing`, and BM25 keeps answering.

Searching across libraries (`search_all_docs`, `GET /api/v1/search`) and `resolve-library-id`
ignore the library and instance modes: their scores must compare across libraries. They are BM25
unless `GET /api/v1/search` names `mode=vector` or `mode=hybrid` (the search playground does). Then
the query is embedded once, and every chosen library's default version that the configured model
has embedded is ranked by distance in that one space, so the distances compare across libraries;
`hybrid` fuses that ranking with the BM25 one, as within a version. Each result carries its
`bm25_rank` and `vector_rank`. A library with AI off, or not embedded yet, is left out of the
vector ranking and named in `libraries_without_vectors`; when none can be, BM25 answers with the
`fallback_reason`. [Flows](../flows/retrieval-modes.md) has more diagrams of the retrieval paths.

<figure class="xd-shot" markdown>

![The versions table of a library and, below it, the retrieval mode and embedding model the library uses](../assets/screenshots/library-versions-light.webp#only-light){ loading=lazy }
![The versions table of a library and, below it, the retrieval mode and embedding model the library uses](../assets/screenshots/library-versions-dark.webp#only-dark){ loading=lazy }

<figcaption>A library's versions, and the retrieval mode and embedding model it uses.</figcaption>

</figure>
