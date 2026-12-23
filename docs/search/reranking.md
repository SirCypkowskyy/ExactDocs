# Reranker and LLM judge

!!! abstract "TL;DR"

    - A cross-encoder reranker reorders the best candidates of every search.
    - `gte-reranker-modernbert-base` is the recommended one where a GPU or many cores serve it. On a
      small CPU, leave reranking off ([Which cross-encoder](#which-cross-encoder)).
    - An LLM judge can rerank instead, where it is chosen with `rerank_with = "judge"`.
    - The judge can be a decision model behind the System One API (TypeSafe's Jev, Ollama, basal)
      instead of an LLM.
    - A reranker or judge that fails never fails a search: the order stays, and the result says why.
    - A measured reranker also says when even its best match is weak ([Weak matches](weak-matches.md)).
    - Only the query and the chunk text are sent, never a library, version or user.

## Reranker

A cross-encoder reranker reorders the best candidates of every search (`search_docs`, `query-docs`,
the REST search) for precision. A hybrid search is reranked the same way, after the fusion. The
reranker speaks one of two HTTP dialects:

```toml
[ai.providers.cohere]                   # Cohere-compatible POST <base_url>/rerank
kind = "openai-compatible"
base_url = "https://api.cohere.com/v2"  # Jina: https://api.jina.ai/v1, Voyage: https://api.voyageai.com/v1
api_key_file = "/run/secrets/cohere_key"

[ai.providers.tei]                      # Text Embeddings Inference: POST <base_url>/rerank
kind = "tei"
base_url = "http://tei:8080"

[ai.reranker]
model = "cohere:rerank-v3.5"            # or "tei:BAAI/bge-reranker-base" (TEI serves one model)
top_n = 32                              # candidates reranked per search (1 to 200)
timeout = 2.0                           # seconds for building the reranker and its call
```

vLLM and LiteLLM (`kind = "vllm"` or `"litellm"`, with a base URL ending in `/v1` or `/v2`) and
Azure AI Foundry's Cohere deployments (`openai-compatible`) speak the Cohere-compatible dialect
too. A `tei` profile still needs the `exactdocs[ai]` extra, like every profile, although it only
uses `httpx2`.

Only the query and the candidates' chunk text are sent: each cut to 8,000 characters, in batches
of 100 (32 for TEI). A library name, a version or a user is never sent.

A reranker that times out, fails or answers something unusable never fails a search. The results
keep their order, with no `rerank` step in `retrieval.steps` and `fallback_reason`
`reranker_timeout` or `reranker_failed`, and the failure is logged without the query. Whatever the reranker raises (an
HTTP client closed under the call because its profile was edited, a partly installed SDK) counts as
`reranker_failed`. Traces show it as the `rerank` stage, without the query or any text.

With a `limit` above `top_n`, the reranked results come first and the rest follow in the mode's
order, with the mode's scores, which are not comparable with the reranker's.

A vector backend with a ranker of its own can rerank instead (#473): with Azure AI Search and a
`semantic_configuration`, a hybrid search that reranks is reranked by Azure's semantic ranker in
the same request (the query's text goes to Azure with it, which already holds the chunks), shows
as a `rerank` step without a model, and the reranker above is not called for it. Whatever Azure does not rerank
(other modes, a ranker over capacity or refused) is reranked here as above. See
[Azure AI Search](../configuration/index-backends/azure-search.md).

With any provider profile other than `local` configured, the provider SDKs are loaded in a worker
thread at start, so the first search never waits for them. A load that fails is a warning, not a
stop.

### Which cross-encoder

Use **`Alibaba-NLP/gte-reranker-modernbert-base`** (150M parameters, Apache-2.0) where it has a
GPU, through TEI, or a CPU with many cores to itself (#744). On a small CPU, leave reranking off:
`Xenova/ms-marco-MiniLM-L-6-v2` is faster but does not improve the results. For a hosted reranker,
`jina-reranker-v3` (Jina's base URL above) and an LLM judge were measured too
([Recommended defaults](../benchmark/defaults.md#hosted-models)).

On the golden set's held-out part (133 answerable questions), over BM25's first 32 chunks at
`default`, with BM25 as it was before #800:

| Reranker | Measured through | recall@1 | recall@5 | MRR | search p50 / p95 |
|---|---|---|---|---|---|
| none | ExactDocs | 69.9% | 93.2% | 0.798 | 42 / 51 ms |
| `ms-marco-MiniLM-L-6-v2` | sentence-transformers (#735) | 76.7% (p 0.076) | 94.0% | 0.841 | 0.16 / 0.18 s, GPU |
| `gte-reranker-modernbert-base` | sentence-transformers (#735) | 83.5% (p 0.002) | 97.0% (p 0.031) | 0.894 | 1.7 / 2.2 s, GPU |
| `gte-reranker-modernbert-base` | ExactDocs, `local:` | 83.5% (p 0.002) | 97.0% (p 0.031) | 0.894 | 19.3 / 25.2 s, CPU |
| `gte-reranker-modernbert-base-int8` | ExactDocs, `local:`, fastembed 0.10.0 | 83.5% (p < 0.001) | 96.2% (p 0.13) | 0.893 | 10.4 / 13.8 s, CPU, fastembed 0.9.1 |

The GPU is an Apple M1 Pro's (MPS); the CPU runs are ExactDocs' own search
(`just retrieval-bench --configs bm25+ce --chunkings default --part held-out
--local-reranker <model>`) on the same machine's CPU, with ONNX Runtime on 5 threads and the
timeout raised to 30 s; no search timed out. ExactDocs' own search with the full model gives the
same recall@1, recall@5, MRR and nDCG@10 as the measurement outside it, and about the same tokens
before the answer (1,340 against 1,342).

The `local:` runs above used fastembed 0.9.1, except the 8-bit model's recall and MRR, measured
again with 0.10.0 (22 December 2026, 4 threads, a 60 s timeout that no search reached). With 0.9.1
that row was 80.5%, 95.5% and 0.871. The 8-bit model's score for a candidate depends on the others
in its batch, and 0.10.0 batches candidates of similar length together. Scored with both versions,
the same candidates gave another first result for 29 of the 133 questions, but no significant
difference: recall@1 +3.0 points (-2.3 to +8.3, p 0.27), the same recall@5 and MRR +0.02 (p 0.26).
The full model's scores change by about 0.000001 between the versions, and its order did not change
on the 32 texts tried. Every CPU time on this page is from 0.9.1.

Over the BM25 shipped since #800, `gte-reranker-modernbert-base` puts 97.7% of these answers in
the first five against 94.0% (+3.8, p 0.031), and 83.5% first against 78.2% (+5.3, p 0.17). This
is an estimate: the model had scored only the chunks the old BM25 returned.

**MiniLM no longer helps.** In the [retrieval run](../benchmark/retrieval/index.md) of December
2026 it scores 92.6% recall@5 over BM25 at `default`, against 94.2% without it (p 0.20), and 92.6%
over hybrid search, against 95.3% (p 0.019). Since #800 BM25's own order is as good as
MiniLM's.

**On a small CPU `gte-reranker-modernbert-base` is too slow**, so use
[hybrid search](index.md#retrieval-modes) alone there. On 2 cores of an NVIDIA GB10's Grace CPU (an
instance limited to `--cpus 2`), reranking the real top 32 of 20 searches took, per search:

| Model | Candidates | p50 | p95 |
|---|---|---|---|
| `ms-marco-MiniLM-L-6-v2` | 32 | 2.5 s | 2.9 s |
| `gte-reranker-modernbert-base` | 32 | 21.6 s | 39.3 s |
| `gte-reranker-modernbert-base-int8` | 32 / 16 / 10 | 8.4 / 4.9 / 2.7 s | 16.7 / 11.7 / 6.0 s |

A `local` reranker's timeout is 5 s unless set (60 s at most). A reranker slower than that
times out on every search, and the search keeps BM25's order with `fallback_reason`
`reranker_timeout`, so it adds latency and changes nothing.

**In process** (the `[local]` extra; [Local models](local-models.md)):

```bash
exactdocs models pull Alibaba-NLP/gte-reranker-modernbert-base        # 600 MB, or -int8: 150 MB
```

```toml
[ai.reranker]
model = "local:Alibaba-NLP/gte-reranker-modernbert-base"
top_n = 32
timeout = 30.0                          # what the CPU above needs; measure yours
```

Both names come from the model's own ONNX export, pulled at a pinned commit (`f7481e60`), and
read at most 1,024 tokens of the query and a candidate together, as measured; the model's own
window is 8,192.

**Through TEI**: Text Embeddings Inference 1.10 lists the model among the rerankers it serves.
For a GB10 (Blackwell 12.1, aarch64) the image is
`ghcr.io/huggingface/text-embeddings-inference:121-1.10`, for an aarch64 CPU `cpu-arm64-1.10`:

```toml
[ai.providers.tei]
kind = "tei"
base_url = "http://tei:80"

[ai.reranker]
model = "tei:Alibaba-NLP/gte-reranker-modernbert-base"
top_n = 32
```

TEI reads up to the model's 8,192 tokens (ExactDocs cuts each candidate to 8,000 characters), not
the 1,024 measured. Its latency on a GPU has not been measured yet: on the GB10 tried, the GPU's
memory was held by other workloads, CUDA could not start, and TEI fell back to the CPU.

## LLM judge

Without a cross-encoder endpoint, or for better judgments than one gives, a small, fast LLM can
rerank instead. The `judge` role (any chat profile; it defaults to the `llm` role) rates every
candidate in one call, with a whole score from 0 to 10 per candidate. Since it costs an LLM call
per search, it only reranks where it is chosen:

```toml
[ai.judge]
model = "corp:gpt-4.1-mini"             # optional: the [ai.llm] model when unset
timeout = 10.0                          # seconds for building the model and its one call

[ai]
rerank_with = "judge"                   # EXACTDOCS_AI__RERANK_WITH; default "cross_encoder"
```

A library chooses for itself with `rerank_with` (`cross_encoder` or `judge`) in its retrieval
settings or the UI; unset, the instance's choice applies. When both a cross-encoder and a judge
are configured, the cheaper cross-encoder reranks unless the judge is chosen. A library that
chooses the judge without one configured is reranked by the cross-encoder, if there is one.

### What the judge sees

It gets the best of the same top N as the cross-encoder, as many as fit
one bounded call: at most 64 candidates and about 18,500 input tokens.[^judge-tokens] That keeps
the call under the 60,000 tokens one LLM step may use, even for code full of escaped `<`, `>` and
`&`, or base64 broken by spaces, or rare scripts at 3 tokens a character, so a call is never
stopped after it was paid for. With 2,000 characters per candidate that is about 32 English or code
candidates, or 9 CJK ones. Candidates beyond those keep the mode's order after the judged ones, and
`coverage.reranked` counts only the judged.

The judge gets the query and each candidate's chunk text (cut to 2,000 characters), named by
position (`c1`, `c2`...), never by chunk ID, and never a library name, a version or a user. The
prompt and the instructions mark them as untrusted, delimited text, and every `<`, `>` and `&` in
them is escaped, so a candidate cannot close its delimiter.

### What it may answer

Its answer may only reorder the candidates it was given. Ratings that name
an ID it was not given (anything but exactly `c1` to `cN`), rate a candidate twice, leave one out or
go outside 0 to 10 are refused at once, with no retry, and the search keeps its order with
`fallback_reason` `reranker_failed`. A judge that does not answer within its timeout keeps the
order with `reranker_timeout`.

It is an LLM step, so it counts against the budgets and the LLM search rate limit (once per search,
together with HyDE's step). Once a budget is used up, the search keeps its order with
`fallback_reason` `llm_budget_reached` without calling it. Traces show it as the `judge` stage,
without the query, the candidates or the ratings.

## Decision model (System One API)

A decision model answers typed questions about a text with probabilities and writes no text.
TypeSafe's Jev is the first; it is served over `POST /v1/systemone`, and other servers speak the
same API: Ollama 0.35 and later for the decision models it runs, and
[basal](https://github.com/rkinas/basal)'s `basal-serve` for the basal models. A profile of kind
`system-one` points at such a server, and the `judge` role takes its model:

```toml
[ai.providers.jev]                      # TypeSafe: POST https://api.typesafe.ai/v1/systemone
kind = "system-one"
base_url = "https://api.typesafe.ai"    # Ollama: http://ollama:11434, basal: http://basal:8000
api_key_file = "/run/secrets/typesafe_key"   # none for Ollama or basal

[ai.judge]
model = "jev:jev-1.14.0"                # or "jev:jev-latest", which moves with each release
timeout = 10.0

[ai]
rerank_with = "judge"                   # or per library, as for an LLM judge
```

The same in the environment: `EXACTDOCS_AI__PROVIDERS__JEV__KIND=system-one`,
`EXACTDOCS_AI__PROVIDERS__JEV__BASE_URL=https://api.typesafe.ai`,
`EXACTDOCS_AI__PROVIDERS__JEV__API_KEY=...`, `EXACTDOCS_AI__JUDGE__MODEL=jev:jev-1.14.0` and
`EXACTDOCS_AI__RERANK_WITH=judge`. A library can take a decision model as its own `judge` and
choose `rerank_with = "judge"` in its retrieval settings, as with any judge. `exactdocs ai check`
asks the model one yes/no question.

A `system-one` profile serves the `judge` role only. It has no embeddings and no rerank endpoint,
and as the `llm` role every call fails (HyDE and the agentic mode need text), which
`exactdocs ai check` reports. So set `[ai.judge]` to it and leave `[ai.llm]` on a chat model, or
unset. It takes no thinking level.

### What it is asked

One request per search. Its `state` is the query and the candidates' chunk text, each cut to
2,000 characters and named by position:

```json
{
  "model": "jev-1.14.0",
  "state": {"query": "how do I retry failed calls", "candidates": {"c1": "...", "c2": "..."}},
  "questions": {
    "c1": {"type": "noul", "instructions": {"field": "c1",
           "question": "Does the documentation passage in `candidates.c1` answer the search query in `query`?"}},
    "c2": {"type": "noul", "instructions": {"field": "c2", "question": "..."}}
  }
}
```

Each question is a yes/no question (`noul`), answered with the probability of yes, and the
candidates are reordered by it; a result's `score` is that probability. No chunk ID, library,
version or user is sent. The candidates are the same as an LLM judge's: the best of the top N that
fit one call, at most 64 and about 18,500 estimated input tokens, and the ones beyond keep the
mode's order. For prose and code that is within Jev's limits (32,000 tokens for the state and one
question, 64,000 for a request); text that takes far more tokens than estimated can still be
refused, and the search then keeps its order. Ollama takes at most 64 questions and a 64 KiB
request, and the smallest basal model reads 8,192 tokens: with those, lower `[ai.reranker] top_n`
(or the library's) until a call fits.

### When it fails

A decision model that does not answer within `[ai.judge] timeout` keeps the order with
`fallback_reason` `reranker_timeout`. An HTTP error (a `429` included: one attempt, no retry), an
answer that is not exactly one probability from 0 to 1 per question, or a body that is not the
API's keeps it with `reranker_failed`. The search itself never fails, and the failure is logged
without the query, the text or the key.

### Cost and budgets

It counts as the judge does: against the budgets and the LLM search rate limit, once per search,
and `llm_budget_reached` skips it. The tokens recorded are the ones the API reports
(`usage.input_tokens`). TypeSafe bills input tokens only; Jev 1.13 and 1.14 are listed at $0.042
per million, which is the price the bundled list gives a `system-one` profile's Jev model. Any
other decision model is unpriced: with a US dollar budget, give it a price under `[ai.prices]`
(0 for one you run yourself).

### What is known about its ranking

Nothing has been measured on ExactDocs' golden set yet: the adapter is tested against a stand-in
of the API, and the comparison with the cross-encoders and an LLM judge is still open (#735).
Published results disagree:

- [Ebrahimi et al., arXiv 2611.37664](https://arxiv.org/abs/2611.37664) reproduce pointwise
  binary, pointwise graded and list-based reranking with Jev on 14 datasets (TREC DL, BEIR,
  BRIGHT). They report the graded mode as comparable to GPT-4o-mini, up to 28 times faster and 80%
  cheaper, and the list-based mode failing badly on long-tail passage distributions.
- [Dinzinger et al., arXiv 2610.32318](https://arxiv.org/abs/2610.32318) compare decision
  fine-tunes with reranker fine-tunes of the same Qwen backbones on ten TREC DL and BEIR
  collections. The reranker fine-tune wins by 5 to 29 nDCG@10 points on every backbone from 0.6B
  to 9B, and the two tie at 27B. Decision models are better calibrated from 4B upward, which did
  not make up for the weaker ranking at a fixed threshold.

ExactDocs asks the binary question (one yes/no per candidate, all candidates in one state), the
shape the issue describes. The graded mode the first study found best, and one request per
candidate as TypeSafe's own reranking cookbook does, are not implemented.

[^judge-tokens]: Tokens are estimated at 4 characters per token for ASCII text, 1.5 for long ASCII
    runs without whitespace (base64, hashes), 4 tokens for a character above U+FFFF (CJK Extension
    B, emoji) and one token for any other character (CJK, Cyrillic, control characters...).
