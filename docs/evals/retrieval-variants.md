# Retrieval variants

!!! abstract "TL;DR"
    - `just retrieval-variants` changes the **search** and nothing else: the words matched, how
      tokens are cut and stemmed, the column weights, a reranker, how two halves are fused, and
      how much is returned (#732, #734, #735).
    - It keeps the corpus as the importer stored it and builds the index in process, as ExactDocs'
      SQLite index is built. Its plain variant is the search before #732 (index format 2);
      `prefix: all` with `tokens: beside` gives every case the rank the app gives it now.
    - Each variant is tested against the shipped search, or the variant `--against` names, by
      the benchmark's paired tests, on one part of the golden set: settings are chosen with
      `--part tuning`, results published from `--part held-out`.
    - A reranker or an embedding model never becomes a dependency: its scores are read from a
      file that `variant_scores.py` writes.

The [retrieval benchmark](retrieval-benchmark.md) measures what ExactDocs ships, and the
[grid](retrieval-grid.md) cuts and embeds the corpus other ways. This tool is for the questions
between them: what a change to the search itself would do. Nothing in it changes what ExactDocs
ships.

```bash
just retrieval-variants --offline --part tuning                       # choose settings here
just retrieval-variants --offline --part held-out --scores <folder>   # publish from here
just retrieval-variants --offline --part tuning --only 'content-*,news-*'
```

## What a run does

1. It imports every pinned version at the `default` chunking into a temporary model-free instance
   and reads back the chunks the importer stored.
2. It indexes them in an in-memory SQLite FTS5 table with ExactDocs' columns, tokenizer and
   weights. A file that is the same in two versions is indexed once, as ExactDocs stores a blob's
   chunks once, so the BM25 statistics are those of the app's index. Ties are broken by chunk ID,
   as in the app.
3. Each variant of `packages/exactdocs/evals/golden/variants.yaml` searches the version a case
   asks, takes BM25's best 50 chunks, applies its settings and returns its chunks, grouped by
   article as `search_docs` groups them.
4. Each case is scored by chunk ID with the benchmark's own rows
   ([metrics](retrieval-benchmark.md#metrics)), and each variant is tested against the first one
   in the file, the shipped search, or against the variant `--against <name>` names (which then
   runs first, whatever `--only` picks).

The report is `<out>/retrieval-variants.json` and `.md` (default `reports/evals/variants/`), in
the retrieval benchmark's format. A test holds the plain variant to the rank the app's own search
gives each case.

## The settings

A setting left out is the shipped search's.

| Setting | Values | What it does |
|---|---|---|
| `query` | `all`, `content` | `content` leaves the question's filler out of the query (`how`, `do`, `i`, `the`, `what` ...: `TERM_HASH_STOP_WORDS`) |
| `tokens` | `indexed`, `clean`, `split`, `beside` | `clean` indexes the heading, path and text as whole words without a leading dot or a trailing full stop or dash: `.safeParse()` as `safeparse`. `split` indexes them as the identifiers column is, each word whole and then its parts: `retryPolicy` as `retrypolicy retry policy`. `beside` keeps them as written, weighted 0, and ranks by three more columns that hold them split: what ExactDocs does since #732 |
| `prefix` | `none`, `identifiers`, `all` | a term also matches as the start of a longer token (FTS5's `"term" *`): only a word written as an identifier (`_`, `.` or `-` inside, a case change, a letter and a digit, a `(` after it), or every term of 4 characters or more (`PREFIX_MIN`) |
| `proximity`, `proximity_weight` | a window, a weight | the pairs of neighbouring words of the question, filler left out, are searched as phrases (0) or within that many tokens (`NEAR`), in the heading, path or text; their BM25 score times the weight is added to BM25's chunks |
| `stem` | `true` | FTS5's `porter` stemmer in front of the tokenizer |
| `weights` | one number per column, in table order | the heading, path, text and identifiers weights (20, 4, 1 and 0.1 as shipped); with `tokens: beside` the seven of `FTS_COLUMNS` (0, 0, 0, 0.1, 20, 4 and 1 as shipped) |
| `news_weight` | 0 to 1 | multiplies the BM25 score of a chunk whose article path looks like a blog post, a changelog or release notes, unless the question asks what changed (`changed`, `still`, `upgrade`, a version ...) |
| `rerank`, `rerank_top_n` | a scores file, a depth | the first `rerank_top_n` chunks (32 unless given) are reordered by the scores in `<scores>/<rerank>.json`; the rest keep their order |
| `dense`, `fusion`, `rrf_k`, `alpha` | a scores file, `rrf` or `convex` | BM25's chunks are fused with a dense ranking read from a file: by reciprocal rank fusion, or by `alpha` times the dense score plus the rest times BM25's, each scaled to 0..1 over its own half |
| `depth` | chunks | how many chunks each half hands to the fusion: BM25's best and the dense ranking's best (50 as shipped, `RRF_DEPTH`); BM25 alone and a reranker's candidates are taken at this depth too |
| `results` | 1 to 50 | how many chunks are returned (10 as the benchmark asks) |
| `min_score_ratio` | 0 to 1 | only the chunks scoring at least this share of the first one's BM25 score are returned |
| `token_budget` | tokens | chunks are returned best first while they fit; the first always is |
| `group_by` | `article`, `chunk` | as `search_docs` groups |

## Scores files

A variant with `rerank` or `dense` reads what a model said from `<scores>/<name>.json`: per case
and chunk ID a score, and per case the time scoring took. Without the file the variant is reported
unavailable. The latency of a reranked variant is the in-process search plus that recorded time.

`--candidates <file>` writes every case's BM25 candidates with their text.
`packages/exactdocs/evals/variant_scores.py` scores them with a local cross-encoder, a
Cohere-compatible `/rerank` endpoint or an LLM judge behind an OpenAI-compatible endpoint, and
writes the scores file:

```bash
just retrieval-variants --offline --only none --candidates candidates.json
uv run --with sentence-transformers python packages/exactdocs/evals/variant_scores.py \
  cross-encoder Alibaba-NLP/gte-reranker-modernbert-base candidates.json scores/gte-modernbert-base.json
RERANK_API_KEY=... uv run python packages/exactdocs/evals/variant_scores.py \
  cohere jina-reranker-v3 candidates.json scores/jina-reranker-v3.json --url https://api.jina.ai/v1/rerank
JUDGE_API_KEY=... uv run python packages/exactdocs/evals/variant_scores.py \
  judge anthropic/claude-haiku-5.5 candidates.json scores/judge-haiku-5.5.json \
  --url https://openrouter.ai/api/v1/chat/completions --cut 3000
```

A dense ranking is written from every chunk of the versions asked, which `--chunks <file>` lists
with the text ExactDocs embeds (the heading path, then the chunk; the stored chunks hold no
article title). `run_dense_scores.py` embeds them with ExactDocs' own local embedder, a model
pulled with `exactdocs models pull` and bound as the app binds it, so a query gets the
instruction the app puts in front of it for that model. It keeps each case's best `--depth`
chunks by cosine. Only what the app cannot set is an option: `--query-prefix` for a model the app
gives no instruction (it refuses one that has an instruction), `--passage-prefix`, and
`--window`, the most tokens of a chunk read (it fails when the model's tokenizer cannot be
reached rather than run without it):

```bash
just retrieval-variants --offline --only none --chunks chunks.json
exactdocs models pull nomic-ai/nomic-embed-text-v1.5
uv run python packages/exactdocs/evals/run_dense_scores.py nomic-ai/nomic-embed-text-v1.5 \
  chunks.json scores/dense-nomic-embed-v1.5.json --depth 50 --window 512 \
  --query-prefix 'search_query: ' --passage-prefix 'search_document: '
```

The judge is asked with ExactDocs' own judge instructions. A hosted run costs money and is started
by hand, never in CI. The scores behind the recorded run are kept in
`packages/exactdocs/evals/results/variant-scores/`, so its results can be computed again without a
model.

The same files set each reranker's weak-match threshold (#747,
[Weak matches](../search/weak-matches.md)). `weak_match.py` prints it, with the share of
unanswerable and answerable questions it flags on each part:

```bash
uv run python packages/exactdocs/evals/weak_match.py candidates.json \
  packages/exactdocs/evals/results/variant-scores/gte-modernbert-base.json
```

## When it runs

By hand. The tests (`tests/evals/test_retrieval_variants.py`) run every setting on a few chunks
and the command on the tiny corpus, with scores written by the test. The recorded run is on
[Rerankers, the query and result size](../benchmark/retrieval/variants.md).
