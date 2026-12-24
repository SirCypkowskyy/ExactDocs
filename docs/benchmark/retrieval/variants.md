# Rerankers, the query and result size (#732, #734, #735)

!!! abstract "TL;DR"
    - Measured on the golden set's held-out part (133 answerable questions), every setting chosen
      on the tuning part. BM25 at `default` there: first result right 69.9%, recall@5 93.2%,
      3,435 tokens returned per question.
    - **A current reranker is the largest gain measured so far.** `gte-reranker-modernbert-base`
      over BM25's first 32 chunks puts the answer first for 83.5% (+13.5 points, p 0.002) and in
      the first five for 97.0% (+3.8, p 0.031), in 1.7 s per search on an Apple M1 Pro's GPU.
      Jina's hosted `jina-reranker-v3` reaches 87.2% and 97.7% in 0.6 s. An LLM judge
      (`claude-haiku-5.5`) reaches 92.5% and 97.7% for about $1.86 per 1,000 searches.
    - Behind TEI on a GB10's GPU, ExactDocs' own search with `gte-reranker-modernbert-base` takes
      219 ms (p50) and 303 ms (p95). On the 313 answerable questions the held-out part has now it
      puts the answer first for 87.9% (+10.2 over the BM25 shipped now, p < 0.001) and in the
      first five for 97.1% (+3.2, p < 0.001) ([below](#through-tei-on-a-gpu-744)).
    - An open System One decision model, `nimble` in Ollama on the same GPU, ranks as well as that:
      88.5% (+10.9, p < 0.001) and 96.5% (+2.6, p 0.012). It takes 7.2 s per search (p50).
      TypeSafe's Jev is not measured ([below](#an-open-decision-model-in-ollama-1101)).
    - The cross-encoder ExactDocs offers today (`ms-marco-MiniLM-L-6-v2`) gains 6.8 points at
      rank 1, not significant here (p 0.076). Over the BM25 shipped since #800 it gains nothing
      ([Retrieval results](index.md#what-it-shows)).
    - **A reranked search can return a third of the text.** Three results after
      `gte-reranker-modernbert-base` are 971 tokens (28% of today's), with rank 1 still 10.5
      points above today's ten results and no metric significantly worse. Without a reranker no
      way to return less reaches a third without losing answers.
    - Query and index changes help rank 1 by 3 to 6 points each; only stemming (+6.0, p 0.035) is
      significant alone, and on the tuning part it lost rank 1. On the held-out part grown to 313
      answerable questions (#746) stemming, clean tokens and the identifiers column at 0.5 are
      significant against plain BM25, and none adds anything on top of what ships
      ([below](#on-the-larger-held-out-part-746)). **Prefix matches with identifiers
      split in every column** reach 78.2% (+8.3, p 0.012) with no metric significantly worse:
      ExactDocs' SQLite index does that since #732
      ([Identifier parts and prefixes](../../decisions/lexical-search.md)). A proximity boost was
      not confirmed.
    - The result size shipped: with a reranker a search returns 3 results or 1,000 tokens by
      default, without one `query-docs` returns 3,000 tokens
      ([Smaller search results by default](../../decisions/result-size.md), #734). So did the
      fusion and the query instruction, measured again in the app (#745): hybrid on bge-small now
      puts the answer first for 79.0% (+9.0 points over BM25, p 0.007). Each other winner has a
      follow-up issue.
    - **The fusion's candidate depth and the newer small embedders change nothing.** Handing the
      fusion 30 to 200 chunks per half instead of 50 gives the same rank 1 on the held-out part,
      and 10 loses MRR. None of `snowflake-arctic-embed-xs`, `-s` and `nomic-embed-text-v1.5` beats
      bge-small: arctic-embed-xs ties it, and the other two are 3 to 4.5 points lower at rank 1.
      `Qwen3-Embedding-0.6B` did not fit in an hour on this CPU, and EmbeddingGemma needs a licence
      accepted on the Hub ([below](#fusion-depth-and-newer-embedding-models)).

The [failure reading](failures.md) found that most questions the default search does not answer
first already have the answer in the first results. This page measures what moves it up, and how
little a search can return once it is up, with [`just retrieval-variants`](../../evals/retrieval-variants.md).

| | |
|---|---|
| Report | `packages/exactdocs/evals/results/retrieval-variants.json`; the models' scores in `results/variant-scores/` |
| Recorded | 2 December 2026, for #732, #734 and #735; the prefix, proximity and split rows on 12 December 2026 (#732), when the whole run was made again: every earlier row ranks as before, only the timings moved; the fusion depth and embedding model rows later that day (#732), again with every earlier row as before |
| Questions | the held-out part (161 cases, 133 answerable, `sha256:bdca0cc28a77b4ca`); settings chosen on the tuning part |
| Machine | Apple M1 Pro (10 CPUs), macOS; local models on its GPU (MPS) through sentence-transformers, shared with other jobs; the `-cpu`, arctic and nomic dense scores on its CPU through fastembed 0.9.1 |
| Tested against | BM25 at `default` as shipped before #732 (index format 2), on the same questions (McNemar mid-p for recall, a permutation test for MRR and nDCG@10) |

!!! warning "What 133 questions can show"
    The held-out part these results come from confirms a difference of about 8 points and cannot
    tell 3 from none ([Golden set](../golden-set.md#tuning-and-held-out-parts)). A gain marked not
    significant below may be real. Since #746 the part has 313 answerable questions; the lexical
    variants were asked of it again ([below](#on-the-larger-held-out-part-746)). The failures of both parts were read before the candidates were chosen
    ([Why the first result is wrong](failures.md#what-this-reading-is-not)).

## Rerankers (#735)

Each reranker reorders the same candidates: BM25's first 32 chunks, the depth every one of them
did best at on the tuning part (10, 20, 32 and 50 were tried; 50 added nothing). The results are
then grouped by article as `search_docs` groups them.

| Reranker | Size | recall@1 | recall@5 | MRR | nDCG@10 | tokens to the answer | within 1,000 tokens | p50 / p95 per search |
|---|---|---|---|---|---|---|---|---|
| none (BM25 at `default`) | - | 69.9% | 93.2% | 0.798 | 0.752 | 1,472 | 41.3% | 3 / 6 ms |
| `ms-marco-MiniLM-L-6-v2`, today's local cross-encoder | 23M | 76.7% (+6.8, p 0.076) | 94.0% (p 0.62) | **0.841** (p 0.048) | 0.770 | 1,492 | 41.3% | 164 / 177 ms |
| `BAAI/bge-reranker-v2-m3` | 568M | **79.7%** (+9.8, p 0.013) | 95.5% (p 0.29) | **0.871** | **0.812** | 1,722 | 42.1% | 3.3 / 4.4 s |
| `Alibaba-NLP/gte-reranker-modernbert-base` | 150M | **83.5%** (+13.5, p 0.002) | **97.0%** (+3.8, p 0.031) | **0.894** | **0.836** | 1,342 | 47.4% | 1.7 / 2.2 s |
| `jina-reranker-v3`, hosted | hosted | **87.2%** (+17.3, p < 0.001) | **97.7%** (+4.5, p 0.016) | **0.919** | **0.852** | 1,157 | **56.4%** | 0.6 s / see below |
| LLM judge, `claude-haiku-5.5` | hosted | **92.5%** (+22.6, p < 0.001) | **97.7%** (+4.5, p 0.016) | **0.950** | **0.878** | 1,359 | **49.6%** | 2.9 / 3.9 s |
| System One decision model, TypeSafe's Jev (#738) | hosted | not measured: needs a key | | | | | | |
| System One decision model, `nimble` (#1101) | 9B | measured later, on more questions: [below](#an-open-decision-model-in-ollama-1101) | | | | | | |

Bold: significantly better than no reranking. Latency is the reranking of 32 candidates, one
question at a time, added to the BM25 search.

- **The local models ran on the laptop's GPU**, with a window of 1,024 tokens (MiniLM: 512) and 8
  candidates per pass. That is 5 ms per candidate for MiniLM, 53 ms for the ModernBERT reranker
  and 102 ms for `bge-reranker-v2-m3`. On a CPU they are slower: in the retrieval run of
  November 2026 MiniLM took about 15 s per question on 2 vCPUs.
- **Jina's reranker** answered in 0.6 s (p50). The key's rate limit refused many requests, which
  waited 30 s and were sent again, so its p95 here (31 s) measures the limit and not the model.
  It read 3.58 million tokens for 321 questions, about 11,000 per search; the API does not report
  a price.
- **The judge** rated the 32 candidates in one call, each cut at 3,000 characters, with
  ExactDocs' judge instructions. 321 questions cost $0.60, 5.2 million tokens.
- **What the reranker reads.** With the article title and heading path in front of the chunk,
  the ModernBERT reranker scores 84.2% and 97.0% and MiniLM 75.9% and 94.0%: no measurable
  difference from the chunk alone.
- **Depth.** For the ModernBERT reranker, 10, 20, 32 and 50 candidates give recall@5 of 94.7%,
  96.2%, 97.0% and 96.2%; rank 1 does not move (83.5% to 82.7%).
- **On top of the query changes below** (`content-words` and `news-0.8`) the ModernBERT reranker
  scores the same (82.7%, 97.0%): once a reranker orders the candidates, the lexical fixes add
  nothing.
- **Not run.** `Qwen3-Reranker-0.6B` did not finish three questions in four minutes on this GPU.
  `jina-reranker-v2-base-multilingual` does not load with the installed transformers.
  `mxbai-rerank-v2` was not tried.
- **Served by Text Embeddings Inference**: `gte-reranker-modernbert-base` and
  `bge-reranker-v2-m3` were measured through it [below](#through-tei-on-a-gpu-744). MiniLM was not
  tried there. Qwen3's reranker is a causal language model and needs a converted checkpoint.
  `jina-reranker-v3` was measured through Jina's API only.

!!! note "A judge of the same family as the cases' authors"
    Agents wrote the golden cases, and the judge is a language model. Its 92.5% may be helped by
    agreeing with how the expected sections were chosen. The cross-encoders are not open to that.

**A weak-match signal.** No search signals that a version does not answer a question
([Recommended defaults](../defaults.md#known-weak-spots)). A reranker's best score separates the
answerable questions from the unanswerable ones far better than BM25's does. The area under the
ROC curve of the best score, on the tuning and held-out parts: BM25 0.81 and 0.84, MiniLM 0.80
and 0.86, `bge-reranker-v2-m3` 0.87 and 0.92, the ModernBERT reranker 0.93 and 0.92, the judge
1.00 and 0.99. At a threshold that keeps 90% of the answerable questions, BM25's score flags half
of the unanswerable ones, the ModernBERT reranker's 79% and the judge's all of them. #747 turned
this into `retrieval.weak_match`, with a threshold per reranker
([A weak best match after reranking](../../decisions/weak-match.md)).

### Through TEI on a GPU (#744)

The rows above reranked BM25's chunks outside the app, on a laptop. Here ExactDocs' own search
reranks through a `tei` profile, over the first 32 chunks of the BM25 shipped since #800, on the
held-out part as #746 left it: 341 cases, 313 of them answerable.

| Reranker | recall@1 | recall@5 | MRR | nDCG@10 | tokens to the answer | within 1,000 tokens | p50 / p95 per search |
|---|---|---|---|---|---|---|---|
| none (BM25 at `default`) | 77.6% | 93.9% | 0.845 | 0.813 | 1,406 | 44.4% | 53 / 70 ms |
| `Alibaba-NLP/gte-reranker-modernbert-base` | **87.9%** (+10.2, p < 0.001) | **97.1%** (+3.2, p < 0.001) | **0.917** | **0.877** | 1,310 | 48.6% (p 0.092) | 219 / 303 ms |
| `BAAI/bge-reranker-v2-m3` | **82.4%** (+4.8, p 0.048) | 94.9% (+1.0, p 0.42) | **0.881** | **0.841** | 1,719 | 39.9% (p 0.063) | 322 / 453 ms |

Bold: significantly better than no reranking. The times are whole searches.

| | |
|---|---|
| Report | `packages/exactdocs/evals/results/retrieval-tei-modernbert.json` and `retrieval-tei-bge.json` |
| Recorded | 23 December 2026 |
| Reranker | TEI 1.10.1 (image `121-1.10`) on the GPU of an NVIDIA GB10, in float16, 4 CPUs, `--max-batch-tokens 8192`, `--max-concurrent-requests 64`, one model at a time; models at commits `f7481e60` and `953dc6f6` |
| Search | ExactDocs on 4 Cortex-X925 cores of the same machine, so no network is in the times |
| Load | one search at a time, all 341 cases, after a warm-up pass over the same cases; other models stayed loaded on the GPU, which was idle (0% use, sampled once a second) until the reranked searches began |

- **The app reproduces the gain through TEI.** On the 133 answerable questions of the table above
  `gte-reranker-modernbert-base` scores 85.0% and 98.5% here, against 83.5% and 97.0% outside the
  app. BM25 improved in between, so its lead there is now +6.8 at rank 1 (p 0.076) and +4.5 in the
  first five (p 0.016).
- **`gte-reranker-modernbert-base` is better and faster than `bge-reranker-v2-m3`**: +5.4 points at
  rank 1 (27 gained, 10 lost, p 0.005), +2.2 in the first five (7 gained, none lost, p 0.008).
- **Every search was reranked**, none timed out, and the slowest took 0.4 s and 0.65 s. The warm-up
  pass gave every question the same rank, with a p50 of 214 and 323 ms.
- **No default changes.** 3.2 points of recall@5 is under the 5-point margin
  ([Recommended defaults](../defaults.md)).

The full tables are under [Through TEI, every table](#through-tei-every-table). Each run is:

```bash
EXACTDOCS_AI__PROVIDERS__TEI__KIND=tei \
EXACTDOCS_AI__PROVIDERS__TEI__BASE_URL=http://127.0.0.1:8080 \
just retrieval-bench --offline --configs bm25,bm25+ce --chunkings default --part held-out \
  --local-reranker tei:Alibaba-NLP/gte-reranker-modernbert-base
```

### An open decision model in Ollama (#1101)

[A decision model](../../search/reranking.md#decision-model-system-one-api) answers one yes/no
question per candidate with a probability. The first one measured is `nimble`, an open 9B model by
Bespoke Labs, as the judge of ExactDocs' own search. **It is not TypeSafe's Jev**, and these numbers
say nothing about how Jev ranks. The questions and the BM25 are those of #744 above; BM25 gave all
341 the same rank in both runs.

| Reranker | Candidates | recall@1 | recall@5 | MRR | nDCG@10 | tokens to the answer | within 1,000 tokens | p50 / p95 per search |
|---|---|---|---|---|---|---|---|---|
| none (BM25 at `default`) | - | 77.6% | 93.9% | 0.845 | 0.813 | 1,406 | 44.4% | 110 / 356 ms |
| `nimble`, Q8_0 | 24 | **88.5%** (+10.9, p < 0.001) | **96.5%** (+2.6, p 0.012) | **0.920** | **0.876** | 1,321 | 47.9% (p 0.19) | 7.2 / 9.8 s |
| `gte-reranker-modernbert-base` (#744) | 32 | **87.9%** (+10.2, p < 0.001) | **97.1%** (+3.2, p < 0.001) | **0.917** | **0.877** | 1,310 | 48.6% (p 0.092) | 219 / 303 ms |
| `bge-reranker-v2-m3` (#735) | 32 | **82.4%** (+4.8, p 0.048) | 94.9% (+1.0, p 0.42) | **0.881** | **0.841** | 1,719 | 39.9% (p 0.063) | 322 / 453 ms |

Bold: significantly better than no reranking. The times are whole searches. Without a reranker a
search returns BM25's order whatever the number of candidates, so the first row is the comparison at
24 and at 32.

| | |
|---|---|
| Report | `packages/exactdocs/evals/results/retrieval-system-one-nimble.json` |
| Recorded | 24 December 2026 |
| Model | `nimble` (9.0B parameters, Q8_0, Ollama ID `6aa3fde96874`) with `num_ctx` raised to 32,768, in Ollama 0.40.25 on the GPU of an NVIDIA GB10 |
| Search | ExactDocs on an Apple M1 Pro that did other work, with the GPU reached over a network. The network is in the times, and so is the laptop's load; the two TEI rows ran on the GPU's own machine |
| Load | one search at a time, all 341 cases, no warm-up pass; another model stayed loaded on the GPU, and its use was not recorded |
| Settings | `top_n` 24, chosen on the tuning part; `[ai.judge] timeout` 60 s |
| Cost | $0: no hosted API was called |

- **It ranks as well as `gte-reranker-modernbert-base`.** Against it, `nimble` gains 22 questions at
  rank 1 and loses 20 (+0.6 points, p 0.76), and in the first five it loses 2 and gains none (p 0.25).
  Against `bge-reranker-v2-m3` it is better at rank 1 (+6.1, p 0.008).
- **It is slower on the same GPU**: about 30 times `gte-reranker-modernbert-base` and 20 times
  `bge-reranker-v2-m3`. The model's server took 7.0 s (p50) of the 7.2 s, so the network and the
  laptop explain little of it.
- **One search of 341 kept BM25's order**: Ollama answered `Context size has been exceeded`. No call
  timed out at 60 s, and none was refused for its size. That search is in the results as it came
  back.
- **The default timeout of 10 s would have cut off 13 to 15 searches** (4%). 15 took longer than 10 s
  as a whole, and in 13 the call alone did. With BM25's order for those 15, `nimble` scores 87.9%,
  96.2% and an MRR of 0.914, each still significantly above BM25.
- **24 candidates** gave the best rank 1, MRR and nDCG@10 of the four depths tried on the tuning part
  (134 answerable questions), and no call failed there. At 32, 12 calls of 160 failed. The four differ
  by at most 5 questions in recall@5 and 2 at rank 1
  ([the table](../../search/reranking.md#with-ollama)).
- **ExactDocs refused these answers until #1101.** Ollama reports the prompt once per question, on
  average 249,000 input tokens per search here, and the 60,000 tokens one LLM step may use stopped
  every search tried at 32 candidates after the answer had arrived.
- **No default changes.** 2.6 points of recall@5 is under the 5-point margin
  ([Recommended defaults](../defaults.md)).

The full tables are under [Through Ollama, every table](#through-ollama-every-table). The run is:

```bash
EXACTDOCS_AI__PROVIDERS__OLLAMA__KIND=system-one \
EXACTDOCS_AI__PROVIDERS__OLLAMA__BASE_URL=http://127.0.0.1:11434 \
EXACTDOCS_AI__JUDGE__MODEL=ollama:nimble-32k \
EXACTDOCS_AI__JUDGE__TIMEOUT=60 \
EXACTDOCS_AI__RERANKER__TOP_N=24 \
just retrieval-bench --offline --allow-providers --configs bm25,bm25+judge --chunkings default \
  --part held-out
```

`nimble-32k` is `nimble` with the larger context, made from a Modelfile
([With Ollama](../../search/reranking.md#with-ollama)).

## How little a search can return (#734)

Today ten chunks are 3,435 tokens per question on the held-out part, and the answer is within
the first 1,000 for 41.3%. The target of #734 is a third: about 1,150 tokens.

| Search | Returned | tokens / question | recall@1 | recall@5 | MRR | nDCG@10 | within 1,000 tokens |
|---|---|---:|---|---|---|---|---|
| BM25 | 10 chunks (today) | 3,435 | 69.9% | 93.2% | 0.798 | 0.752 | 41.3% |
| BM25 | chunks scoring at least half the first one's score | 2,683 | 69.9% | 92.5% | 0.796 | *0.735* | 54.1% |
| BM25 | a budget of 3,000 tokens | 2,436 | 69.2% | 91.7% | 0.786 | *0.730* | 45.9% |
| BM25 | a budget of 2,000 tokens | 1,660 | 69.2% | 90.2% (p 0.062) | *0.782* | *0.711* | 55.6% |
| BM25 | 5 chunks | 1,626 | 69.2% | *89.5%* | *0.779* | *0.712* | 60.2% |
| BM25 | 3 chunks | 950 | 66.9% | *82.7%* | *0.743* | *0.661* | 70.7% |
| BM25 | 1 chunk | 305 | *54.9%* | *54.9%* | *0.549* | *0.466* | 54.1% |
| ModernBERT reranker | 10 chunks | 3,352 | **83.5%** | **97.0%** | **0.894** | **0.836** | 47.4% |
| ModernBERT reranker | 5 chunks | 1,662 | **82.7%** | 96.2% | **0.887** | **0.820** | **69.2%** |
| ModernBERT reranker | 3 chunks | 971 | **80.5%** | 92.5% | **0.863** | 0.788 | **75.2%** |
| ModernBERT reranker | 2 chunks | 651 | **79.7%** | 89.5% (p 0.11) | 0.846 | 0.753 | **79.0%** |
| ModernBERT reranker | 1 chunk | 322 | 75.9% | *75.9%* | 0.759 | *0.635* | **72.2%** |
| Jina reranker v3 | 3 chunks | 1,058 | **86.5%** | 96.2% | **0.910** | **0.822** | **78.2%** |
| Jina reranker v3 | 2 chunks | 683 | **85.7%** | 93.2% | **0.895** | 0.781 | **85.0%** |
| LLM judge | 3 chunks | 1,072 | **92.5%** | **97.7%** | **0.950** | **0.870** | **79.7%** |
| LLM judge | 2 chunks | 726 | **92.5%** | 96.2% | **0.944** | **0.858** | **88.7%** |
| LLM judge | 1 chunk | 405 | **90.2%** | 90.2% | **0.902** | 0.753 | **85.0%** |

Against BM25's ten chunks: **bold** significantly better, *italic* significantly worse.

- **Without a reranker there is no free cut.** Every way to return less than about 2,400 tokens
  loses recall@5 or MRR. The mildest are a cut at half the first score (2,683 tokens, 22% less)
  and a budget of 3,000 tokens (2,436, 29% less): recall@1, recall@5 and MRR are not
  significantly worse, nDCG@10 is, because the later parts of multi-page answers are dropped.
- **With a reranker a third is reached.** Three chunks after the ModernBERT reranker are 971
  tokens, 28% of today's. Rank 1 is 10.5 points above today's (p 0.020), MRR 0.065 above
  (p 0.021), recall@5 0.8 points below (p 0.69) and nDCG@10 above. Two chunks (651 tokens, 19%)
  still show no significant loss, with recall@5 3.8 points down (p 0.11). With Jina's reranker
  two chunks (683 tokens) keep recall@5 at today's 93.2%, and with the judge two chunks
  (726 tokens) are at or above today's ten on every metric.
- **The smallest size with no significant loss** on any quality metric is therefore 2 chunks,
  650 to 730 tokens, after any of the three strong rerankers. One chunk loses recall@5 with the
  cross-encoders. Three chunks shipped as the reranked default, for the margin; without a
  reranker `query-docs` takes the 3,000-token budget
  ([Smaller search results by default](../../decisions/result-size.md)).
- **Grouping by article is what hides the answer behind text** (#575). One chunk per result puts
  the answer within 1,000 tokens for 80.5% against 41.3%, and loses 15 points at rank 1 as scored
  per result. Ordering a group's text is not a retrieval variant; it is measured with the agent
  in #733.
- **Near-duplicate chunks** are 1.4% of the tokens returned (11 of 160 tuning questions hold
  one), and **boilerplate** lines (lone tags, MDX imports, link-only list items, badges, comments)
  are about 3%. Collapsing or stripping them would save some 150 tokens of 3,400. They were not
  made variants.
- **Smaller chunks** were measured by #494: `h6` holds the answer within 1,000 tokens for 46.4%
  against 43.1%, with MRR and nDCG@10 significantly worse in the run of November 2026. In the
  run of December they no longer are ([Retrieval results](index.md#what-it-shows)).

## The query and the index (#732)

| Variant | recall@1 | recall@5 | MRR | nDCG@10 | needs |
|---|---|---|---|---|---|
| BM25 at `default` | 69.9% | 93.2% | 0.798 | 0.752 | |
| the question's filler left out of the query (`content-words`) | 72.9% (+3.0, p 0.27) | 93.2% | 0.818 (p 0.26) | 0.761 | nothing |
| tokens without a leading dot or trailing full stop (`clean-tokens`) | 72.9% (+3.0, p 0.12) | 94.7% (p 0.25) | **0.819** (p 0.038) | 0.765 | a reindex |
| stemming (`stemmed`) | **75.9%** (+6.0, p 0.035) | 91.7% (-1.5, p 0.25) | **0.831** (p 0.040) | 0.766 | a reindex |
| all three | 75.9% (+6.0, p 0.078) | 95.5% (+2.3, p 0.22) | **0.841** (p 0.046) | 0.775 | a reindex |
| the identifiers column at 0.5 (`identifiers-0.5`) | 74.4% (+4.5, p 0.092) | 94.0% | **0.830** (p 0.033) | 0.772 | nothing |
| the heading at 10 times the text | 69.2% | 94.0% | 0.795 | 0.749 | nothing |
| blog posts and changelogs at 0.8 unless the question asks what changed (`news-0.8`) | 71.4% (+1.5, p 0.25) | 93.2% | 0.807 | 0.758 | nothing |
| `content-words` and `news-0.8` | 74.4% (+4.5, p 0.12) | 93.2% | 0.826 (p 0.12) | 0.768 | nothing |

- Every change but the heading weight moves rank 1 up by 1.5 to 6 points, and all the intervals
  include zero or come close. The two parts disagree on stemming: it lost 3.7 points of rank 1 on
  the tuning part and gains 6.0 here. That is what a difference within the noise looks like.
- The three changes that need no reindex (`content-words`, `identifiers-0.5`, `news-0.8`) are the
  cheap candidates. Together with a larger held-out part they could be confirmed; on 133
  questions they cannot.
- `content-words` also makes the search faster (p50 1 ms against 3 ms): fewer terms to match.

### Proximity, prefixes and identifier parts

What #743 left out, chosen on the tuning part and asked of the held-out part once:

| Variant | recall@1 | recall@5 | MRR | nDCG@10 | needs |
|---|---|---|---|---|---|
| BM25 at `default` | 69.9% | 93.2% | 0.798 | 0.752 | |
| the question's neighbouring words as phrases (`proximity-phrase`) | 69.2% | 91.0% (-2.3, p 0.12) | 0.779 | 0.733 | nothing |
| the same within 10 tokens at a quarter of the terms' weight (`proximity-near-10@0.25`) | 72.2% (+2.3, p 0.34) | 92.5% | 0.814 | 0.765 | nothing |
| prefix matches for identifiers (`prefix-identifiers`) | 73.7% (+3.8, p 0.18) | 93.2% | 0.818 | 0.755 | nothing |
| prefix matches for every word of 4 characters or more (`prefix-all`) | 74.4% (+4.5, p 0.12) | 93.2% | 0.824 (p 0.08) | 0.769 | nothing |
| identifiers split in every column (`split-tokens`) | 75.9% (+6.0, p 0.06) | 93.2% | **0.837** (p 0.03) | **0.778** (p 0.04) | a reindex |
| both, identifiers column at 0 (`prefix-all+split-tokens+identifiers-0`) | **79.0%** (+9.0, p 0.004) | 92.5% | **0.854** | **0.793** | a reindex |
| both, identifiers column at 0.1 (`prefix-all+split-tokens`) | **78.2%** (+8.3, p 0.012) | 93.2% | **0.852** | **0.792** | a reindex |
| the same, split columns beside the text as written (`prefix-all+split-beside`, **shipped**) | **78.2%** (+8.3, p 0.012) | 94.0% | **0.852** (p 0.004) | **0.792** (p 0.003) | done on start |
| prefixes and the identifiers column at 1 (`prefix-all+identifiers-1`) | **78.2%** (+8.3, p 0.012) | 92.5% | **0.847** | **0.782** | nothing |
| the shipped form without the identifiers column (`prefix-all+split-beside+identifiers-0`) | **78.2%** (+8.3, p 0.012) | 92.5% | **0.850** | **0.791** | a reindex |

- **Tuning.** The proximity boost lost rank 1 at full weight on the tuning part (a phrase -3.7
  points, `NEAR` 3 -3.0); of `NEAR` 3 and 10 at 1, 0.5 and 0.25 of the terms' weight, `NEAR` 10
  at 0.25 had the best MRR (0.797 against 0.793). Prefixes for every word had the best MRR of the
  prefix rules. Prefixes with split tokens and the identifiers column at 0 had the best MRR of the
  candidates (0.828 against 0.793) and were the one combination taken to the held-out part.
- **Held out.** That combination wins: 15 questions gained at rank 1, 3 lost, nothing
  significantly worse. The seven variants from `proximity-phrase` to that combination were
  asked of the held-out part together; p 0.004 also passes a Bonferroni bound of 0.007 for seven tests. Splitting identifiers is what moves it; prefixes add about 2 points.
- **What ships.** The index cannot hold only split tokens: snippets are cut from the text, and a
  quoted phrase must match words next to each other. So the split heading, path and text sit
  beside them, the ones as written weighted 0, and the identifiers column keeps its 0.1, which
  leaves the weight PostgreSQL derives from it alone. On the tuning part that form gives recall@5
  94.8% (+5.2, 7 gained, none lost, p 0.008) and nDCG@10 0.804 (p 0.004). Within 2,000 and 4,000
  tokens it is 2.3 and 1.5 points lower held out, neither significant. These two forms were
  measured after the held-out run, so their p 0.012 is a check on a known winner, not a test
  chosen in advance; they differ from it by one question at rank 1.
- **The identifiers column stays.** The split columns hold its words too, so the shipped form was
  also measured with that column at 0, to drop it in the same rebuild. Against the shipped form
  it lost a little on both parts and gained nothing: on the tuning part recall@1 73.1% against
  73.9% (p 0.5) and MRR 0.827 against 0.831; held out, rank 1 level, recall@5 92.5% against
  94.0% (p 0.25) and MRR 0.850 against 0.852.
- **Without a reindex** the identifiers column at 1 with prefixes reaches the same rank 1, but
  recall within 4,000 tokens falls 4.5 points (p 0.09) and within 1,000 tokens on the tuning part
  4.5. Putting only what the text lacks into that column (a word's clean form and its parts) was
  worse on the tuning part at every weight from 0.1 to 2: recall within 1,000 tokens 6.7 points
  lower at 1 (p 0.03). Neither was adopted.
- **With hybrid search** (bge-small, convex fusion) the new BM25 half puts the answer first for
  82.0% against 79.0% (+3.0, p 0.12), MRR +0.025 (p 0.03), nDCG@10 +0.019 (p 0.04), head to head in a
  side run. Under
  `gte-reranker-modernbert-base` nothing changes, but its scores were recorded for the old
  candidates only.

### On the larger held-out part (#746)

#743's cheap changes moved rank 1 by 1.5 to 6 points on 133 questions, and none could be decided.
#746 added 180 questions written after the split from the pinned docs, which nobody tuned on or
read the failures of, and held them all out: the part now has 313 answerable questions and can
detect a gain of 5 points when 10% of the cases change
([Golden set](../golden-set.md#tuning-and-held-out-parts)). Every lexical variant above was asked of
it once, with the settings it had. Each of #743's changes was also put on top of the search
ExactDocs ships since #732 (`prefix-all+split-beside`), the question that decides whether to ship
it; those five combinations were run on the tuning part first, where none moved rank 1 by more
than 2.2 points (`news-0.8`, p 0.12).

| Variant | rank 1 against BM25 | on top of the shipped search: rank 1 | recall@5 | Decision |
|---|---|---|---|---|
| the shipped search (`prefix-all+split-beside`) | **+9.3** (77.6%, p < 0.001) | 77.6% | 93.6% | stays |
| the question's filler left out (`content-words`) | +2.6 (p 0.078) | -0.6 (p 0.55) | -0.3 (p 0.73) | not shipped |
| tokens without a leading dot (`clean-tokens`) | **+2.9** (p 0.031) | not run: the split columns already hold the clean words; alone it is 6.4 points below the shipped search | | not shipped |
| stemming (`stemmed`) | **+4.8** (p 0.009) | +0.0 (15 gained, 15 lost) | -1.0 (p 0.50) | not shipped |
| the identifiers column at 0.5 (`identifiers-0.5`) | **+4.5** (p 0.008) | -1.0 (p 0.22) | -0.6 (p 0.38) | not shipped |
| blog posts and changelogs at 0.8 (`news-0.8`) | +1.3 (p 0.063) | +0.0 (2 gained, 2 lost) | +0.0 | not shipped |
| `content-words` and `news-0.8` | **+3.5** (p 0.023) | -0.3 (p 0.79) | -0.6 (p 0.51) | not shipped |
| neighbouring words within 10 tokens (`proximity-near-10@0.25`) | +1.3 (p 0.33) | not run | | ruled out |
| the heading at 10 times the text (`heading-10`) | -0.6 (p 0.25) | not run | | ruled out |

Bold: significant at 5% (McNemar, mid-p), on the 313 answerable held-out questions.

- **The larger part decides what 133 questions could not.** Against plain BM25, stemming
  (+4.8), the heavier identifiers column (+4.5) and clean tokens (+2.9) are now significant at
  rank 1, as the two filler-free combinations are. None moves recall@5 by more than 1.3 points.
- **On top of what ships, none of them adds anything.** The shipped search splits identifiers in
  every column and matches prefixes, which already holds what these changes reach: the largest
  change at rank 1 is 1.0 point, and stemming gains 15 questions and loses 15. None comes near
  the 5-point margin of recall@5 a change to a default needs
  ([Recommended defaults](../defaults.md)), so nothing changes in what ExactDocs ships.
- **The shipped search holds on the new questions.** On the 180 questions nobody read, it puts
  the answer first for 77.2% against BM25's 67.2% (+10.0, 22 gained, 4 lost, p < 0.001), and in
  the first five for 93.3% against 88.9% (+4.4, p 0.004). On the 133 of #737 it is +8.3 and +0.8,
  as measured before: #732's gain was not a fit to the questions it was chosen on.
- **The new questions are harder for keyword search.** BM25 at `default` answers 67.2% of them
  first and 88.9% in the first five, against 69.9% and 93.2% of the 133 older ones; their words
  overlap their sections less ([Golden set](../golden-set.md#the-cases-added-after-the-split)).

The tables are under [The larger held-out part, every table](#the-larger-held-out-part-every-table),
from `results/retrieval-variants-lexical.json`:

```bash
just retrieval-variants --offline --part held-out --against prefix-all+split-beside \
  --only 'bm25,content-words*,clean-tokens,stemmed,identifiers-0.5,heading-10,proximity-*,prefix-*,split-*,news-0.8'
```

## Hybrid search and fusion

Dense scores came from `BAAI/bge-small-en-v1.5` run by sentence-transformers on the same GPU,
over the text ExactDocs embeds (title, heading path, chunk), with a 512-token window. Embedding
the 10,958 distinct chunks took 52 s there. It is not ExactDocs' own fastembed pipeline, so its
numbers stand beside the recorded hybrid results, not in their place.

| Variant | recall@1 | recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|
| BM25 at `default` | 69.9% | 93.2% | 0.798 | 0.752 |
| dense alone, no query prefix | 70.7% | 88.7% | 0.786 | 0.718 |
| dense alone, with the query prefix | 77.4% (p 0.099) | 90.2% | 0.830 | 0.753 |
| hybrid, RRF with k 60 (as ExactDocs fuses), no prefix | 75.9% (+6.0, p 0.064) | 92.5% | 0.830 | 0.767 |
| hybrid, RRF with k 60, with the prefix | 75.9% (p 0.064) | 93.2% | 0.834 (p 0.058) | 0.774 |
| hybrid, RRF with k 20 | 75.9% | 92.5% | 0.830 | 0.770 |
| hybrid, convex combination at 0.5, no prefix | **76.7%** (+6.8, p 0.041) | 94.7% | **0.843** | 0.786 |
| hybrid, convex combination at 0.5, with the prefix | **79.0%** (+9.0, p 0.007) | 94.0% | **0.851** | **0.789** |

- **The query prefix.** The model card of bge-small asks for `Represent this sentence for
  searching relevant passages: ` in front of a query. ExactDocs' local embedder calls fastembed's
  `query_embed`, which adds no prefix for this model. Alone the prefix lifts dense search by 6.7
  points at rank 1 (p 0.099 against BM25); fused by RRF it changes little.
- **Fusion.** A convex combination of the two halves' scores, each scaled to 0..1, at an even
  weight, beats RRF on both parts (tuning: 79.1% against 76.9% at rank 1 without the prefix; held
  out: 76.7% against 75.9%). The weight was chosen on the tuning part among 0.3, 0.5 and 0.7.
- With both, hybrid search on the smallest model reaches 79.0% at rank 1, level with
  `bge-reranker-v2-m3` over BM25 at a few milliseconds per search.
- **In the app (#745).** ExactDocs' own hybrid search (fastembed on the CPU, SQLite and
  sqlite-vec) gave the same rank-1 numbers on these questions: 75.9% with RRF, 77.4% convex
  without the instruction, 79.0% convex with it. Convex against RRF, both with the instruction:
  +3.0 points (p 0.18), nDCG@10 +0.015 (p 0.14). ExactDocs now fuses by the convex combination
  and puts the instruction in front of a query
  ([Hybrid fusion and the query instruction](../../decisions/hybrid-fusion.md)).
- **Newer embedding models** are measured in the next section.
- **A code-trained model did not fit in an hour here.** The one fastembed 0.9.1 offers,
  `jinaai/jina-embeddings-v2-base-code` (768 dimensions, 8,192-token window), took 521 ms per
  chunk against bge-small's 94 ms on the same 74 chunks of Zod's API page, on this Mac's CPU
  shared with other jobs. The held-out part's versions hold 10,925 distinct chunks: in 51
  minutes the 10,880 shortest were embedded (282 ms each on average), and the 45 longest had
  not finished 19 minutes later, so the run was stopped at 70 minutes. It was not measured.

## Fusion depth and newer embedding models

Both questions are asked of hybrid search as ExactDocs runs it since #782: the BM25 half since
#732 (`prefix: all`, `tokens: beside`), convex fusion at 0.5, and the prefixes each model card
asks for. The dense scores come from fastembed 0.9.1 on this Mac's CPU over the heading path and
text of the 7,659 distinct chunks of the corpus, with a 512-token window. They were written
before `run_dense_scores.py` went through ExactDocs' own local embedder; embedding two cases per
model again through it gives the recorded scores to within 0.00005 (bge-small) and 0.000001
(arctic-embed, nomic-embed), with the same order apart from a tie at the sixth decimal. The stored chunks hold no article title, so the
title ExactDocs also puts in front is missing: bge-small's hybrid row here (`hybrid:bge-small-cpu`,
80.5% at rank 1) sits 1.5 points below the GPU row above, which embedded the title (82.0%). In
the tables below each row is tested head to head against `hybrid:bge-small-cpu` on the same
questions (McNemar mid-p, a permutation test for MRR):

```bash
just retrieval-variants --offline --part held-out --against hybrid:bge-small-cpu \
  --only 'hybrid:bge-small-cpu*,hybrid:arctic*,hybrid:nomic*,dense:*-cpu,dense:arctic*,dense:nomic*' \
  --scores packages/exactdocs/evals/results/variant-scores
```

The tables under [Every table](#every-table) test the same rows against BM25 at `default`.

### How many candidates each half hands to the fusion

Each half hands its best `depth` chunks to the fusion (`RRF_DEPTH`, 50 as shipped); both halves
take the same depth.

| Depth | Tuning: recall@1 | Held out: recall@1 | recall@5 | MRR |
|---|---|---|---|---|
| 10 | 83.6% (+3.7, p 0.031) | 77.4% [69.9, 84.2] (-3.0, p 0.12) | 93.2% [88.7, 97.0] (-1.5, p 0.25) | 0.844 [0.789, 0.893] (**-0.025**, p 0.017) |
| 20 | 83.6% (+3.7, p 0.031) | 79.7% [72.9, 86.5] (-0.8, p 0.62) | 94.0% [89.5, 97.7] (-0.8, p 0.5) | 0.858 [0.805, 0.905] (-0.011, p 0.18) |
| 30 | 82.8% (+3.0, p 0.062) | 80.5% [73.7, 86.5] (+0.0) | 94.7% [91.0, 98.5] (+0.0) | 0.865 [0.812, 0.910] (-0.004, p 0.56) |
| **50, as shipped** | 79.8% | 80.5% [73.7, 86.5] | 94.7% [91.0, 98.5] | 0.869 [0.818, 0.914] |
| 75 | 81.3% (+1.5, p 0.25) | 80.5% [73.7, 86.5] (+0.0) | 94.7% [91.0, 98.5] (+0.0) | 0.870 [0.820, 0.915] (+0.001, p 1) |
| 100 | 81.3% (+1.5, p 0.25) | 80.5% [73.7, 86.5] (+0.0) | 95.5% [91.7, 98.5] (+0.8, p 0.5) | 0.869 [0.819, 0.914] (+0.000, p 1) |
| 200 | 82.1% (+2.2, p 0.12) | 80.5% [73.7, 86.5] (+0.0) | 95.5% [91.7, 98.5] (+0.8, p 0.5) | 0.869 [0.819, 0.914] (+0.000, p 1) |

- **50 stays.** On the tuning part every other depth looked better, 10 and 20 by 3.7 points at
  rank 1 (p 0.031). On the held-out part 10 loses 3.0 points at rank 1 and 0.025 of MRR
  (p 0.017). From 30 to 200, at most one question gains the right first result and one loses
  it.
- The depth matters to convex fusion beyond which chunks take part: each half is scaled to 0..1
  over the chunks it hands over, so with 10 the tenth BM25 score becomes 0. Past 30 the lowest
  scores barely move, and the order barely does either.

### Newer small embedding models

Each model runs with the prefixes its model card gives (read from the cards on the Hugging Face
Hub): bge-small and arctic-embed put `Represent this sentence for searching relevant passages: `
in front of a query and nothing in front of a passage; nomic-embed puts `search_query: ` and
`search_document: `. Each model's fusion weight is the one among 0.3, 0.5 and 0.7 with the best
recall@1 on the tuning part (arctic-embed-xs: 77.6%, 75.4% and 70.9%; arctic-embed-s: 78.4%,
79.1%, 76.1%; nomic-embed: 79.1%, 82.8%, 78.4%).

| Model | Size | Weight | Tuning: recall@1 | Held out: recall@1 | recall@5 | MRR | CPU per chunk, per query |
|---|---|---|---|---|---|---|---|
| `BAAI/bge-small-en-v1.5` (shipped) | 33M, 384 dims | 0.5 | 79.8% | 80.5% [73.7, 86.5] | 94.7% [91.0, 98.5] | 0.869 [0.818, 0.914] | 42 ms, 6 ms |
| `snowflake/snowflake-arctic-embed-xs` | 22M, 384 dims | 0.3 | 77.6% (-2.2, p 0.5) | 81.2% [74.4, 87.2] (+0.8, p 0.73) | 94.7% [91.0, 98.5] (+0.0) | 0.869 [0.818, 0.914] (+0.000, p 1) | 20 ms, 3 ms |
| `snowflake/snowflake-arctic-embed-s` | 33M, 384 dims | 0.5 | 79.1% (-0.8, p 0.82) | 75.9% [68.4, 82.7] (-4.5, p 0.12) | 91.7% [87.2, 96.2] (-3.0, p 0.062) | 0.831 [0.775, 0.883] (**-0.038**, p 0.026) | 40 ms, 6 ms |
| `nomic-ai/nomic-embed-text-v1.5` | 137M, 768 dims | 0.5 | 82.8% (+3.0, p 0.27) | 77.4% [69.9, 84.2] (-3.0, p 0.27) | 94.0% [89.5, 97.7] (-0.8, p 0.62) | 0.844 [0.790, 0.894] (-0.025, p 0.095) | 170 ms, 21 ms |

Dense search alone, on the held-out part: bge-small 71.4% at rank 1 and 90.2% in the first
five, arctic-embed-xs 69.9% and 85.0%, arctic-embed-s 69.9% and 82.7%, nomic-embed 72.2% and
88.7%. Each is 8.3 to 10.5 points below bge-small's hybrid search at rank 1 (p 0.023 or less).

- **No model beats bge-small.** arctic-embed-xs ties it at less than half the CPU time per chunk,
  0.8 points above at rank 1 (p 0.73). arctic-embed-s and nomic-embed are 3 to 4.5 points below at
  rank 1 on the held-out part, and arctic-embed-s loses MRR significantly (-0.038, p 0.026).
  Nomic had looked 3 points better on the tuning part, which did not hold.
- **arctic-embed-xs** would make indexing about twice as fast on a CPU with no loss measured
  here, but a tie on 133 questions is no reason to change the default model and re-embed every
  library.
- **nomic-embed** costs four times bge-small's CPU time per chunk and needs a passage prefix, so
  every chunk would have to be embedded again. It was run with a 512-token window, the same as the
  others: its own 8,192-token window was estimated at 50 minutes for the corpus on this shared
  CPU (392 ms per chunk on a sample of 202), against 22 minutes at 512.
- No variant wins on the held-out part, so no default changes and no follow-up issue is filed.

## Ruled out, with the reason

| Candidate | Why |
|---|---|
| a rule that ranks blog posts, changelogs and migration pages lower outright | the `version-change` answers live there: removing them cost 12.7 points of recall@5 on the tuning part; the soft prior above is the form that survives |
| near-duplicate collapse | no failure comes from it, and it would save 1.4% of the tokens |
| other heading and path weights | no change on either part |
| a prior for chunks with a code block | a 10% bonus gave +1.5 points of rank 1 on the tuning part and +0.8 held out, with recall@5 1.5 down there (a side run, not in the report) |
| small to big, a neighbouring chunk | measured by #494 and #656: about four times the context for 4.5 points at rank 1, and a loss within every token budget |
| a proximity or phrase boost for the question's neighbouring words | at full weight it lost rank 1 on the tuning part; at its best setting +2.3 points held out (p 0.34), above |
| query expansion from the first results (RM3) | not run: the vocabulary misses are 10 questions, and hybrid search and the rerankers reach them |
| LLM-written chunk context, synthetic questions | not run: heading chunks keep their context, and the heading-path prefix was flat in #575 and here |
| late interaction, learned sparse retrieval | not run |
| `Qwen/Qwen3-Embedding-0.6B`, the smallest Qwen3 embedder | not run: on this CPU at a 512-token window it took 592 ms per chunk on a sample of 202 chunks spread over the lengths (566 ms for the int8 `-Q` build), which puts the corpus at about 75 minutes, past the hour a run may take here; its own window is 32,768 tokens |
| `google/embeddinggemma-300m` | not run: its weights are gated on the Hub behind a licence each user accepts with a Hugging Face account, which would make setting up ExactDocs harder |

## Every table

<!-- bench:retrieval-variants -->
#### Every configuration

| configuration | chunking | budget | status | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 | wrong version | unanswerable clean / no answer | answerable empty | p50 ms | p95 ms | tokens/q | USD/1000q | index s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | none | ran | 69.9% [61.7, 77.4] | 93.2% [88.7, 97.0] | 95.5% [91.7, 98.5] | 0.798 [0.740, 0.851] | 0.752 [0.702, 0.800] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 6.2 | 0 | 0.0000 | - |
| `content-words` | `default` | none | ran | 72.9% [65.4, 80.5] | 93.2% [88.7, 97.0] | 94.0% [89.5, 97.7] | 0.818 [0.762, 0.869] | 0.761 [0.711, 0.809] | 0 | 100.0% / 0.0% | 0.0% | 1.6 | 2.8 | 0 | 0.0000 | - |
| `clean-tokens` | `default` | none | ran | 72.9% [65.4, 80.5] | 94.7% [91.0, 98.5] | 97.0% [94.0, 99.2] | 0.819 [0.764, 0.869] | 0.765 [0.715, 0.811] | 0 | 100.0% / 0.0% | 0.0% | 3.6 | 6.3 | 0 | 0.0000 | - |
| `stemmed` | `default` | none | ran | 75.9% [68.4, 82.7] | 91.7% [86.5, 96.2] | 94.0% [89.5, 97.7] | 0.831 [0.775, 0.883] | 0.766 [0.715, 0.814] | 0 | 100.0% / 0.0% | 0.0% | 3.8 | 6.9 | 0 | 0.0000 | - |
| `content-words+clean-tokens` | `default` | none | ran | 73.7% [66.2, 81.2] | 94.0% [89.5, 97.7] | 94.7% [91.0, 98.5] | 0.820 [0.765, 0.872] | 0.763 [0.711, 0.811] | 0 | 100.0% / 0.0% | 0.0% | 1.6 | 2.8 | 0 | 0.0000 | - |
| `content-words+clean-tokens+stemmed` | `default` | none | ran | 75.9% [68.4, 82.7] | 95.5% [91.7, 98.5] | 96.2% [92.5, 99.2] | 0.841 [0.788, 0.890] | 0.775 [0.727, 0.820] | 0 | 100.0% / 0.0% | 0.0% | 1.9 | 3.3 | 0 | 0.0000 | - |
| `identifiers-0.5` | `default` | none | ran | 74.4% [66.9, 82.0] | 94.0% [89.5, 97.7] | 95.5% [91.7, 98.5] | 0.830 [0.776, 0.880] | 0.772 [0.722, 0.819] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 6.0 | 0 | 0.0000 | - |
| `content-words+identifiers-0.5` | `default` | none | ran | 73.7% [66.2, 81.2] | 93.2% [88.7, 97.0] | 95.5% [91.7, 98.5] | 0.829 [0.776, 0.878] | 0.774 [0.724, 0.820] | 0 | 100.0% / 0.0% | 0.0% | 1.6 | 2.8 | 0 | 0.0000 | - |
| `heading-10` | `default` | none | ran | 69.2% [60.9, 76.7] | 94.0% [89.5, 97.7] | 95.5% [91.7, 98.5] | 0.795 [0.737, 0.847] | 0.749 [0.698, 0.796] | 0 | 100.0% / 0.0% | 0.0% | 3.6 | 6.4 | 0 | 0.0000 | - |
| `proximity-phrase` | `default` | none | ran | 69.2% [60.9, 76.7] | 91.0% [85.7, 95.5] | 93.2% [88.7, 97.0] | 0.779 [0.719, 0.836] | 0.733 [0.680, 0.785] | 0 | 100.0% / 0.0% | 0.0% | 4.5 | 7.1 | 0 | 0.0000 | - |
| `proximity-near-10@0.25` | `default` | none | ran | 72.2% [64.7, 79.7] | 92.5% [88.0, 97.0] | 95.5% [91.7, 98.5] | 0.814 [0.759, 0.866] | 0.765 [0.715, 0.812] | 0 | 100.0% / 0.0% | 0.0% | 5.0 | 8.0 | 0 | 0.0000 | - |
| `prefix-identifiers` | `default` | none | ran | 73.7% [66.2, 81.2] | 93.2% [88.7, 97.0] | 94.7% [91.0, 98.5] | 0.818 [0.761, 0.870] | 0.755 [0.704, 0.804] | 0 | 100.0% / 0.0% | 0.0% | 3.7 | 6.4 | 0 | 0.0000 | - |
| `prefix-all` | `default` | none | ran | 74.4% [66.9, 81.2] | 93.2% [88.7, 97.0] | 94.7% [91.0, 97.7] | 0.824 [0.769, 0.875] | 0.769 [0.718, 0.816] | 0 | 100.0% / 0.0% | 0.0% | 6.5 | 11.5 | 0 | 0.0000 | - |
| `split-tokens` | `default` | none | ran | 75.9% [68.4, 82.7] | 93.2% [88.7, 97.0] | 94.7% [91.0, 97.7] | 0.837 [0.783, 0.887] | 0.778 [0.727, 0.826] | 0 | 100.0% / 0.0% | 0.0% | 3.6 | 6.2 | 0 | 0.0000 | - |
| `split-tokens+identifiers-0` | `default` | none | ran | 75.9% [68.4, 82.7] | 92.5% [88.0, 97.0] | 94.7% [91.0, 97.7] | 0.835 [0.779, 0.885] | 0.775 [0.723, 0.823] | 0 | 100.0% / 0.0% | 0.0% | 3.6 | 6.4 | 0 | 0.0000 | - |
| `prefix-all+split-tokens+identifiers-0` | `default` | none | ran | 79.0% [71.4, 85.7] | 92.5% [88.0, 97.0] | 95.5% [91.7, 98.5] | 0.854 [0.801, 0.902] | 0.793 [0.743, 0.839] | 0 | 100.0% / 0.0% | 0.0% | 5.8 | 10.3 | 0 | 0.0000 | - |
| `prefix-all+split-tokens` | `default` | none | ran | 78.2% [70.7, 85.0] | 93.2% [88.7, 97.0] | 95.5% [91.7, 98.5] | 0.852 [0.799, 0.900] | 0.792 [0.741, 0.837] | 0 | 100.0% / 0.0% | 0.0% | 5.9 | 10.5 | 0 | 0.0000 | - |
| `prefix-all+split-beside` | `default` | none | ran | 78.2% [70.7, 85.0] | 94.0% [89.5, 97.7] | 95.5% [91.7, 98.5] | 0.852 [0.799, 0.900] | 0.792 [0.742, 0.837] | 0 | 100.0% / 0.0% | 0.0% | 6.2 | 11.7 | 0 | 0.0000 | - |
| `prefix-all+split-beside+identifiers-0` | `default` | none | ran | 78.2% [70.7, 85.0] | 92.5% [88.0, 97.0] | 95.5% [91.7, 98.5] | 0.850 [0.797, 0.899] | 0.791 [0.740, 0.836] | 0 | 100.0% / 0.0% | 0.0% | 6.1 | 11.5 | 0 | 0.0000 | - |
| `prefix-all+identifiers-1` | `default` | none | ran | 78.2% [70.7, 85.0] | 92.5% [88.0, 96.2] | 94.0% [89.5, 97.7] | 0.847 [0.792, 0.896] | 0.782 [0.731, 0.830] | 0 | 100.0% / 0.0% | 0.0% | 6.2 | 11.1 | 0 | 0.0000 | - |
| `news-0.8` | `default` | none | ran | 71.4% [63.2, 79.0] | 93.2% [88.7, 97.0] | 95.5% [91.7, 98.5] | 0.807 [0.750, 0.858] | 0.758 [0.708, 0.806] | 0 | 100.0% / 0.0% | 0.0% | 3.6 | 6.3 | 0 | 0.0000 | - |
| `content-words+news-0.8` | `default` | none | ran | 74.4% [66.9, 81.2] | 93.2% [88.7, 97.0] | 94.0% [89.5, 97.7] | 0.826 [0.772, 0.877] | 0.768 [0.718, 0.816] | 0 | 100.0% / 0.0% | 0.0% | 1.6 | 2.7 | 0 | 0.0000 | - |
| `rerank:minilm-l6` | `default` | local | ran | 76.7% [69.2, 83.5] | 94.0% [89.5, 97.7] | 95.5% [91.7, 98.5] | 0.841 [0.788, 0.891] | 0.770 [0.721, 0.818] | 0 | 100.0% / 0.0% | 0.0% | 164.2 | 177.1 | 0 | 0.0000 | - |
| `rerank:minilm-l6+heading` | `default` | local | ran | 75.9% [68.4, 82.7] | 94.0% [89.5, 97.7] | 95.5% [91.7, 98.5] | 0.837 [0.782, 0.887] | 0.774 [0.724, 0.821] | 0 | 100.0% / 0.0% | 0.0% | 159.8 | 174.9 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base` | `default` | local | ran | 83.5% [76.7, 89.5] | 97.0% [94.0, 99.2] | 97.7% [94.7, 100.0] | 0.894 [0.849, 0.934] | 0.836 [0.793, 0.876] | 0 | 100.0% / 0.0% | 0.0% | 1677.6 | 2216.8 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base+heading` | `default` | local | ran | 84.2% [77.4, 90.2] | 97.0% [94.0, 99.2] | 97.7% [94.7, 100.0] | 0.894 [0.849, 0.935] | 0.837 [0.792, 0.878] | 0 | 100.0% / 0.0% | 0.0% | 1617.5 | 2119.0 | 0 | 0.0000 | - |
| `rerank:bge-reranker-v2-m3` | `default` | local | ran | 79.7% [72.9, 86.5] | 95.5% [91.7, 98.5] | 97.0% [94.0, 99.2] | 0.871 [0.823, 0.915] | 0.812 [0.766, 0.856] | 0 | 100.0% / 0.0% | 0.0% | 3272.2 | 4362.5 | 0 | 0.0000 | - |
| `rerank:jina-reranker-v3` | `default` | local | ran | 87.2% [81.2, 92.5] | 97.7% [94.7, 100.0] | 97.7% [94.7, 100.0] | 0.919 [0.880, 0.955] | 0.852 [0.810, 0.890] | 0 | 100.0% / 0.0% | 0.0% | 605.6 | 31110.1 | 0 | 0.0000 | - |
| `rerank:judge-haiku-5.5` | `default` | local | ran | 92.5% [88.0, 96.2] | 97.7% [94.7, 100.0] | 97.7% [94.7, 100.0] | 0.950 [0.916, 0.977] | 0.878 [0.837, 0.913] | 0 | 100.0% / 0.0% | 0.0% | 2908.5 | 3918.1 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base@10` | `default` | local | ran | 83.5% [76.7, 89.5] | 94.7% [90.2, 98.5] | 95.5% [91.7, 98.5] | 0.887 [0.838, 0.931] | 0.812 [0.765, 0.856] | 0 | 100.0% / 0.0% | 0.0% | 1677.4 | 2217.0 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base@20` | `default` | local | ran | 83.5% [76.7, 89.5] | 96.2% [92.5, 99.2] | 96.2% [92.5, 99.2] | 0.890 [0.843, 0.932] | 0.829 [0.783, 0.871] | 0 | 100.0% / 0.0% | 0.0% | 1677.4 | 2216.9 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base@50` | `default` | local | ran | 82.7% [75.9, 88.7] | 96.2% [92.5, 99.2] | 97.0% [94.0, 99.2] | 0.888 [0.842, 0.929] | 0.833 [0.788, 0.875] | 0 | 100.0% / 0.0% | 0.0% | 1677.7 | 2216.8 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base+content-words+news-0.8` | `default` | local | ran | 82.7% [75.9, 88.7] | 97.0% [94.0, 99.2] | 97.0% [94.0, 99.2] | 0.889 [0.843, 0.930] | 0.834 [0.788, 0.875] | 0 | 100.0% / 0.0% | 0.0% | 1675.3 | 2215.6 | 0 | 0.0000 | - |
| `hybrid:bge-small` | `default` | local | ran | 75.9% [68.4, 82.7] | 92.5% [88.0, 97.0] | 92.5% [88.0, 97.0] | 0.830 [0.774, 0.882] | 0.767 [0.715, 0.815] | 0 | 100.0% / 0.0% | 0.0% | 4.3 | 7.1 | 0 | 0.0000 | - |
| `hybrid:bge-small+query-prefix` | `default` | local | ran | 75.9% [68.4, 82.7] | 93.2% [88.7, 97.0] | 93.2% [88.7, 97.0] | 0.834 [0.778, 0.884] | 0.774 [0.723, 0.821] | 0 | 100.0% / 0.0% | 0.0% | 4.3 | 7.2 | 0 | 0.0000 | - |
| `hybrid:bge-small/rrf-20` | `default` | local | ran | 75.9% [68.4, 82.7] | 92.5% [88.0, 97.0] | 93.2% [88.7, 97.0] | 0.830 [0.774, 0.882] | 0.770 [0.717, 0.817] | 0 | 100.0% / 0.0% | 0.0% | 4.4 | 7.3 | 0 | 0.0000 | - |
| `hybrid:bge-small/convex-0.5` | `default` | local | ran | 76.7% [69.2, 83.5] | 94.7% [91.0, 98.5] | 94.7% [91.0, 98.5] | 0.843 [0.790, 0.892] | 0.786 [0.735, 0.832] | 0 | 100.0% / 0.0% | 0.0% | 4.3 | 7.0 | 0 | 0.0000 | - |
| `hybrid:bge-small+query-prefix/convex-0.5` | `default` | local | ran | 79.0% [72.2, 85.7] | 94.0% [89.5, 97.7] | 94.7% [91.0, 98.5] | 0.851 [0.797, 0.900] | 0.789 [0.740, 0.835] | 0 | 100.0% / 0.0% | 0.0% | 4.2 | 7.2 | 0 | 0.0000 | - |
| `dense:bge-small` | `default` | local | ran | 70.7% [63.2, 78.2] | 88.7% [83.5, 94.0] | 89.5% [84.2, 94.0] | 0.786 [0.725, 0.844] | 0.718 [0.660, 0.773] | 0 | 100.0% / 0.0% | 0.0% | 4.2 | 7.0 | 0 | 0.0000 | - |
| `dense:bge-small+query-prefix` | `default` | local | ran | 77.4% [69.9, 84.2] | 90.2% [85.0, 94.7] | 91.0% [85.7, 95.5] | 0.830 [0.772, 0.884] | 0.753 [0.696, 0.806] | 0 | 100.0% / 0.0% | 0.0% | 4.2 | 7.1 | 0 | 0.0000 | - |
| `prefix-all+split-beside/hybrid:bge-small+query-prefix/convex-0.5` | `default` | local | ran | 82.0% [75.2, 88.0] | 95.5% [91.7, 98.5] | 95.5% [91.7, 98.5] | 0.876 [0.826, 0.920] | 0.809 [0.761, 0.852] | 0 | 100.0% / 0.0% | 0.0% | 7.0 | 12.6 | 0 | 0.0000 | - |
| `prefix-all+split-beside/rerank:gte-modernbert-base` | `default` | local | ran | 83.5% [76.7, 89.5] | 97.7% [94.7, 100.0] | 97.7% [94.7, 100.0] | 0.894 [0.850, 0.934] | 0.836 [0.792, 0.876] | 0 | 100.0% / 0.0% | 0.0% | 1680.1 | 2219.8 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu/depth-10` | `default` | local | ran | 77.4% [69.9, 84.2] | 93.2% [88.7, 97.0] | 94.0% [89.5, 97.7] | 0.844 [0.789, 0.893] | 0.776 [0.726, 0.822] | 0 | 100.0% / 0.0% | 0.0% | 6.9 | 12.4 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu/depth-20` | `default` | local | ran | 79.7% [72.9, 86.5] | 94.0% [89.5, 97.7] | 94.7% [91.0, 98.5] | 0.858 [0.805, 0.905] | 0.792 [0.743, 0.837] | 0 | 100.0% / 0.0% | 0.0% | 6.9 | 12.5 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu/depth-30` | `default` | local | ran | 80.5% [73.7, 86.5] | 94.7% [91.0, 98.5] | 94.7% [91.0, 98.5] | 0.865 [0.812, 0.910] | 0.797 [0.748, 0.841] | 0 | 100.0% / 0.0% | 0.0% | 6.9 | 12.4 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu` | `default` | local | ran | 80.5% [73.7, 86.5] | 94.7% [91.0, 98.5] | 94.7% [91.0, 98.5] | 0.869 [0.818, 0.914] | 0.802 [0.753, 0.846] | 0 | 100.0% / 0.0% | 0.0% | 6.8 | 12.4 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu/depth-75` | `default` | local | ran | 80.5% [73.7, 86.5] | 94.7% [91.0, 98.5] | 95.5% [91.7, 98.5] | 0.870 [0.820, 0.915] | 0.804 [0.756, 0.848] | 0 | 100.0% / 0.0% | 0.0% | 7.1 | 13.0 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu/depth-100` | `default` | local | ran | 80.5% [73.7, 86.5] | 95.5% [91.7, 98.5] | 95.5% [91.7, 98.5] | 0.869 [0.819, 0.914] | 0.804 [0.756, 0.847] | 0 | 100.0% / 0.0% | 0.0% | 7.0 | 12.7 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu/depth-200` | `default` | local | ran | 80.5% [73.7, 86.5] | 95.5% [91.7, 98.5] | 95.5% [91.7, 98.5] | 0.869 [0.819, 0.914] | 0.805 [0.757, 0.848] | 0 | 100.0% / 0.0% | 0.0% | 7.3 | 13.0 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu/convex-0.3` | `default` | local | ran | 79.0% [72.2, 85.7] | 93.2% [88.7, 97.0] | 94.7% [91.0, 98.5] | 0.858 [0.806, 0.905] | 0.792 [0.743, 0.837] | 0 | 100.0% / 0.0% | 0.0% | 6.9 | 12.5 | 0 | 0.0000 | - |
| `hybrid:bge-small-cpu/convex-0.7` | `default` | local | ran | 75.9% [68.4, 82.7] | 94.0% [89.5, 97.7] | 94.7% [91.0, 97.7] | 0.837 [0.783, 0.887] | 0.776 [0.727, 0.822] | 0 | 100.0% / 0.0% | 0.0% | 7.0 | 12.7 | 0 | 0.0000 | - |
| `hybrid:arctic-embed-xs/convex-0.3` | `default` | local | ran | 81.2% [74.4, 87.2] | 94.7% [91.0, 98.5] | 96.2% [92.5, 99.2] | 0.869 [0.818, 0.914] | 0.801 [0.754, 0.844] | 0 | 100.0% / 0.0% | 0.0% | 7.0 | 12.7 | 0 | 0.0000 | - |
| `hybrid:arctic-embed-xs` | `default` | local | ran | 78.2% [70.7, 85.0] | 94.7% [90.2, 98.5] | 95.5% [91.7, 98.5] | 0.854 [0.802, 0.902] | 0.788 [0.739, 0.834] | 0 | 100.0% / 0.0% | 0.0% | 7.0 | 12.8 | 0 | 0.0000 | - |
| `hybrid:arctic-embed-xs/convex-0.7` | `default` | local | ran | 77.4% [69.9, 84.2] | 89.5% [84.2, 94.0] | 91.7% [86.5, 96.2] | 0.829 [0.771, 0.884] | 0.753 [0.699, 0.804] | 0 | 100.0% / 0.0% | 0.0% | 7.2 | 12.9 | 0 | 0.0000 | - |
| `hybrid:arctic-embed-s/convex-0.3` | `default` | local | ran | 80.5% [73.7, 87.2] | 94.7% [91.0, 98.5] | 96.2% [92.5, 99.2] | 0.866 [0.814, 0.911] | 0.802 [0.754, 0.845] | 0 | 100.0% / 0.0% | 0.0% | 8.0 | 19.1 | 0 | 0.0000 | - |
| `hybrid:arctic-embed-s` | `default` | local | ran | 75.9% [68.4, 82.7] | 91.7% [87.2, 96.2] | 93.2% [88.7, 97.0] | 0.831 [0.775, 0.883] | 0.770 [0.718, 0.820] | 0 | 100.0% / 0.0% | 0.0% | 7.6 | 13.3 | 0 | 0.0000 | - |
| `hybrid:arctic-embed-s/convex-0.7` | `default` | local | ran | 73.7% [66.2, 81.2] | 90.2% [85.0, 94.7] | 91.0% [85.7, 95.5] | 0.813 [0.754, 0.867] | 0.752 [0.697, 0.804] | 0 | 100.0% / 0.0% | 0.0% | 7.1 | 12.5 | 0 | 0.0000 | - |
| `hybrid:nomic-embed-v1.5/convex-0.3` | `default` | local | ran | 76.7% [69.2, 83.5] | 94.7% [91.0, 98.5] | 95.5% [91.7, 98.5] | 0.849 [0.796, 0.895] | 0.786 [0.739, 0.830] | 0 | 100.0% / 0.0% | 0.0% | 7.1 | 12.6 | 0 | 0.0000 | - |
| `hybrid:nomic-embed-v1.5` | `default` | local | ran | 77.4% [69.9, 84.2] | 94.0% [89.5, 97.7] | 94.7% [91.0, 97.7] | 0.844 [0.790, 0.894] | 0.779 [0.730, 0.826] | 0 | 100.0% / 0.0% | 0.0% | 7.1 | 12.8 | 0 | 0.0000 | - |
| `hybrid:nomic-embed-v1.5/convex-0.7` | `default` | local | ran | 75.9% [68.4, 82.7] | 93.2% [88.7, 97.0] | 94.0% [89.5, 97.7] | 0.829 [0.773, 0.881] | 0.765 [0.714, 0.813] | 0 | 100.0% / 0.0% | 0.0% | 7.0 | 12.8 | 0 | 0.0000 | - |
| `dense:bge-small-cpu` | `default` | local | ran | 71.4% [63.9, 79.0] | 90.2% [85.0, 94.7] | 91.0% [85.7, 95.5] | 0.793 [0.734, 0.850] | 0.723 [0.668, 0.775] | 0 | 100.0% / 0.0% | 0.0% | 4.3 | 7.2 | 0 | 0.0000 | - |
| `dense:arctic-embed-xs` | `default` | local | ran | 69.9% [62.4, 77.4] | 85.0% [78.9, 91.0] | 86.5% [80.5, 91.7] | 0.763 [0.697, 0.827] | 0.691 [0.630, 0.748] | 0 | 100.0% / 0.0% | 0.0% | 4.2 | 7.0 | 0 | 0.0000 | - |
| `dense:arctic-embed-s` | `default` | local | ran | 69.9% [62.4, 77.4] | 82.7% [75.9, 88.7] | 85.0% [79.0, 91.0] | 0.764 [0.698, 0.827] | 0.700 [0.640, 0.759] | 0 | 100.0% / 0.0% | 0.0% | 4.2 | 7.2 | 0 | 0.0000 | - |
| `dense:nomic-embed-v1.5` | `default` | local | ran | 72.2% [64.7, 79.7] | 88.7% [83.5, 94.0] | 90.2% [85.0, 94.7] | 0.792 [0.730, 0.849] | 0.727 [0.672, 0.781] | 0 | 100.0% / 0.0% | 0.0% | 4.3 | 7.7 | 0 | 0.0000 | - |
| `one-chunk-per-result` | `default` | none | ran | 54.9% [46.6, 63.2] | 89.5% [84.2, 94.7] | 95.5% [91.7, 98.5] | 0.696 [0.635, 0.757] | 0.703 [0.653, 0.752] | 0 | 100.0% / 0.0% | 0.0% | 3.4 | 6.2 | 0 | 0.0000 | - |
| `results-5` | `default` | none | ran | 69.2% [60.9, 76.7] | 89.5% [84.2, 94.7] | 89.5% [84.2, 94.7] | 0.779 [0.717, 0.837] | 0.712 [0.655, 0.766] | 0 | 100.0% / 0.0% | 0.0% | 3.4 | 6.1 | 0 | 0.0000 | - |
| `results-3` | `default` | none | ran | 66.9% [58.7, 74.4] | 82.7% [75.9, 88.7] | 82.7% [75.9, 88.7] | 0.743 [0.675, 0.808] | 0.661 [0.599, 0.722] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 6.1 | 0 | 0.0000 | - |
| `results-2` | `default` | none | ran | 62.4% [54.1, 70.7] | 73.7% [66.2, 81.2] | 73.7% [66.2, 81.2] | 0.680 [0.605, 0.756] | 0.598 [0.528, 0.666] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 6.1 | 0 | 0.0000 | - |
| `results-1` | `default` | none | ran | 54.9% [46.6, 63.2] | 54.9% [46.6, 63.2] | 54.9% [46.6, 63.2] | 0.549 [0.466, 0.632] | 0.466 [0.387, 0.543] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 6.1 | 0 | 0.0000 | - |
| `score-0.5` | `default` | none | ran | 69.9% [61.7, 77.4] | 92.5% [88.0, 96.3] | 94.7% [91.0, 98.5] | 0.796 [0.738, 0.850] | 0.735 [0.684, 0.784] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 5.9 | 0 | 0.0000 | - |
| `score-0.6` | `default` | none | ran | 67.7% [59.4, 75.2] | 89.5% [84.2, 94.7] | 91.7% [86.5, 96.2] | 0.771 [0.711, 0.830] | 0.705 [0.650, 0.758] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 6.2 | 0 | 0.0000 | - |
| `score-0.7` | `default` | none | ran | 66.9% [58.7, 74.4] | 86.5% [80.5, 91.7] | 88.0% [82.0, 93.2] | 0.754 [0.689, 0.815] | 0.680 [0.622, 0.736] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 6.3 | 0 | 0.0000 | - |
| `budget-3000` | `default` | none | ran | 69.2% [60.9, 76.7] | 91.7% [86.5, 96.2] | 92.5% [88.0, 96.2] | 0.786 [0.725, 0.842] | 0.730 [0.677, 0.781] | 0 | 100.0% / 0.0% | 0.0% | 3.5 | 6.0 | 0 | 0.0000 | - |
| `budget-2000` | `default` | none | ran | 69.2% [60.9, 76.7] | 90.2% [85.0, 94.7] | 90.2% [85.0, 94.7] | 0.782 [0.720, 0.838] | 0.711 [0.655, 0.765] | 0 | 100.0% / 0.0% | 0.0% | 3.6 | 6.2 | 0 | 0.0000 | - |
| `budget-1000` | `default` | none | ran | 66.2% [57.9, 73.7] | 81.2% [74.4, 87.2] | 81.2% [74.4, 87.2] | 0.732 [0.663, 0.797] | 0.651 [0.587, 0.713] | 0 | 100.0% / 0.0% | 0.0% | 3.6 | 6.3 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base/results-5` | `default` | local | ran | 82.7% [75.9, 88.7] | 96.2% [92.5, 99.2] | 96.2% [92.5, 99.2] | 0.887 [0.841, 0.929] | 0.820 [0.773, 0.863] | 0 | 100.0% / 0.0% | 0.0% | 1677.5 | 2217.2 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base/results-3` | `default` | local | ran | 80.5% [73.7, 87.2] | 92.5% [88.0, 96.2] | 92.5% [88.0, 96.2] | 0.863 [0.809, 0.912] | 0.788 [0.735, 0.837] | 0 | 100.0% / 0.0% | 0.0% | 1677.8 | 2217.1 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base/results-2` | `default` | local | ran | 79.7% [72.9, 86.5] | 89.5% [84.2, 94.7] | 89.5% [84.2, 94.7] | 0.846 [0.786, 0.898] | 0.753 [0.694, 0.808] | 0 | 100.0% / 0.0% | 0.0% | 1677.6 | 2216.9 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base/results-1` | `default` | local | ran | 75.9% [68.4, 82.7] | 75.9% [68.4, 82.7] | 75.9% [68.4, 82.7] | 0.759 [0.684, 0.827] | 0.635 [0.567, 0.703] | 0 | 100.0% / 0.0% | 0.0% | 1677.3 | 2217.1 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base/budget-2000` | `default` | local | ran | 82.0% [75.2, 88.0] | 95.5% [91.7, 98.5] | 95.5% [91.7, 98.5] | 0.881 [0.833, 0.924] | 0.815 [0.766, 0.859] | 0 | 100.0% / 0.0% | 0.0% | 1677.5 | 2216.9 | 0 | 0.0000 | - |
| `rerank:gte-modernbert-base/budget-1000` | `default` | local | ran | 79.7% [72.9, 86.5] | 90.2% [85.0, 94.7] | 90.2% [85.0, 94.7] | 0.847 [0.788, 0.900] | 0.754 [0.697, 0.808] | 0 | 100.0% / 0.0% | 0.0% | 1677.7 | 2217.1 | 0 | 0.0000 | - |
| `rerank:bge-reranker-v2-m3/results-5` | `default` | local | ran | 78.2% [70.7, 85.0] | 94.7% [91.0, 98.5] | 94.7% [91.0, 98.5] | 0.857 [0.806, 0.903] | 0.787 [0.736, 0.834] | 0 | 100.0% / 0.0% | 0.0% | 3272.4 | 4365.2 | 0 | 0.0000 | - |
| `rerank:bge-reranker-v2-m3/results-3` | `default` | local | ran | 76.7% [69.2, 83.5] | 91.0% [85.7, 95.5] | 91.0% [85.7, 95.5] | 0.833 [0.777, 0.887] | 0.760 [0.704, 0.813] | 0 | 100.0% / 0.0% | 0.0% | 3272.1 | 4362.5 | 0 | 0.0000 | - |
| `rerank:bge-reranker-v2-m3/results-1` | `default` | local | ran | 72.9% [65.4, 80.5] | 72.9% [65.4, 80.5] | 72.9% [65.4, 80.5] | 0.729 [0.654, 0.804] | 0.617 [0.546, 0.686] | 0 | 100.0% / 0.0% | 0.0% | 3272.3 | 4362.3 | 0 | 0.0000 | - |
| `rerank:minilm-l6/results-5` | `default` | local | ran | 74.4% [66.9, 82.0] | 90.2% [85.0, 94.7] | 90.2% [85.0, 94.7] | 0.815 [0.755, 0.871] | 0.736 [0.680, 0.790] | 0 | 100.0% / 0.0% | 0.0% | 164.2 | 177.0 | 0 | 0.0000 | - |
| `rerank:minilm-l6/results-3` | `default` | local | ran | 71.4% [63.9, 79.0] | 85.7% [79.7, 91.7] | 85.7% [79.7, 91.7] | 0.782 [0.719, 0.842] | 0.693 [0.632, 0.752] | 0 | 100.0% / 0.0% | 0.0% | 164.2 | 176.7 | 0 | 0.0000 | - |
| `rerank:minilm-l6/results-1` | `default` | local | ran | 63.2% [54.9, 71.4] | 63.2% [54.9, 71.4] | 63.2% [54.9, 71.4] | 0.632 [0.549, 0.714] | 0.532 [0.457, 0.606] | 0 | 100.0% / 0.0% | 0.0% | 164.2 | 176.8 | 0 | 0.0000 | - |
| `rerank:jina-reranker-v3/results-5` | `default` | local | ran | 87.2% [81.2, 92.5] | 97.7% [94.7, 100.0] | 97.7% [94.7, 100.0] | 0.919 [0.880, 0.955] | 0.852 [0.810, 0.890] | 0 | 100.0% / 0.0% | 0.0% | 605.5 | 31110.0 | 0 | 0.0000 | - |
| `rerank:jina-reranker-v3/results-3` | `default` | local | ran | 86.5% [80.5, 91.7] | 96.2% [92.5, 99.2] | 96.2% [92.5, 99.2] | 0.910 [0.866, 0.949] | 0.822 [0.775, 0.863] | 0 | 100.0% / 0.0% | 0.0% | 605.6 | 31110.3 | 0 | 0.0000 | - |
| `rerank:jina-reranker-v3/results-2` | `default` | local | ran | 85.7% [79.7, 91.7] | 93.2% [88.7, 97.0] | 93.2% [88.7, 97.0] | 0.895 [0.846, 0.940] | 0.781 [0.729, 0.829] | 0 | 100.0% / 0.0% | 0.0% | 605.6 | 31110.1 | 0 | 0.0000 | - |
| `rerank:jina-reranker-v3/results-1` | `default` | local | ran | 82.0% [75.2, 88.0] | 82.0% [75.2, 88.0] | 82.0% [75.2, 88.0] | 0.820 [0.752, 0.880] | 0.683 [0.619, 0.744] | 0 | 100.0% / 0.0% | 0.0% | 605.5 | 31109.9 | 0 | 0.0000 | - |
| `rerank:judge-haiku-5.5/results-5` | `default` | local | ran | 92.5% [88.0, 96.2] | 97.7% [94.7, 100.0] | 97.7% [94.7, 100.0] | 0.950 [0.916, 0.977] | 0.874 [0.833, 0.910] | 0 | 100.0% / 0.0% | 0.0% | 2908.4 | 3918.7 | 0 | 0.0000 | - |
| `rerank:judge-haiku-5.5/results-3` | `default` | local | ran | 92.5% [88.0, 96.2] | 97.7% [94.7, 100.0] | 97.7% [94.7, 100.0] | 0.950 [0.916, 0.977] | 0.870 [0.828, 0.906] | 0 | 100.0% / 0.0% | 0.0% | 2908.6 | 3918.7 | 0 | 0.0000 | - |
| `rerank:judge-haiku-5.5/results-2` | `default` | local | ran | 92.5% [88.0, 96.2] | 96.2% [92.5, 99.2] | 96.2% [92.5, 99.2] | 0.944 [0.906, 0.977] | 0.858 [0.814, 0.897] | 0 | 100.0% / 0.0% | 0.0% | 2908.4 | 3918.4 | 0 | 0.0000 | - |
| `rerank:judge-haiku-5.5/results-1` | `default` | local | ran | 90.2% [85.0, 94.7] | 90.2% [85.0, 94.7] | 90.2% [85.0, 94.7] | 0.902 [0.850, 0.947] | 0.753 [0.698, 0.805] | 0 | 100.0% / 0.0% | 0.0% | 2908.5 | 3918.5 | 0 | 0.0000 | - |

In brackets: the 95% interval, a percentile bootstrap over the cases (10,000 resamples, seed 489).

#### Against the shipped search

Each result against its budget's default, on the answerable cases both answered: the difference (recall@k in points, MRR and nDCG@10 as scores), its paired bootstrap interval in brackets, and the p-value of McNemar's test (mid-p) for recall@k or of a sign-flip permutation test for MRR and nDCG@10. **Bold**: significant at 5%.

| configuration | chunking | budget | against | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|---|---|
| `content-words` | `default` | none | `bm25` at `default` | +3.0 [-2.3, +8.3], p 0.27 | +0.0 [-3.0, +3.0], p 1 | -1.5 [-3.8, +0.0], p 0.25 | +0.019 [-0.013, +0.052], p 0.26 | +0.009 [-0.017, +0.033], p 0.49 |
| `clean-tokens` | `default` | none | `bm25` at `default` | +3.0 [+0.0, +6.8], p 0.12 | +1.5 [+0.0, +3.8], p 0.25 | +1.5 [+0.0, +3.8], p 0.25 | **+0.021** [+0.003, +0.042], p 0.038 | +0.012 [-0.002, +0.028], p 0.11 |
| `stemmed` | `default` | none | `bm25` at `default` | **+6.0** [+0.8, +11.3], p 0.035 | -1.5 [-3.8, +0.0], p 0.25 | -1.5 [-3.8, +0.0], p 0.25 | **+0.032** [+0.002, +0.064], p 0.04 | +0.014 [-0.008, +0.037], p 0.22 |
| `content-words+clean-tokens` | `default` | none | `bm25` at `default` | +3.8 [-1.5, +9.8], p 0.21 | +0.8 [-2.3, +4.5], p 0.69 | -0.8 [-3.0, +1.5], p 0.62 | +0.022 [-0.013, +0.056], p 0.23 | +0.010 [-0.017, +0.036], p 0.45 |
| `content-words+clean-tokens+stemmed` | `default` | none | `bm25` at `default` | +6.0 [-0.8, +12.8], p 0.078 | +2.3 [-0.8, +6.0], p 0.22 | +0.8 [-1.5, +3.0], p 0.62 | **+0.043** [+0.003, +0.085], p 0.046 | +0.022 [-0.006, +0.052], p 0.14 |
| `identifiers-0.5` | `default` | none | `bm25` at `default` | +4.5 [+0.0, +9.8], p 0.092 | +0.8 [-1.5, +3.8], p 0.62 | +0.0 [-3.0, +3.0], p 1 | **+0.032** [+0.003, +0.060], p 0.033 | +0.020 [-0.001, +0.041], p 0.067 |
| `content-words+identifiers-0.5` | `default` | none | `bm25` at `default` | +3.8 [-3.0, +10.5], p 0.29 | +0.0 [-3.0, +3.0], p 1 | +0.0 [-3.0, +3.0], p 1 | +0.030 [-0.010, +0.070], p 0.16 | +0.021 [-0.009, +0.051], p 0.18 |
| `heading-10` | `default` | none | `bm25` at `default` | -0.8 [-2.3, +0.0], p 0.5 | +0.8 [+0.0, +2.3], p 0.5 | +0.0 [+0.0, +0.0], p 1 | -0.003 [-0.012, +0.002], p 0.81 | -0.004 [-0.009, +0.001], p 0.21 |
| `proximity-phrase` | `default` | none | `bm25` at `default` | -0.8 [-6.0, +4.5], p 0.79 | -2.3 [-5.3, +0.0], p 0.12 | -2.3 [-5.3, +0.0], p 0.12 | -0.019 [-0.054, +0.014], p 0.28 | -0.019 [-0.047, +0.007], p 0.18 |
| `proximity-near-10@0.25` | `default` | none | `bm25` at `default` | +2.3 [-2.3, +6.8], p 0.34 | -0.8 [-2.3, +0.0], p 0.5 | +0.0 [+0.0, +0.0], p 1 | +0.016 [-0.007, +0.040], p 0.21 | +0.013 [-0.005, +0.032], p 0.18 |
| `prefix-identifiers` | `default` | none | `bm25` at `default` | +3.8 [-1.5, +9.0], p 0.18 | +0.0 [+0.0, +0.0], p 1 | -0.8 [-2.3, +0.0], p 0.5 | +0.019 [-0.008, +0.048], p 0.2 | +0.003 [-0.018, +0.024], p 0.78 |
| `prefix-all` | `default` | none | `bm25` at `default` | +4.5 [-0.8, +9.8], p 0.12 | +0.0 [-2.3, +2.3], p 1 | -0.8 [-3.8, +1.5], p 0.62 | +0.026 [-0.003, +0.054], p 0.083 | +0.017 [-0.004, +0.038], p 0.12 |
| `split-tokens` | `default` | none | `bm25` at `default` | +6.0 [+0.0, +12.0], p 0.064 | +0.0 [-2.3, +2.3], p 1 | -0.8 [-3.8, +1.5], p 0.62 | **+0.039** [+0.005, +0.072], p 0.027 | **+0.026** [+0.002, +0.051], p 0.037 |
| `split-tokens+identifiers-0` | `default` | none | `bm25` at `default` | +6.0 [+0.0, +12.0], p 0.064 | -0.8 [-3.8, +1.5], p 0.62 | -0.8 [-3.8, +1.5], p 0.62 | **+0.036** [+0.002, +0.070], p 0.038 | +0.023 [-0.001, +0.048], p 0.068 |
| `prefix-all+split-tokens+identifiers-0` | `default` | none | `bm25` at `default` | **+9.0** [+3.0, +15.0], p 0.0044 | -0.8 [-4.5, +2.3], p 0.69 | +0.0 [-3.0, +3.0], p 1 | **+0.056** [+0.022, +0.091], p 0.0025 | **+0.041** [+0.017, +0.067], p 0.0021 |
| `prefix-all+split-tokens` | `default` | none | `bm25` at `default` | **+8.3** [+2.3, +14.3], p 0.012 | +0.0 [-3.8, +3.8], p 1 | +0.0 [-3.0, +3.0], p 1 | **+0.053** [+0.019, +0.089], p 0.0031 | **+0.040** [+0.014, +0.065], p 0.0027 |
| `prefix-all+split-beside` | `default` | none | `bm25` at `default` | **+8.3** [+2.3, +14.3], p 0.012 | +0.8 [-3.0, +4.5], p 0.73 | +0.0 [-3.0, +3.0], p 1 | **+0.053** [+0.018, +0.089], p 0.0042 | **+0.040** [+0.014, +0.066], p 0.0028 |
| `prefix-all+split-beside+identifiers-0` | `default` | none | `bm25` at `default` | **+8.3** [+2.3, +14.3], p 0.012 | -0.8 [-4.5, +2.3], p 0.69 | +0.0 [-3.0, +3.0], p 1 | **+0.052** [+0.017, +0.088], p 0.0055 | **+0.038** [+0.013, +0.064], p 0.0035 |
| `prefix-all+identifiers-1` | `default` | none | `bm25` at `default` | **+8.3** [+2.3, +14.3], p 0.012 | -0.8 [-4.5, +3.0], p 0.73 | -1.5 [-5.3, +2.3], p 0.45 | **+0.048** [+0.010, +0.086], p 0.016 | **+0.030** [-0.000, +0.060], p 0.046 |
| `news-0.8` | `default` | none | `bm25` at `default` | +1.5 [+0.0, +3.8], p 0.25 | +0.0 [+0.0, +0.0], p 1 | +0.0 [+0.0, +0.0], p 1 | +0.009 [-0.003, +0.023], p 0.29 | +0.006 [-0.003, +0.017], p 0.29 |
| `content-words+news-0.8` | `default` | none | `bm25` at `default` | +4.5 [-0.8, +9.8], p 0.12 | +0.0 [-3.0, +3.0], p 1 | -1.5 [-3.8, +0.0], p 0.25 | +0.028 [-0.006, +0.062], p 0.12 | +0.016 [-0.011, +0.042], p 0.26 |
| `rerank:minilm-l6` | `default` | local | `bm25` at `default` | +6.8 [-0.8, +14.3], p 0.076 | +0.8 [-1.5, +3.0], p 0.62 | +0.0 [-3.0, +3.0], p 1 | **+0.043** [+0.001, +0.086], p 0.048 | +0.018 [-0.016, +0.053], p 0.3 |
| `rerank:minilm-l6+heading` | `default` | local | `bm25` at `default` | +6.0 [-0.8, +12.8], p 0.093 | +0.8 [-1.5, +3.0], p 0.62 | +0.0 [-3.0, +3.0], p 1 | +0.038 [+0.000, +0.079], p 0.063 | +0.021 [-0.011, +0.055], p 0.2 |
| `rerank:gte-modernbert-base` | `default` | local | `bm25` at `default` | **+13.5** [+5.3, +21.8], p 0.0019 | **+3.8** [+0.8, +7.5], p 0.031 | +2.3 [+0.0, +5.3], p 0.12 | **+0.095** [+0.047, +0.145], p < 0.001 | **+0.084** [+0.047, +0.120], p < 0.001 |
| `rerank:gte-modernbert-base+heading` | `default` | local | `bm25` at `default` | **+14.3** [+6.0, +22.6], p 0.0012 | **+3.8** [+0.8, +7.5], p 0.031 | +2.3 [+0.0, +5.3], p 0.12 | **+0.096** [+0.047, +0.147], p < 0.001 | **+0.084** [+0.049, +0.121], p < 0.001 |
| `rerank:bge-reranker-v2-m3` | `default` | local | `bm25` at `default` | **+9.8** [+2.3, +17.3], p 0.013 | +2.3 [-1.5, +6.0], p 0.29 | +1.5 [-1.5, +4.5], p 0.38 | **+0.072** [+0.028, +0.119], p 0.0024 | **+0.060** [+0.027, +0.094], p < 0.001 |
| `rerank:jina-reranker-v3` | `default` | local | `bm25` at `default` | **+17.3** [+9.8, +24.8], p < 0.001 | **+4.5** [+1.5, +8.3], p 0.016 | +2.3 [+0.0, +5.3], p 0.12 | **+0.121** [+0.075, +0.170], p < 0.001 | **+0.100** [+0.066, +0.135], p < 0.001 |
| `rerank:judge-haiku-5.5` | `default` | local | `bm25` at `default` | **+22.6** [+15.8, +30.1], p < 0.001 | **+4.5** [+1.5, +8.3], p 0.016 | +2.3 [+0.0, +5.3], p 0.12 | **+0.151** [+0.106, +0.201], p < 0.001 | **+0.125** [+0.091, +0.163], p < 0.001 |
| `rerank:gte-modernbert-base@10` | `default` | local | `bm25` at `default` | **+13.5** [+5.3, +21.8], p 0.0019 | +1.5 [+0.0, +3.8], p 0.25 | +0.0 [+0.0, +0.0], p 1 | **+0.088** [+0.041, +0.137], p < 0.001 | **+0.060** [+0.029, +0.092], p < 0.001 |
| `rerank:gte-modernbert-base@20` | `default` | local | `bm25` at `default` | **+13.5** [+5.3, +21.8], p 0.0019 | +3.0 [+0.8, +6.0], p 0.062 | +0.8 [-1.5, +3.0], p 0.62 | **+0.092** [+0.043, +0.141], p < 0.001 | **+0.076** [+0.040, +0.113], p < 0.001 |
| `rerank:gte-modernbert-base@50` | `default` | local | `bm25` at `default` | **+12.8** [+4.5, +21.1], p 0.0029 | +3.0 [+0.8, +6.0], p 0.062 | +1.5 [+0.0, +3.8], p 0.25 | **+0.090** [+0.043, +0.137], p < 0.001 | **+0.081** [+0.044, +0.117], p < 0.001 |
| `rerank:gte-modernbert-base+content-words+news-0.8` | `default` | local | `bm25` at `default` | **+12.8** [+4.5, +21.1], p 0.0029 | **+3.8** [+0.8, +7.5], p 0.031 | +1.5 [+0.0, +3.8], p 0.25 | **+0.091** [+0.044, +0.138], p < 0.001 | **+0.081** [+0.045, +0.118], p < 0.001 |
| `hybrid:bge-small` | `default` | local | `bm25` at `default` | +6.0 [+0.0, +12.0], p 0.064 | -0.8 [-3.8, +1.5], p 0.62 | -3.0 [-6.8, +0.0], p 0.12 | +0.032 [-0.004, +0.069], p 0.1 | +0.015 [-0.019, +0.049], p 0.39 |
| `hybrid:bge-small+query-prefix` | `default` | local | `bm25` at `default` | +6.0 [+0.0, +12.0], p 0.064 | +0.0 [-2.3, +2.3], p 1 | -2.3 [-6.0, +0.8], p 0.22 | +0.035 [+0.001, +0.071], p 0.058 | +0.022 [-0.009, +0.055], p 0.18 |
| `hybrid:bge-small/rrf-20` | `default` | local | `bm25` at `default` | +6.0 [+0.0, +12.0], p 0.064 | -0.8 [-3.8, +1.5], p 0.62 | -2.3 [-6.0, +1.5], p 0.29 | +0.032 [-0.004, +0.069], p 0.1 | +0.017 [-0.017, +0.051], p 0.33 |
| `hybrid:bge-small/convex-0.5` | `default` | local | `bm25` at `default` | **+6.8** [+0.8, +12.8], p 0.041 | +1.5 [-2.3, +5.3], p 0.45 | -0.8 [-4.5, +3.0], p 0.73 | **+0.045** [+0.006, +0.084], p 0.025 | +0.034 [-0.003, +0.070], p 0.077 |
| `hybrid:bge-small+query-prefix/convex-0.5` | `default` | local | `bm25` at `default` | **+9.0** [+3.0, +15.8], p 0.0072 | +0.8 [-3.0, +4.5], p 0.73 | -0.8 [-4.5, +3.0], p 0.73 | **+0.052** [+0.016, +0.089], p 0.0062 | **+0.037** [+0.004, +0.071], p 0.037 |
| `dense:bge-small` | `default` | local | `bm25` at `default` | +0.8 [-8.3, +9.8], p 0.88 | -4.5 [-9.8, +0.8], p 0.12 | **-6.0** [-11.3, -0.8], p 0.035 | -0.012 [-0.073, +0.051], p 0.7 | -0.034 [-0.085, +0.019], p 0.21 |
| `dense:bge-small+query-prefix` | `default` | local | `bm25` at `default` | +7.5 [-1.5, +16.5], p 0.099 | -3.0 [-8.3, +2.3], p 0.27 | -4.5 [-9.8, +0.8], p 0.092 | +0.032 [-0.024, +0.088], p 0.29 | +0.001 [-0.048, +0.049], p 0.98 |
| `prefix-all+split-beside/hybrid:bge-small+query-prefix/convex-0.5` | `default` | local | `bm25` at `default` | **+12.0** [+4.5, +19.6], p 0.0015 | +2.3 [-0.8, +6.0], p 0.22 | +0.0 [-3.8, +3.8], p 1 | **+0.077** [+0.037, +0.119], p < 0.001 | **+0.056** [+0.021, +0.092], p 0.0029 |
| `prefix-all+split-beside/rerank:gte-modernbert-base` | `default` | local | `bm25` at `default` | **+13.5** [+5.3, +21.8], p 0.0019 | **+4.5** [+1.5, +8.3], p 0.016 | +2.3 [+0.0, +5.3], p 0.12 | **+0.096** [+0.047, +0.145], p < 0.001 | **+0.084** [+0.048, +0.120], p < 0.001 |
| `hybrid:bge-small-cpu/depth-10` | `default` | local | `bm25` at `default` | **+7.5** [+0.8, +15.0], p 0.043 | +0.0 [-3.0, +3.0], p 1 | -1.5 [-5.3, +2.3], p 0.45 | **+0.045** [+0.005, +0.086], p 0.031 | +0.024 [-0.010, +0.057], p 0.17 |
| `hybrid:bge-small-cpu/depth-20` | `default` | local | `bm25` at `default` | **+9.8** [+3.0, +16.5], p 0.0066 | +0.8 [-1.5, +3.8], p 0.62 | -0.8 [-4.5, +2.3], p 0.69 | **+0.060** [+0.021, +0.100], p 0.0037 | **+0.040** [+0.007, +0.074], p 0.023 |
| `hybrid:bge-small-cpu/depth-30` | `default` | local | `bm25` at `default` | **+10.5** [+3.8, +17.3], p 0.0041 | +1.5 [-1.5, +4.5], p 0.38 | -0.8 [-4.5, +2.3], p 0.69 | **+0.066** [+0.026, +0.108], p 0.0013 | **+0.045** [+0.011, +0.079], p 0.011 |
| `hybrid:bge-small-cpu` | `default` | local | `bm25` at `default` | **+10.5** [+3.8, +17.3], p 0.0041 | +1.5 [-1.5, +4.5], p 0.38 | -0.8 [-4.5, +2.3], p 0.69 | **+0.070** [+0.033, +0.110], p < 0.001 | **+0.050** [+0.017, +0.083], p 0.0043 |
| `hybrid:bge-small-cpu/depth-75` | `default` | local | `bm25` at `default` | **+10.5** [+3.8, +17.3], p 0.0041 | +1.5 [-1.5, +4.5], p 0.38 | +0.0 [-3.0, +3.0], p 1 | **+0.072** [+0.034, +0.111], p < 0.001 | **+0.052** [+0.020, +0.085], p 0.0023 |
| `hybrid:bge-small-cpu/depth-100` | `default` | local | `bm25` at `default` | **+10.5** [+3.8, +17.3], p 0.0041 | +2.3 [-0.8, +6.0], p 0.22 | +0.0 [-3.0, +3.0], p 1 | **+0.071** [+0.034, +0.110], p < 0.001 | **+0.051** [+0.019, +0.084], p 0.0025 |
| `hybrid:bge-small-cpu/depth-200` | `default` | local | `bm25` at `default` | **+10.5** [+3.8, +17.3], p 0.0041 | +2.3 [-0.8, +6.0], p 0.22 | +0.0 [-3.0, +3.0], p 1 | **+0.071** [+0.033, +0.109], p < 0.001 | **+0.053** [+0.020, +0.086], p 0.002 |
| `hybrid:bge-small-cpu/convex-0.3` | `default` | local | `bm25` at `default` | **+9.0** [+3.0, +15.8], p 0.0072 | +0.0 [-3.0, +3.0], p 1 | -0.8 [-4.5, +2.3], p 0.69 | **+0.060** [+0.024, +0.097], p 0.0016 | **+0.040** [+0.010, +0.070], p 0.011 |
| `hybrid:bge-small-cpu/convex-0.7` | `default` | local | `bm25` at `default` | +6.0 [-2.3, +14.3], p 0.15 | +0.8 [-3.0, +4.5], p 0.73 | -0.8 [-4.5, +3.0], p 0.73 | +0.039 [-0.007, +0.086], p 0.11 | +0.024 [-0.014, +0.062], p 0.23 |
| `hybrid:arctic-embed-xs/convex-0.3` | `default` | local | `bm25` at `default` | **+11.3** [+5.3, +18.1], p < 0.001 | +1.5 [-1.5, +4.5], p 0.38 | +0.8 [-2.3, +4.5], p 0.69 | **+0.071** [+0.035, +0.108], p < 0.001 | **+0.048** [+0.019, +0.078], p 0.0013 |
| `hybrid:arctic-embed-xs` | `default` | local | `bm25` at `default` | +8.3 [+0.0, +16.5], p 0.065 | +1.5 [-2.3, +5.3], p 0.45 | +0.0 [-3.8, +3.8], p 1 | **+0.055** [+0.006, +0.106], p 0.034 | +0.036 [-0.003, +0.075], p 0.072 |
| `hybrid:arctic-embed-xs/convex-0.7` | `default` | local | `bm25` at `default` | +7.5 [-1.5, +16.5], p 0.12 | -3.8 [-9.0, +1.5], p 0.18 | -3.8 [-9.0, +0.8], p 0.15 | +0.031 [-0.030, +0.093], p 0.32 | +0.001 [-0.046, +0.047], p 0.97 |
| `hybrid:arctic-embed-s/convex-0.3` | `default` | local | `bm25` at `default` | **+10.5** [+3.8, +17.3], p 0.0026 | +1.5 [-1.5, +4.5], p 0.38 | +0.8 [-2.3, +4.5], p 0.69 | **+0.067** [+0.029, +0.107], p 0.0011 | **+0.050** [+0.018, +0.083], p 0.0041 |
| `hybrid:arctic-embed-s` | `default` | local | `bm25` at `default` | +6.0 [-1.5, +14.3], p 0.15 | -1.5 [-6.0, +2.3], p 0.51 | -2.3 [-6.0, +1.5], p 0.29 | +0.033 [-0.015, +0.080], p 0.19 | +0.018 [-0.022, +0.058], p 0.41 |
| `hybrid:arctic-embed-s/convex-0.7` | `default` | local | `bm25` at `default` | +3.8 [-4.5, +12.0], p 0.39 | -3.0 [-8.3, +2.3], p 0.27 | -4.5 [-9.8, +0.0], p 0.092 | +0.015 [-0.041, +0.071], p 0.63 | -0.001 [-0.049, +0.048], p 0.98 |
| `hybrid:nomic-embed-v1.5/convex-0.3` | `default` | local | `bm25` at `default` | **+6.8** [+0.8, +12.8], p 0.031 | +1.5 [-1.5, +4.5], p 0.38 | +0.0 [-3.8, +3.8], p 1 | **+0.050** [+0.018, +0.084], p 0.0037 | **+0.034** [+0.005, +0.063], p 0.024 |
| `hybrid:nomic-embed-v1.5` | `default` | local | `bm25` at `default` | +7.5 [+0.0, +15.0], p 0.052 | +0.8 [-2.3, +4.5], p 0.69 | -0.8 [-4.5, +3.0], p 0.73 | **+0.046** [+0.004, +0.089], p 0.038 | +0.027 [-0.011, +0.064], p 0.17 |
| `hybrid:nomic-embed-v1.5/convex-0.7` | `default` | local | `bm25` at `default` | +6.0 [-2.3, +14.3], p 0.16 | +0.0 [-3.8, +3.8], p 1 | -1.5 [-6.0, +3.0], p 0.51 | +0.030 [-0.020, +0.082], p 0.25 | +0.013 [-0.030, +0.055], p 0.57 |
| `dense:bge-small-cpu` | `default` | local | `bm25` at `default` | +1.5 [-6.8, +9.8], p 0.74 | -3.0 [-8.3, +2.3], p 0.27 | -4.5 [-9.8, +0.8], p 0.092 | -0.005 [-0.059, +0.050], p 0.86 | -0.029 [-0.075, +0.016], p 0.22 |
| `dense:arctic-embed-xs` | `default` | local | `bm25` at `default` | +0.0 [-9.8, +9.8], p 1 | **-8.3** [-14.3, -2.3], p 0.012 | **-9.0** [-15.0, -3.0], p 0.0044 | -0.035 [-0.103, +0.034], p 0.32 | **-0.062** [-0.116, -0.009], p 0.025 |
| `dense:arctic-embed-s` | `default` | local | `bm25` at `default` | +0.0 [-9.0, +9.0], p 1 | **-10.5** [-17.3, -3.8], p 0.0026 | **-10.5** [-17.3, -4.5], p 0.0015 | -0.035 [-0.100, +0.033], p 0.31 | -0.052 [-0.108, +0.004], p 0.077 |
| `dense:nomic-embed-v1.5` | `default` | local | `bm25` at `default` | +2.3 [-6.8, +11.3], p 0.63 | -4.5 [-9.8, +0.8], p 0.092 | -5.3 [-10.5, +0.0], p 0.057 | -0.007 [-0.067, +0.053], p 0.83 | -0.025 [-0.074, +0.022], p 0.32 |
| `one-chunk-per-result` | `default` | none | `bm25` at `default` | **-15.0** [-21.1, -9.0], p < 0.001 | **-3.8** [-7.5, -0.8], p 0.031 | +0.0 [+0.0, +0.0], p 1 | **-0.102** [-0.141, -0.067], p < 0.001 | **-0.049** [-0.077, -0.023], p < 0.001 |
| `results-5` | `default` | none | `bm25` at `default` | -0.8 [-2.3, +0.0], p 0.5 | **-3.8** [-7.5, -0.8], p 0.031 | **-6.0** [-10.5, -2.3], p 0.0039 | **-0.019** [-0.039, -0.005], p 0.0076 | **-0.041** [-0.066, -0.021], p < 0.001 |
| `results-3` | `default` | none | `bm25` at `default` | -3.0 [-6.0, -0.8], p 0.062 | **-10.5** [-15.8, -6.0], p < 0.001 | **-12.8** [-18.8, -7.5], p < 0.001 | **-0.055** [-0.089, -0.027], p < 0.001 | **-0.091** [-0.127, -0.059], p < 0.001 |
| `results-2` | `default` | none | `bm25` at `default` | **-7.5** [-12.0, -3.8], p < 0.001 | **-19.6** [-26.3, -12.8], p < 0.001 | **-21.8** [-29.3, -15.0], p < 0.001 | **-0.118** [-0.166, -0.074], p < 0.001 | **-0.154** [-0.200, -0.112], p < 0.001 |
| `results-1` | `default` | none | `bm25` at `default` | **-15.0** [-21.1, -9.0], p < 0.001 | **-38.4** [-46.6, -30.1], p < 0.001 | **-40.6** [-48.9, -32.3], p < 0.001 | **-0.249** [-0.314, -0.190], p < 0.001 | **-0.287** [-0.346, -0.229], p < 0.001 |
| `score-0.5` | `default` | none | `bm25` at `default` | +0.0 [+0.0, +0.0], p 1 | -0.8 [-2.3, +0.0], p 0.5 | -0.8 [-2.3, +0.0], p 0.5 | -0.002 [-0.006, +0.000], p 1 | **-0.017** [-0.030, -0.005], p 0.015 |
| `score-0.6` | `default` | none | `bm25` at `default` | -2.3 [-5.3, +0.0], p 0.12 | **-3.8** [-7.5, -0.8], p 0.031 | **-3.8** [-7.5, -0.8], p 0.031 | -0.027 [-0.055, -0.004], p 0.059 | **-0.047** [-0.078, -0.021], p < 0.001 |
| `score-0.7` | `default` | none | `bm25` at `default` | -3.0 [-6.0, -0.8], p 0.062 | **-6.8** [-11.3, -3.0], p 0.002 | **-7.5** [-12.0, -3.0], p < 0.001 | **-0.045** [-0.079, -0.016], p 0.0023 | **-0.072** [-0.109, -0.041], p < 0.001 |
| `budget-3000` | `default` | none | `bm25` at `default` | -0.8 [-2.3, +0.0], p 0.5 | -1.5 [-3.8, +0.0], p 0.25 | -3.0 [-6.0, -0.8], p 0.062 | -0.012 [-0.031, -0.001], p 0.12 | **-0.022** [-0.044, -0.006], p 0.015 |
| `budget-2000` | `default` | none | `bm25` at `default` | -0.8 [-2.3, +0.0], p 0.5 | -3.0 [-6.0, -0.8], p 0.062 | **-5.3** [-9.0, -2.3], p 0.0078 | **-0.017** [-0.036, -0.004], p 0.015 | **-0.041** [-0.065, -0.022], p < 0.001 |
| `budget-1000` | `default` | none | `bm25` at `default` | **-3.8** [-7.5, -0.8], p 0.031 | **-12.0** [-18.1, -6.8], p < 0.001 | **-14.3** [-20.3, -9.0], p < 0.001 | **-0.067** [-0.104, -0.034], p < 0.001 | **-0.101** [-0.138, -0.067], p < 0.001 |
| `rerank:gte-modernbert-base/results-5` | `default` | local | `bm25` at `default` | **+12.8** [+4.5, +21.1], p 0.0039 | +3.0 [+0.8, +6.0], p 0.062 | +0.8 [-1.5, +3.8], p 0.62 | **+0.089** [+0.040, +0.140], p < 0.001 | **+0.068** [+0.030, +0.105], p < 0.001 |
| `rerank:gte-modernbert-base/results-3` | `default` | local | `bm25` at `default` | **+10.5** [+1.5, +18.8], p 0.02 | -0.8 [-3.8, +2.3], p 0.69 | -3.0 [-6.8, +0.0], p 0.12 | **+0.065** [+0.011, +0.119], p 0.021 | +0.036 [-0.007, +0.077], p 0.096 |
| `rerank:gte-modernbert-base/results-2` | `default` | local | `bm25` at `default` | **+9.8** [+0.8, +18.8], p 0.034 | -3.8 [-8.3, +0.8], p 0.11 | **-6.0** [-10.5, -1.5], p 0.012 | +0.048 [-0.012, +0.106], p 0.12 | +0.001 [-0.049, +0.049], p 0.98 |
| `rerank:gte-modernbert-base/results-1` | `default` | local | `bm25` at `default` | +6.0 [-3.0, +15.0], p 0.21 | **-17.3** [-24.8, -10.5], p < 0.001 | **-19.6** [-27.1, -12.8], p < 0.001 | -0.039 [-0.115, +0.035], p 0.32 | **-0.117** [-0.181, -0.054], p < 0.001 |
| `rerank:gte-modernbert-base/budget-2000` | `default` | local | `bm25` at `default` | **+12.0** [+3.8, +20.3], p 0.006 | +2.3 [-0.8, +6.0], p 0.22 | +0.0 [-3.0, +3.0], p 1 | **+0.083** [+0.033, +0.133], p 0.0013 | **+0.062** [+0.024, +0.100], p 0.0016 |
| `rerank:gte-modernbert-base/budget-1000` | `default` | local | `bm25` at `default` | **+9.8** [+0.8, +18.8], p 0.034 | -3.0 [-7.5, +0.8], p 0.18 | **-5.3** [-9.8, -1.5], p 0.021 | +0.048 [-0.013, +0.107], p 0.12 | +0.001 [-0.046, +0.046], p 0.96 |
| `rerank:bge-reranker-v2-m3/results-5` | `default` | local | `bm25` at `default` | **+8.3** [+0.8, +15.8], p 0.043 | +1.5 [-2.3, +6.0], p 0.51 | -0.8 [-4.5, +3.0], p 0.73 | **+0.059** [+0.010, +0.109], p 0.025 | +0.035 [-0.001, +0.072], p 0.072 |
| `rerank:bge-reranker-v2-m3/results-3` | `default` | local | `bm25` at `default` | +6.8 [-0.8, +14.3], p 0.099 | -2.3 [-7.5, +3.0], p 0.42 | -4.5 [-9.8, +0.8], p 0.092 | +0.035 [-0.017, +0.088], p 0.2 | +0.008 [-0.032, +0.048], p 0.7 |
| `rerank:bge-reranker-v2-m3/results-1` | `default` | local | `bm25` at `default` | +3.0 [-5.3, +11.3], p 0.5 | **-20.3** [-27.8, -12.8], p < 0.001 | **-22.6** [-30.1, -15.0], p < 0.001 | -0.069 [-0.143, +0.003], p 0.062 | **-0.135** [-0.195, -0.077], p < 0.001 |
| `rerank:minilm-l6/results-5` | `default` | local | `bm25` at `default` | +4.5 [-3.0, +12.0], p 0.26 | -3.0 [-6.8, +0.0], p 0.12 | **-5.3** [-9.8, -1.5], p 0.021 | +0.017 [-0.032, +0.066], p 0.51 | -0.017 [-0.056, +0.024], p 0.42 |
| `rerank:minilm-l6/results-3` | `default` | local | `bm25` at `default` | +1.5 [-6.8, +9.8], p 0.72 | **-7.5** [-12.8, -3.0], p 0.0034 | **-9.8** [-15.8, -4.5], p < 0.001 | -0.016 [-0.070, +0.037], p 0.55 | **-0.059** [-0.105, -0.015], p 0.011 |
| `rerank:minilm-l6/results-1` | `default` | local | `bm25` at `default` | -6.8 [-15.8, +2.3], p 0.15 | **-30.1** [-37.6, -22.6], p < 0.001 | **-32.3** [-40.6, -24.8], p < 0.001 | **-0.167** [-0.244, -0.090], p < 0.001 | **-0.220** [-0.288, -0.153], p < 0.001 |
| `rerank:jina-reranker-v3/results-5` | `default` | local | `bm25` at `default` | **+17.3** [+9.8, +24.8], p < 0.001 | **+4.5** [+1.5, +8.3], p 0.016 | +2.3 [+0.0, +5.3], p 0.12 | **+0.121** [+0.075, +0.170], p < 0.001 | **+0.100** [+0.066, +0.135], p < 0.001 |
| `rerank:jina-reranker-v3/results-3` | `default` | local | `bm25` at `default` | **+16.5** [+9.0, +24.8], p < 0.001 | +3.0 [+0.8, +6.0], p 0.062 | +0.8 [-1.5, +3.8], p 0.62 | **+0.111** [+0.065, +0.161], p < 0.001 | **+0.069** [+0.035, +0.103], p < 0.001 |
| `rerank:jina-reranker-v3/results-2` | `default` | local | `bm25` at `default` | **+15.8** [+7.5, +24.1], p < 0.001 | +0.0 [-3.8, +3.8], p 1 | -2.3 [-6.0, +1.5], p 0.29 | **+0.096** [+0.045, +0.149], p < 0.001 | +0.029 [-0.009, +0.068], p 0.15 |
| `rerank:jina-reranker-v3/results-1` | `default` | local | `bm25` at `default` | **+12.0** [+3.8, +20.3], p 0.0076 | **-11.3** [-18.1, -5.3], p < 0.001 | **-13.5** [-20.3, -6.8], p < 0.001 | +0.021 [-0.048, +0.090], p 0.54 | **-0.069** [-0.126, -0.014], p 0.015 |
| `rerank:judge-haiku-5.5/results-5` | `default` | local | `bm25` at `default` | **+22.6** [+15.8, +30.1], p < 0.001 | **+4.5** [+1.5, +8.3], p 0.016 | +2.3 [+0.0, +5.3], p 0.12 | **+0.151** [+0.106, +0.201], p < 0.001 | **+0.122** [+0.087, +0.159], p < 0.001 |
| `rerank:judge-haiku-5.5/results-3` | `default` | local | `bm25` at `default` | **+22.6** [+15.8, +30.1], p < 0.001 | **+4.5** [+1.5, +8.3], p 0.016 | +2.3 [+0.0, +5.3], p 0.12 | **+0.151** [+0.106, +0.201], p < 0.001 | **+0.117** [+0.081, +0.155], p < 0.001 |
| `rerank:judge-haiku-5.5/results-2` | `default` | local | `bm25` at `default` | **+22.6** [+15.8, +30.1], p < 0.001 | +3.0 [-0.8, +7.5], p 0.18 | +0.8 [-2.3, +3.8], p 0.69 | **+0.145** [+0.098, +0.195], p < 0.001 | **+0.106** [+0.069, +0.143], p < 0.001 |
| `rerank:judge-haiku-5.5/results-1` | `default` | local | `bm25` at `default` | **+20.3** [+12.8, +27.8], p < 0.001 | -3.0 [-9.0, +3.0], p 0.33 | -5.3 [-10.5, +0.0], p 0.057 | **+0.104** [+0.045, +0.163], p < 0.001 | +0.001 [-0.048, +0.049], p 0.98 |

#### Within a token budget

Recall within the first 1,000, 2,000 and 4,000 estimated tokens (characters / 4) of the text returned, the results read whole and in order: a case counts when the result that first answers it ends within the budget (#575). Context: the estimated tokens of all the text returned per question (each chunk's content); to the first hit: up to and including the first result that answers. In brackets: the 95% interval. Against: the shipped search, the difference in points and the p-value of McNemar's test (mid-p), **bold** when significant.

| configuration | chunking | context tokens / q | tokens to first hit | within 1,000 | within 2,000 | within 4,000 | against | 1,000 | 2,000 | 4,000 |
|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | 3,435 [3,219, 3,656] | 1,472 [1,285, 1,667] | 41.3% [33.1, 49.6] | 72.9% [65.4, 80.5] | 91.7% [87.2, 96.2] | - | - | - | - |
| `content-words` | `default` | 3,312 [3,096, 3,539] | 1,362 [1,181, 1,551] | 43.6% [35.3, 51.9] | 75.9% [68.4, 82.7] | 89.5% [84.2, 94.7] | `bm25` at `default` | +2.3 [-3.0, +7.5], p 0.42 | +3.0 [-2.3, +8.3], p 0.27 | -2.3 [-5.3, +0.0], p 0.12 |
| `clean-tokens` | `default` | 3,500 [3,278, 3,728] | 1,474 [1,274, 1,675] | 42.1% [33.8, 50.4] | 74.4% [66.9, 82.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | +0.8 [-1.5, +3.8], p 0.62 | +1.5 [-2.3, +5.3], p 0.45 | +1.5 [+0.0, +3.8], p 0.25 |
| `stemmed` | `default` | 3,496 [3,288, 3,706] | 1,463 [1,257, 1,682] | 43.6% [35.3, 51.9] | 73.7% [66.2, 81.2] | 88.0% [82.0, 93.2] | `bm25` at `default` | +2.3 [-3.8, +7.5], p 0.45 | +0.8 [-3.8, +5.3], p 0.77 | -3.8 [-8.3, +0.0], p 0.07 |
| `content-words+clean-tokens` | `default` | 3,377 [3,154, 3,611] | 1,419 [1,229, 1,615] | 42.9% [34.6, 51.1] | 72.9% [65.4, 80.5] | 90.2% [85.0, 94.7] | `bm25` at `default` | +1.5 [-3.8, +6.8], p 0.58 | +0.0 [-5.3, +5.3], p 1 | -1.5 [-5.3, +2.3], p 0.45 |
| `content-words+clean-tokens+stemmed` | `default` | 3,511 [3,299, 3,730] | 1,519 [1,319, 1,726] | 39.1% [30.8, 47.4] | 75.2% [67.7, 82.7] | 88.7% [83.5, 94.0] | `bm25` at `default` | -2.3 [-8.3, +4.5], p 0.5 | +2.3 [-3.8, +8.3], p 0.45 | -3.0 [-8.3, +1.5], p 0.23 |
| `identifiers-0.5` | `default` | 3,655 [3,426, 3,888] | 1,496 [1,298, 1,704] | 43.6% [35.3, 51.9] | 69.2% [60.9, 76.7] | 91.0% [85.7, 95.5] | `bm25` at `default` | +2.3 [-2.3, +7.5], p 0.39 | -3.8 [-9.0, +1.5], p 0.18 | -0.8 [-3.8, +2.3], p 0.69 |
| `content-words+identifiers-0.5` | `default` | 3,477 [3,251, 3,710] | 1,466 [1,274, 1,667] | 42.1% [33.8, 50.4] | 71.4% [63.9, 79.0] | 91.0% [85.7, 95.5] | `bm25` at `default` | +0.8 [-5.3, +6.8], p 0.8 | -1.5 [-7.5, +4.5], p 0.63 | -0.8 [-4.5, +3.0], p 0.73 |
| `heading-10` | `default` | 3,439 [3,222, 3,660] | 1,500 [1,312, 1,696] | 39.9% [31.6, 48.1] | 71.4% [63.9, 79.0] | 92.5% [88.0, 97.0] | `bm25` at `default` | -1.5 [-3.8, +0.0], p 0.25 | -1.5 [-3.8, +0.0], p 0.25 | +0.8 [+0.0, +2.3], p 0.5 |
| `proximity-phrase` | `default` | 3,362 [3,150, 3,579] | 1,455 [1,268, 1,654] | 38.4% [30.1, 46.6] | 70.7% [62.4, 78.2] | 88.7% [83.5, 94.0] | `bm25` at `default` | -3.0 [-7.5, +0.8], p 0.18 | -2.3 [-6.0, +1.5], p 0.29 | -3.0 [-6.8, +0.0], p 0.12 |
| `proximity-near-10@0.25` | `default` | 3,382 [3,162, 3,605] | 1,428 [1,245, 1,623] | 41.3% [33.1, 49.6] | 74.4% [66.9, 82.0] | 91.0% [85.7, 95.5] | `bm25` at `default` | +0.0 [-3.8, +3.8], p 1 | +1.5 [-2.3, +5.3], p 0.45 | -0.8 [-3.8, +1.5], p 0.62 |
| `prefix-identifiers` | `default` | 3,320 [3,118, 3,522] | 1,463 [1,275, 1,661] | 42.1% [33.8, 50.4] | 69.2% [60.9, 76.7] | 91.7% [86.5, 96.2] | `bm25` at `default` | +0.8 [-3.8, +5.3], p 0.75 | -3.8 [-9.0, +1.5], p 0.18 | +0.0 [-3.0, +3.0], p 1 |
| `prefix-all` | `default` | 3,444 [3,239, 3,659] | 1,442 [1,256, 1,638] | 42.9% [34.6, 51.1] | 73.7% [66.2, 80.5] | 91.0% [85.7, 95.5] | `bm25` at `default` | +1.5 [-3.8, +6.8], p 0.58 | +0.8 [-4.5, +6.0], p 0.79 | -0.8 [-4.5, +2.3], p 0.69 |
| `split-tokens` | `default` | 3,545 [3,321, 3,780] | 1,444 [1,244, 1,655] | 47.4% [39.1, 55.6] | 70.7% [62.4, 78.2] | 91.0% [85.7, 95.5] | `bm25` at `default` | **+6.0** [+0.8, +12.0], p 0.035 | -2.3 [-7.5, +3.0], p 0.42 | -0.8 [-4.5, +3.0], p 0.73 |
| `split-tokens+identifiers-0` | `default` | 3,448 [3,226, 3,677] | 1,449 [1,251, 1,665] | 46.6% [38.4, 54.9] | 71.4% [63.9, 79.0] | 90.2% [85.0, 94.7] | `bm25` at `default` | +5.3 [+0.0, +11.3], p 0.077 | -1.5 [-6.8, +3.8], p 0.58 | -1.5 [-6.0, +2.3], p 0.51 |
| `prefix-all+split-tokens+identifiers-0` | `default` | 3,475 [3,259, 3,703] | 1,459 [1,262, 1,675] | 46.6% [38.4, 54.9] | 72.2% [64.7, 79.7] | 90.2% [85.0, 94.7] | `bm25` at `default` | +5.3 [+0.0, +11.3], p 0.077 | -0.8 [-6.0, +4.5], p 0.79 | -1.5 [-6.0, +3.0], p 0.55 |
| `prefix-all+split-tokens` | `default` | 3,544 [3,329, 3,771] | 1,480 [1,277, 1,700] | 46.6% [38.4, 54.9] | 71.4% [63.2, 79.0] | 89.5% [84.2, 94.7] | `bm25` at `default` | +5.3 [+0.0, +11.3], p 0.077 | -1.5 [-6.8, +3.8], p 0.61 | -2.3 [-7.5, +2.3], p 0.39 |
| `prefix-all+split-beside` | `default` | 3,532 [3,317, 3,755] | 1,476 [1,275, 1,692] | 45.9% [37.6, 54.1] | 70.7% [62.4, 78.2] | 90.2% [85.0, 94.7] | `bm25` at `default` | +4.5 [-1.5, +10.5], p 0.14 | -2.3 [-8.3, +3.8], p 0.45 | -1.5 [-6.0, +3.0], p 0.55 |
| `prefix-all+split-beside+identifiers-0` | `default` | 3,461 [3,245, 3,687] | 1,477 [1,276, 1,694] | 45.9% [37.6, 54.1] | 71.4% [63.2, 79.0] | 90.2% [85.0, 94.7] | `bm25` at `default` | +4.5 [-1.5, +10.5], p 0.14 | -1.5 [-6.8, +3.8], p 0.61 | -1.5 [-6.0, +3.0], p 0.55 |
| `prefix-all+identifiers-1` | `default` | 3,862 [3,625, 4,109] | 1,466 [1,260, 1,679] | 43.6% [35.3, 51.9] | 70.7% [62.4, 78.2] | 87.2% [81.2, 92.5] | `bm25` at `default` | +2.3 [-3.8, +8.3], p 0.48 | -2.3 [-8.3, +3.8], p 0.48 | -4.5 [-9.8, +0.8], p 0.092 |
| `news-0.8` | `default` | 3,469 [3,252, 3,688] | 1,473 [1,290, 1,666] | 41.3% [33.1, 49.6] | 71.4% [63.9, 79.0] | 91.7% [87.2, 96.2] | `bm25` at `default` | +0.0 [-2.3, +2.3], p 1 | -1.5 [-4.5, +1.5], p 0.38 | +0.0 [+0.0, +0.0], p 1 |
| `content-words+news-0.8` | `default` | 3,342 [3,126, 3,566] | 1,364 [1,185, 1,555] | 43.6% [35.3, 51.9] | 75.2% [67.7, 82.7] | 89.5% [84.2, 94.7] | `bm25` at `default` | +2.3 [-3.0, +7.5], p 0.42 | +2.3 [-3.0, +7.5], p 0.42 | -2.3 [-5.3, +0.0], p 0.12 |
| `rerank:minilm-l6` | `default` | 3,487 [3,290, 3,685] | 1,492 [1,298, 1,700] | 41.3% [33.1, 49.6] | 73.7% [66.2, 81.2] | 90.2% [85.0, 94.7] | `bm25` at `default` | +0.0 [-6.8, +6.8], p 1 | +0.8 [-6.0, +7.5], p 0.83 | -1.5 [-5.3, +2.3], p 0.45 |
| `rerank:minilm-l6+heading` | `default` | 3,561 [3,361, 3,761] | 1,527 [1,341, 1,728] | 36.8% [28.6, 45.1] | 72.2% [64.7, 79.7] | 90.2% [85.0, 94.7] | `bm25` at `default` | -4.5 [-11.3, +2.3], p 0.19 | -0.8 [-7.5, +6.0], p 0.83 | -1.5 [-5.3, +2.3], p 0.45 |
| `rerank:gte-modernbert-base` | `default` | 3,348 [3,141, 3,563] | 1,342 [1,171, 1,521] | 47.4% [39.1, 55.6] | 76.7% [69.2, 83.5] | 94.0% [89.5, 97.7] | `bm25` at `default` | +6.0 [-1.5, +13.5], p 0.14 | +3.8 [-3.8, +11.3], p 0.34 | +2.3 [-2.3, +6.8], p 0.34 |
| `rerank:gte-modernbert-base+heading` | `default` | 3,366 [3,151, 3,582] | 1,434 [1,256, 1,620] | 45.1% [36.8, 53.4] | 72.2% [64.7, 79.7] | 94.0% [89.5, 97.7] | `bm25` at `default` | +3.8 [-3.8, +11.3], p 0.33 | -0.8 [-8.3, +6.8], p 0.85 | +2.3 [-3.0, +7.5], p 0.39 |
| `rerank:bge-reranker-v2-m3` | `default` | 4,795 [4,554, 5,033] | 1,722 [1,480, 1,965] | 42.1% [33.8, 50.4] | 66.2% [57.9, 74.4] | 87.2% [81.2, 92.5] | `bm25` at `default` | +0.8 [-6.0, +7.5], p 0.83 | -6.8 [-15.0, +1.5], p 0.11 | -4.5 [-10.5, +1.5], p 0.14 |
| `rerank:jina-reranker-v3` | `default` | 3,374 [3,154, 3,599] | 1,157 [1,000, 1,322] | 56.4% [48.1, 64.7] | 83.5% [76.7, 89.5] | 95.5% [91.7, 98.5] | `bm25` at `default` | **+15.0** [+7.5, +22.6], p < 0.001 | **+10.5** [+4.5, +17.3], p 0.0015 | +3.8 [-0.8, +8.3], p 0.11 |
| `rerank:judge-haiku-5.5` | `default` | 3,550 [3,349, 3,757] | 1,359 [1,181, 1,545] | 49.6% [41.3, 57.9] | 79.0% [72.2, 85.7] | 94.7% [91.0, 97.7] | `bm25` at `default` | **+8.3** [+1.5, +15.0], p 0.023 | +6.0 [-1.5, +13.5], p 0.12 | +3.0 [-1.5, +7.5], p 0.23 |
| `rerank:gte-modernbert-base@10` | `default` | 3,435 [3,219, 3,656] | 1,273 [1,098, 1,458] | 48.1% [39.9, 57.1] | 79.0% [71.4, 85.7] | 93.2% [88.7, 97.0] | `bm25` at `default` | +6.8 [+0.0, +13.5], p 0.052 | **+6.0** [+1.5, +11.3], p 0.022 | +1.5 [+0.0, +3.8], p 0.25 |
| `rerank:gte-modernbert-base@20` | `default` | 3,434 [3,232, 3,638] | 1,337 [1,159, 1,524] | 46.6% [38.4, 54.9] | 75.9% [68.4, 82.7] | 91.7% [87.2, 96.2] | `bm25` at `default` | +5.3 [-1.5, +12.0], p 0.15 | +3.0 [-3.8, +10.5], p 0.42 | +0.0 [-4.5, +4.5], p 1 |
| `rerank:gte-modernbert-base@50` | `default` | 3,308 [3,090, 3,535] | 1,328 [1,154, 1,511] | 48.1% [39.9, 56.4] | 77.4% [69.9, 84.2] | 91.7% [86.5, 96.2] | `bm25` at `default` | +6.8 [-0.8, +15.0], p 0.11 | +4.5 [-3.0, +12.0], p 0.25 | +0.0 [-4.5, +4.5], p 1 |
| `rerank:gte-modernbert-base+content-words+news-0.8` | `default` | 3,343 [3,132, 3,559] | 1,357 [1,187, 1,534] | 47.4% [39.1, 55.6] | 73.7% [66.2, 81.2] | 94.0% [89.5, 97.7] | `bm25` at `default` | +6.0 [-1.5, +13.5], p 0.12 | +0.8 [-7.5, +9.0], p 0.86 | +2.3 [-1.5, +6.0], p 0.29 |
| `hybrid:bge-small` | `default` | 3,195 [2,992, 3,396] | 1,413 [1,238, 1,599] | 42.9% [34.6, 51.1] | 72.9% [65.4, 80.5] | 89.5% [84.2, 94.7] | `bm25` at `default` | +1.5 [-6.0, +9.0], p 0.7 | +0.0 [-5.3, +5.3], p 1 | -2.3 [-6.0, +1.5], p 0.29 |
| `hybrid:bge-small+query-prefix` | `default` | 3,213 [3,002, 3,418] | 1,433 [1,254, 1,624] | 42.1% [33.8, 50.4] | 73.7% [66.2, 81.2] | 90.2% [85.0, 94.7] | `bm25` at `default` | +0.8 [-6.0, +7.5], p 0.84 | +0.8 [-4.5, +6.8], p 0.8 | -1.5 [-5.3, +2.3], p 0.45 |
| `hybrid:bge-small/rrf-20` | `default` | 3,148 [2,954, 3,345] | 1,391 [1,218, 1,567] | 44.4% [36.1, 52.6] | 74.4% [66.9, 82.0] | 91.0% [85.7, 95.5] | `bm25` at `default` | +3.0 [-4.5, +10.5], p 0.44 | +1.5 [-3.8, +6.8], p 0.61 | -0.8 [-4.5, +3.0], p 0.73 |
| `hybrid:bge-small/convex-0.5` | `default` | 3,065 [2,868, 3,262] | 1,353 [1,190, 1,523] | 45.1% [36.8, 53.4] | 78.2% [70.7, 85.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | +3.8 [-3.0, +10.5], p 0.29 | +5.3 [-0.8, +12.0], p 0.12 | +1.5 [-2.3, +6.0], p 0.51 |
| `hybrid:bge-small+query-prefix/convex-0.5` | `default` | 3,072 [2,868, 3,275] | 1,353 [1,184, 1,529] | 45.9% [37.6, 54.1] | 79.0% [71.4, 85.7] | 92.5% [88.0, 96.2] | `bm25` at `default` | +4.5 [-2.3, +12.0], p 0.23 | +6.0 [+0.0, +12.0], p 0.064 | +0.8 [-3.0, +4.5], p 0.73 |
| `dense:bge-small` | `default` | 2,855 [2,644, 3,069] | 1,274 [1,126, 1,428] | 39.1% [30.8, 47.4] | 75.2% [67.7, 82.7] | 88.7% [83.5, 94.0] | `bm25` at `default` | -2.3 [-11.3, +6.8], p 0.63 | +2.3 [-4.5, +9.0], p 0.52 | -3.0 [-9.0, +3.0], p 0.33 |
| `dense:bge-small+query-prefix` | `default` | 2,909 [2,701, 3,116] | 1,353 [1,169, 1,550] | 44.4% [36.1, 53.4] | 75.2% [67.7, 82.7] | 88.0% [82.0, 93.2] | `bm25` at `default` | +3.0 [-5.3, +11.3], p 0.49 | +2.3 [-4.5, +9.0], p 0.52 | -3.8 [-9.8, +2.3], p 0.21 |
| `prefix-all+split-beside/hybrid:bge-small+query-prefix/convex-0.5` | `default` | 3,128 [2,923, 3,337] | 1,355 [1,185, 1,532] | 48.1% [39.9, 56.4] | 78.2% [70.7, 85.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | +6.8 [+0.0, +13.5], p 0.064 | +5.3 [-0.8, +11.3], p 0.096 | +1.5 [-2.3, +5.3], p 0.45 |
| `prefix-all+split-beside/rerank:gte-modernbert-base` | `default` | 3,432 [3,219, 3,654] | 1,369 [1,191, 1,558] | 47.4% [39.1, 55.6] | 74.4% [66.9, 82.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | +6.0 [-1.5, +13.5], p 0.12 | +1.5 [-6.0, +9.0], p 0.7 | +1.5 [-3.0, +6.0], p 0.55 |
| `hybrid:bge-small-cpu/depth-10` | `default` | 3,150 [2,952, 3,348] | 1,329 [1,161, 1,508] | 45.9% [37.6, 54.1] | 79.0% [71.4, 85.7] | 91.7% [86.5, 96.2] | `bm25` at `default` | +4.5 [-2.3, +11.3], p 0.21 | **+6.0** [+0.8, +11.3], p 0.035 | +0.0 [-4.5, +4.5], p 1 |
| `hybrid:bge-small-cpu/depth-20` | `default` | 3,106 [2,904, 3,307] | 1,288 [1,126, 1,458] | 48.1% [39.9, 56.4] | 80.5% [73.7, 87.2] | 93.2% [88.7, 97.0] | `bm25` at `default` | +6.8 [+0.0, +14.3], p 0.076 | **+7.5** [+2.2, +13.5], p 0.013 | +1.5 [-2.3, +5.3], p 0.45 |
| `hybrid:bge-small-cpu/depth-30` | `default` | 3,086 [2,886, 3,282] | 1,292 [1,124, 1,472] | 48.9% [40.6, 57.1] | 79.0% [71.4, 85.7] | 92.5% [88.0, 96.2] | `bm25` at `default` | +7.5 [+0.7, +15.0], p 0.052 | **+6.0** [+0.0, +12.0], p 0.049 | +0.8 [-3.0, +4.5], p 0.73 |
| `hybrid:bge-small-cpu` | `default` | 3,074 [2,874, 3,275] | 1,302 [1,134, 1,479] | 48.9% [40.6, 57.1] | 78.2% [70.7, 85.0] | 92.5% [88.0, 96.3] | `bm25` at `default` | **+7.5** [+0.8, +15.0], p 0.043 | +5.3 [+0.0, +11.3], p 0.077 | +0.8 [-3.0, +4.5], p 0.73 |
| `hybrid:bge-small-cpu/depth-75` | `default` | 3,073 [2,878, 3,271] | 1,342 [1,177, 1,517] | 48.1% [39.9, 56.4] | 76.7% [69.2, 83.5] | 93.2% [88.7, 97.0] | `bm25` at `default` | +6.8 [+0.0, +14.3], p 0.076 | +3.8 [-2.3, +9.8], p 0.24 | +1.5 [-2.3, +6.0], p 0.51 |
| `hybrid:bge-small-cpu/depth-100` | `default` | 3,130 [2,935, 3,330] | 1,354 [1,191, 1,527] | 48.1% [39.9, 56.4] | 75.2% [67.7, 82.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | +6.8 [+0.0, +14.3], p 0.076 | +2.3 [-3.8, +8.3], p 0.48 | +1.5 [-2.3, +6.0], p 0.51 |
| `hybrid:bge-small-cpu/depth-200` | `default` | 3,148 [2,952, 3,349] | 1,366 [1,203, 1,539] | 48.9% [40.6, 57.1] | 75.2% [67.7, 82.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | **+7.5** [+0.8, +15.0], p 0.043 | +2.3 [-3.8, +8.3], p 0.48 | +1.5 [-2.3, +6.0], p 0.51 |
| `hybrid:bge-small-cpu/convex-0.3` | `default` | 3,283 [3,084, 3,482] | 1,382 [1,201, 1,573] | 46.6% [38.4, 54.9] | 75.9% [68.4, 82.7] | 91.0% [85.7, 95.5] | `bm25` at `default` | +5.3 [-1.5, +12.0], p 0.13 | +3.0 [-2.3, +8.3], p 0.3 | -0.8 [-4.5, +3.0], p 0.73 |
| `hybrid:bge-small-cpu/convex-0.7` | `default` | 2,979 [2,774, 3,183] | 1,335 [1,169, 1,511] | 45.1% [36.8, 54.1] | 77.4% [69.9, 84.2] | 93.2% [88.7, 97.0] | `bm25` at `default` | +3.8 [-4.5, +12.0], p 0.38 | +4.5 [-2.3, +11.3], p 0.19 | +1.5 [-2.3, +6.0], p 0.51 |
| `hybrid:arctic-embed-xs/convex-0.3` | `default` | 3,199 [2,999, 3,406] | 1,358 [1,179, 1,546] | 51.1% [42.9, 59.4] | 78.2% [70.7, 85.0] | 92.5% [88.0, 97.0] | `bm25` at `default` | **+9.8** [+3.0, +16.5], p 0.0066 | +5.3 [+0.0, +11.3], p 0.077 | +0.8 [-3.8, +5.3], p 0.75 |
| `hybrid:arctic-embed-xs` | `default` | 2,885 [2,691, 3,081] | 1,246 [1,075, 1,423] | 50.4% [42.1, 58.7] | 83.5% [76.7, 89.5] | 91.7% [86.5, 96.2] | `bm25` at `default` | **+9.0** [+1.5, +17.3], p 0.029 | **+10.5** [+3.8, +17.3], p 0.0026 | +0.0 [-5.3, +5.3], p 1 |
| `hybrid:arctic-embed-xs/convex-0.7` | `default` | 2,641 [2,436, 2,851] | 1,230 [1,064, 1,403] | 49.6% [41.3, 57.9] | 77.4% [69.9, 84.2] | 89.5% [84.2, 94.7] | `bm25` at `default` | +8.3 [-0.8, +17.3], p 0.081 | +4.5 [-3.0, +12.0], p 0.23 | -2.3 [-8.3, +3.8], p 0.45 |
| `hybrid:arctic-embed-s/convex-0.3` | `default` | 3,285 [3,081, 3,492] | 1,401 [1,208, 1,604] | 45.1% [36.8, 53.4] | 76.7% [69.2, 83.5] | 91.0% [85.7, 95.5] | `bm25` at `default` | +3.8 [-3.8, +11.3], p 0.33 | +3.8 [-1.5, +9.0], p 0.18 | -0.8 [-6.0, +4.5], p 0.79 |
| `hybrid:arctic-embed-s` | `default` | 3,038 [2,817, 3,274] | 1,290 [1,111, 1,475] | 46.6% [38.4, 54.9] | 77.4% [69.9, 84.2] | 90.2% [85.0, 94.7] | `bm25` at `default` | +5.3 [-3.0, +13.5], p 0.22 | +4.5 [-2.3, +11.3], p 0.19 | -1.5 [-6.0, +3.0], p 0.55 |
| `hybrid:arctic-embed-s/convex-0.7` | `default` | 2,732 [2,514, 2,962] | 1,172 [1,007, 1,346] | 53.4% [45.1, 61.7] | 79.0% [72.2, 85.7] | 88.7% [83.5, 94.0] | `bm25` at `default` | **+12.0** [+2.3, +21.8], p 0.019 | +6.0 [-1.5, +13.5], p 0.12 | -3.0 [-9.0, +3.0], p 0.33 |
| `hybrid:nomic-embed-v1.5/convex-0.3` | `default` | 3,152 [2,945, 3,369] | 1,358 [1,188, 1,542] | 45.1% [36.8, 53.4] | 78.2% [70.7, 85.0] | 92.5% [88.0, 97.0] | `bm25` at `default` | +3.8 [-2.3, +10.5], p 0.26 | +5.3 [-0.8, +11.3], p 0.096 | +0.8 [-3.0, +4.5], p 0.73 |
| `hybrid:nomic-embed-v1.5` | `default` | 2,851 [2,666, 3,041] | 1,298 [1,132, 1,474] | 45.9% [37.6, 54.1] | 78.2% [70.7, 85.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | +4.5 [-3.0, +12.0], p 0.26 | +5.3 [-1.5, +12.0], p 0.15 | +1.5 [-3.0, +6.0], p 0.51 |
| `hybrid:nomic-embed-v1.5/convex-0.7` | `default` | 2,614 [2,432, 2,797] | 1,224 [1,072, 1,389] | 46.6% [38.4, 54.9] | 82.0% [75.2, 88.0] | 92.5% [88.0, 97.0] | `bm25` at `default` | +5.3 [-3.0, +13.5], p 0.23 | **+9.0** [+2.3, +16.5], p 0.015 | +0.8 [-3.8, +5.3], p 0.75 |
| `dense:bge-small-cpu` | `default` | 2,898 [2,698, 3,100] | 1,308 [1,142, 1,480] | 46.6% [38.4, 55.6] | 74.4% [66.9, 82.0] | 88.0% [82.0, 93.2] | `bm25` at `default` | +5.3 [-3.8, +14.3], p 0.26 | +1.5 [-5.3, +8.3], p 0.66 | -3.8 [-9.8, +1.5], p 0.21 |
| `dense:arctic-embed-xs` | `default` | 2,428 [2,229, 2,637] | 1,121 [963, 1,284] | 48.1% [39.9, 56.4] | 75.9% [68.4, 83.5] | 84.2% [78.2, 90.2] | `bm25` at `default` | +6.8 [-3.8, +17.3], p 0.21 | +3.0 [-5.3, +11.3], p 0.47 | **-7.5** [-14.3, -0.8], p 0.035 |
| `dense:arctic-embed-s` | `default` | 2,574 [2,357, 2,802] | 1,043 [891, 1,210] | 53.4% [45.1, 61.7] | 75.2% [67.7, 82.7] | 83.5% [76.7, 89.5] | `bm25` at `default` | **+12.0** [+2.3, +21.8], p 0.019 | +2.3 [-5.3, +9.8], p 0.57 | **-8.3** [-15.0, -1.5], p 0.023 |
| `dense:nomic-embed-v1.5` | `default` | 2,461 [2,298, 2,630] | 1,182 [1,041, 1,334] | 44.4% [36.1, 52.6] | 79.7% [72.9, 86.5] | 89.5% [84.2, 94.7] | `bm25` at `default` | +3.0 [-6.0, +12.8], p 0.53 | +6.8 [-0.8, +14.3], p 0.076 | -2.3 [-8.3, +3.0], p 0.45 |
| `one-chunk-per-result` | `default` | 3,435 [3,219, 3,656] | 663 [543, 792] | 80.5% [73.7, 87.2] | 90.2% [85.0, 94.7] | 95.5% [91.7, 98.5] | `bm25` at `default` | **+39.1** [+30.8, +48.1], p < 0.001 | **+17.3** [+10.5, +24.1], p < 0.001 | **+3.8** [+0.8, +7.5], p 0.031 |
| `results-5` | `default` | 1,626 [1,504, 1,753] | 899 [771, 1,035] | 60.2% [51.9, 68.4] | 82.0% [75.2, 88.0] | 88.7% [83.5, 94.0] | `bm25` at `default` | **+18.8** [+12.0, +25.6], p < 0.001 | **+9.0** [+3.0, +15.0], p 0.0044 | -3.0 [-7.5, +1.5], p 0.23 |
| `results-3` | `default` | 950 [867, 1,036] | 663 [556, 784] | 70.7% [63.2, 78.2] | 80.5% [73.7, 87.2] | 82.7% [75.9, 88.7] | `bm25` at `default` | **+29.3** [+21.8, +37.6], p < 0.001 | +7.5 [+0.0, +15.0], p 0.052 | **-9.0** [-15.8, -3.0], p 0.0072 |
| `results-2` | `default` | 650 [588, 719] | 494 [412, 590] | 70.7% [62.4, 78.2] | 72.2% [64.7, 79.7] | 73.7% [66.2, 81.2] | `bm25` at `default` | **+29.3** [+20.3, +38.4], p < 0.001 | -0.8 [-9.0, +7.5], p 0.86 | **-18.1** [-25.6, -10.5], p < 0.001 |
| `results-1` | `default` | 305 [269, 342] | 321 [267, 381] | 54.1% [45.9, 62.4] | 54.9% [46.6, 63.2] | 54.9% [46.6, 63.2] | `bm25` at `default` | **+12.8** [+3.0, +22.6], p 0.013 | **-18.1** [-27.8, -8.3], p < 0.001 | **-36.8** [-45.9, -27.8], p < 0.001 |
| `score-0.5` | `default` | 2,683 [2,421, 2,946] | 1,200 [1,027, 1,380] | 54.1% [45.9, 62.4] | 79.0% [71.4, 85.7] | 92.5% [88.0, 97.0] | `bm25` at `default` | **+12.8** [+7.5, +18.8], p < 0.001 | **+6.0** [+2.3, +10.5], p 0.0039 | +0.8 [-1.5, +3.8], p 0.62 |
| `score-0.6` | `default` | 2,147 [1,876, 2,428] | 1,044 [874, 1,230] | 59.4% [50.4, 67.7] | 77.4% [69.9, 84.2] | 89.5% [84.2, 94.7] | `bm25` at `default` | **+18.1** [+11.3, +25.6], p < 0.001 | +4.5 [+0.0, +9.8], p 0.092 | -2.3 [-6.0, +1.5], p 0.29 |
| `score-0.7` | `default` | 1,581 [1,344, 1,834] | 867 [710, 1,042] | 66.2% [57.9, 74.4] | 79.7% [72.9, 86.5] | 86.5% [80.5, 91.7] | `bm25` at `default` | **+24.8** [+17.3, +33.1], p < 0.001 | **+6.8** [+0.8, +12.8], p 0.031 | -5.3 [-10.5, +0.0], p 0.057 |
| `budget-3000` | `default` | 2,436 [2,355, 2,511] | 1,180 [1,043, 1,314] | 45.9% [37.6, 54.1] | 76.7% [69.2, 83.5] | 92.5% [88.0, 96.2] | `bm25` at `default` | **+4.5** [+1.5, +8.3], p 0.016 | +3.8 [+0.0, +7.5], p 0.07 | +0.8 [-3.0, +4.5], p 0.73 |
| `budget-2000` | `default` | 1,660 [1,612, 1,706] | 904 [812, 999] | 55.6% [47.4, 63.9] | 90.2% [85.0, 94.7] | 90.2% [85.0, 94.7] | `bm25` at `default` | **+14.3** [+9.0, +20.3], p < 0.001 | **+17.3** [+10.5, +24.1], p < 0.001 | -1.5 [-6.0, +3.0], p 0.55 |
| `budget-1000` | `default` | 755 [719, 790] | 526 [478, 575] | 80.5% [73.7, 87.2] | 81.2% [74.4, 87.2] | 81.2% [74.4, 87.2] | `bm25` at `default` | **+39.1** [+30.8, +48.1], p < 0.001 | **+8.3** [+1.5, +15.0], p 0.023 | **-10.5** [-16.5, -4.5], p 0.0015 |
| `rerank:gte-modernbert-base/results-5` | `default` | 1,659 [1,527, 1,793] | 874 [754, 1,004] | 69.2% [60.9, 76.7] | 88.0% [82.0, 93.2] | 95.5% [91.7, 98.5] | `bm25` at `default` | **+27.8** [+19.6, +36.8], p < 0.001 | **+15.0** [+8.3, +21.8], p < 0.001 | +3.8 [+0.0, +7.5], p 0.07 |
| `rerank:gte-modernbert-base/results-3` | `default` | 971 [878, 1,067] | 640 [546, 739] | 75.2% [67.7, 82.7] | 90.2% [85.0, 94.7] | 92.5% [88.0, 96.2] | `bm25` at `default` | **+33.8** [+24.8, +42.9], p < 0.001 | **+17.3** [+9.8, +24.8], p < 0.001 | +0.8 [-4.5, +5.3], p 0.77 |
| `rerank:gte-modernbert-base/results-2` | `default` | 651 [579, 727] | 516 [441, 597] | 79.0% [71.4, 85.7] | 88.7% [82.7, 94.0] | 89.5% [84.2, 94.7] | `bm25` at `default` | **+37.6** [+28.6, +47.4], p < 0.001 | **+15.8** [+7.5, +24.1], p < 0.001 | -2.3 [-8.3, +3.0], p 0.45 |
| `rerank:gte-modernbert-base/results-1` | `default` | 322 [272, 379] | 362 [296, 439] | 72.2% [64.7, 79.7] | 75.2% [67.7, 82.7] | 75.9% [68.4, 82.7] | `bm25` at `default` | **+30.8** [+20.3, +41.3], p < 0.001 | +2.3 [-7.5, +12.0], p 0.66 | **-15.8** [-24.1, -8.3], p < 0.001 |
| `rerank:gte-modernbert-base/budget-2000` | `default` | 1,714 [1,665, 1,760] | 906 [810, 1,006] | 55.6% [47.4, 63.9] | 94.7% [91.0, 97.7] | 95.5% [91.7, 98.5] | `bm25` at `default` | **+14.3** [+6.0, +22.6], p 0.0017 | **+21.8** [+14.3, +29.3], p < 0.001 | +3.8 [-0.8, +8.3], p 0.11 |
| `rerank:gte-modernbert-base/budget-1000` | `default` | 783 [741, 828] | 558 [498, 624] | 86.5% [80.5, 91.7] | 89.5% [84.2, 94.0] | 90.2% [85.0, 94.7] | `bm25` at `default` | **+45.1** [+36.1, +54.1], p < 0.001 | **+16.5** [+8.3, +24.8], p < 0.001 | -1.5 [-6.8, +3.8], p 0.61 |
| `rerank:bge-reranker-v2-m3/results-5` | `default` | 2,547 [2,383, 2,712] | 1,164 [1,009, 1,330] | 53.4% [45.1, 61.7] | 78.2% [70.7, 85.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | **+12.0** [+3.8, +20.3], p 0.006 | +5.3 [-2.3, +12.8], p 0.17 | +1.5 [-3.8, +6.8], p 0.61 |
| `rerank:bge-reranker-v2-m3/results-3` | `default` | 1,551 [1,427, 1,675] | 810 [699, 926] | 62.4% [54.1, 70.7] | 87.2% [81.2, 92.5] | 91.0% [85.7, 95.5] | `bm25` at `default` | **+21.1** [+12.0, +30.1], p < 0.001 | **+14.3** [+6.8, +21.8], p < 0.001 | -0.8 [-6.8, +5.3], p 0.81 |
| `rerank:bge-reranker-v2-m3/results-1` | `default` | 479 [421, 541] | 409 [336, 493] | 67.7% [59.4, 75.2] | 72.2% [64.7, 79.7] | 72.9% [65.4, 80.5] | `bm25` at `default` | **+26.3** [+15.8, +36.1], p < 0.001 | -0.8 [-10.5, +9.0], p 0.88 | **-18.8** [-27.1, -10.5], p < 0.001 |
| `rerank:minilm-l6/results-5` | `default` | 1,733 [1,614, 1,856] | 933 [810, 1,066] | 57.9% [49.6, 66.2] | 85.0% [79.0, 91.0] | 90.2% [85.0, 94.7] | `bm25` at `default` | **+16.5** [+7.5, +25.6], p < 0.001 | **+12.0** [+5.3, +18.8], p < 0.001 | -1.5 [-6.0, +3.0], p 0.55 |
| `rerank:minilm-l6/results-3` | `default` | 1,030 [941, 1,123] | 635 [552, 728] | 69.9% [61.7, 77.4] | 84.2% [77.4, 90.2] | 85.7% [79.7, 91.7] | `bm25` at `default` | **+28.6** [+19.6, +38.4], p < 0.001 | **+11.3** [+3.0, +19.6], p 0.007 | **-6.0** [-12.0, +0.0], p 0.049 |
| `rerank:minilm-l6/results-1` | `default` | 319 [276, 368] | 329 [264, 414] | 60.9% [52.6, 69.2] | 62.4% [54.1, 70.7] | 63.2% [54.9, 71.4] | `bm25` at `default` | **+19.6** [+9.0, +30.1], p < 0.001 | -10.5 [-21.1, +0.0], p 0.053 | **-28.6** [-36.8, -20.3], p < 0.001 |
| `rerank:jina-reranker-v3/results-5` | `default` | 1,740 [1,598, 1,883] | 831 [723, 946] | 71.4% [63.2, 79.0] | 91.0% [85.7, 95.5] | 97.7% [94.7, 100.0] | `bm25` at `default` | **+30.1** [+21.8, +38.4], p < 0.001 | **+18.1** [+11.3, +25.6], p < 0.001 | **+6.0** [+2.3, +10.5], p 0.0039 |
| `rerank:jina-reranker-v3/results-3` | `default` | 1,058 [955, 1,166] | 643 [552, 742] | 78.2% [70.7, 85.0] | 93.2% [88.7, 97.0] | 96.2% [92.5, 99.2] | `bm25` at `default` | **+36.8** [+28.6, +45.9], p < 0.001 | **+20.3** [+13.5, +27.1], p < 0.001 | **+4.5** [+0.8, +9.0], p 0.039 |
| `rerank:jina-reranker-v3/results-2` | `default` | 683 [606, 764] | 486 [420, 558] | 85.0% [79.0, 91.0] | 92.5% [88.0, 97.0] | 93.2% [88.7, 97.0] | `bm25` at `default` | **+43.6** [+34.6, +52.6], p < 0.001 | **+19.6** [+12.0, +27.1], p < 0.001 | +1.5 [-3.8, +6.8], p 0.58 |
| `rerank:jina-reranker-v3/results-1` | `default` | 317 [276, 360] | 335 [288, 385] | 79.7% [72.9, 86.5] | 82.0% [75.2, 88.0] | 82.0% [75.2, 88.0] | `bm25` at `default` | **+38.4** [+28.6, +48.1], p < 0.001 | **+9.0** [+0.8, +17.3], p 0.041 | **-9.8** [-17.3, -2.3], p 0.013 |
| `rerank:judge-haiku-5.5/results-5` | `default` | 1,758 [1,637, 1,880] | 894 [782, 1,012] | 64.7% [56.4, 72.9] | 89.5% [84.2, 94.7] | 97.7% [94.7, 100.0] | `bm25` at `default` | **+23.3** [+15.0, +31.6], p < 0.001 | **+16.5** [+9.0, +24.1], p < 0.001 | **+6.0** [+2.3, +10.5], p 0.0039 |
| `rerank:judge-haiku-5.5/results-3` | `default` | 1,072 [980, 1,168] | 676 [591, 768] | 79.7% [72.9, 86.5] | 95.5% [91.7, 98.5] | 97.7% [94.7, 100.0] | `bm25` at `default` | **+38.4** [+30.1, +46.6], p < 0.001 | **+22.6** [+15.0, +30.1], p < 0.001 | **+6.0** [+2.3, +10.5], p 0.0039 |
| `rerank:judge-haiku-5.5/results-2` | `default` | 726 [654, 803] | 512 [441, 593] | 88.7% [82.7, 94.0] | 94.7% [91.0, 98.5] | 96.2% [92.5, 99.2] | `bm25` at `default` | **+47.4** [+38.4, +56.4], p < 0.001 | **+21.8** [+14.3, +29.3], p < 0.001 | +4.5 [+0.0, +9.0], p 0.065 |
| `rerank:judge-haiku-5.5/results-1` | `default` | 405 [350, 466] | 412 [344, 488] | 85.0% [79.0, 91.0] | 88.7% [83.5, 94.0] | 90.2% [85.0, 94.7] | `bm25` at `default` | **+43.6** [+34.6, +52.6], p < 0.001 | **+15.8** [+7.5, +23.3], p < 0.001 | -1.5 [-8.3, +4.5], p 0.65 |
<!-- /bench -->

## The larger held-out part, every table

The run of #746 above: 341 held-out cases, 313 of them answerable, each variant against the
shipped search (`prefix-all+split-beside`).

<!-- bench:retrieval-variants-lexical -->
#### Every configuration

| configuration | chunking | budget | status | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 | wrong version | unanswerable clean / no answer | answerable empty | p50 ms | p95 ms | tokens/q | USD/1000q | index s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `prefix-all+split-beside` | `default` | none | ran | 77.6% [72.8, 82.1] | 93.6% [90.7, 96.2] | 94.9% [92.3, 97.1] | 0.845 [0.810, 0.877] | 0.813 [0.780, 0.844] | 0 | 100.0% / 0.0% | 0.0% | 7.4 | 13.1 | 0 | 0.0000 | - |
| `bm25` | `default` | none | ran | 68.4% [63.3, 73.5] | 90.7% [87.2, 93.9] | 92.3% [89.1, 95.2] | 0.779 [0.739, 0.816] | 0.760 [0.723, 0.794] | 0 | 100.0% / 0.0% | 0.0% | 3.6 | 6.5 | 0 | 0.0000 | - |
| `content-words` | `default` | none | ran | 70.9% [65.8, 76.0] | 91.0% [87.5, 93.9] | 92.3% [89.1, 95.2] | 0.798 [0.760, 0.834] | 0.771 [0.735, 0.804] | 0 | 100.0% / 0.0% | 0.0% | 1.6 | 2.8 | 0 | 0.0000 | - |
| `clean-tokens` | `default` | none | ran | 71.2% [66.1, 76.4] | 92.0% [88.8, 94.9] | 93.3% [90.4, 95.9] | 0.796 [0.757, 0.833] | 0.771 [0.735, 0.805] | 0 | 100.0% / 0.0% | 0.0% | 3.8 | 6.6 | 0 | 0.0000 | - |
| `stemmed` | `default` | none | ran | 73.2% [68.0, 78.0] | 90.7% [87.2, 93.9] | 92.0% [88.8, 94.9] | 0.805 [0.766, 0.842] | 0.774 [0.739, 0.808] | 0 | 100.0% / 0.0% | 0.0% | 4.2 | 7.2 | 0 | 0.0000 | - |
| `content-words+clean-tokens` | `default` | none | ran | 73.2% [68.0, 78.0] | 92.0% [88.8, 94.9] | 93.0% [90.1, 95.5] | 0.809 [0.771, 0.846] | 0.779 [0.744, 0.814] | 0 | 100.0% / 0.0% | 0.0% | 1.8 | 3.1 | 0 | 0.0000 | - |
| `content-words+clean-tokens+stemmed` | `default` | none | ran | 77.0% [72.2, 81.5] | 93.3% [90.4, 95.9] | 94.2% [91.4, 96.8] | 0.835 [0.799, 0.870] | 0.799 [0.765, 0.831] | 0 | 100.0% / 0.0% | 0.0% | 1.9 | 3.2 | 0 | 0.0000 | - |
| `identifiers-0.5` | `default` | none | ran | 72.8% [67.7, 77.6] | 91.7% [88.5, 94.6] | 93.0% [90.1, 95.5] | 0.808 [0.770, 0.844] | 0.780 [0.745, 0.814] | 0 | 100.0% / 0.0% | 0.0% | 3.7 | 6.4 | 0 | 0.0000 | - |
| `content-words+identifiers-0.5` | `default` | none | ran | 72.8% [67.7, 77.6] | 92.0% [88.8, 94.9] | 93.6% [90.7, 96.2] | 0.814 [0.777, 0.849] | 0.787 [0.752, 0.820] | 0 | 100.0% / 0.0% | 0.0% | 1.6 | 2.9 | 0 | 0.0000 | - |
| `heading-10` | `default` | none | ran | 67.7% [62.6, 72.8] | 91.0% [87.5, 94.2] | 92.3% [89.1, 95.2] | 0.777 [0.738, 0.815] | 0.759 [0.723, 0.793] | 0 | 100.0% / 0.0% | 0.0% | 3.7 | 6.5 | 0 | 0.0000 | - |
| `proximity-phrase` | `default` | none | ran | 68.4% [62.9, 73.5] | 89.5% [85.9, 92.7] | 91.4% [88.2, 94.2] | 0.772 [0.732, 0.810] | 0.755 [0.718, 0.790] | 0 | 100.0% / 0.0% | 0.0% | 4.7 | 7.9 | 0 | 0.0000 | - |
| `proximity-near-10@0.25` | `default` | none | ran | 69.7% [64.5, 74.8] | 90.4% [86.9, 93.6] | 92.7% [89.5, 95.5] | 0.787 [0.747, 0.824] | 0.764 [0.728, 0.799] | 0 | 100.0% / 0.0% | 0.0% | 5.1 | 8.3 | 0 | 0.0000 | - |
| `prefix-identifiers` | `default` | none | ran | 71.6% [66.5, 76.4] | 90.7% [87.2, 93.9] | 92.0% [88.8, 94.9] | 0.795 [0.756, 0.832] | 0.766 [0.730, 0.801] | 0 | 100.0% / 0.0% | 0.0% | 3.8 | 6.7 | 0 | 0.0000 | - |
| `prefix-all` | `default` | none | ran | 76.0% [71.2, 80.5] | 91.7% [88.5, 94.6] | 92.7% [89.5, 95.5] | 0.826 [0.788, 0.861] | 0.797 [0.762, 0.831] | 0 | 100.0% / 0.0% | 0.0% | 7.3 | 13.0 | 0 | 0.0000 | - |
| `split-tokens` | `default` | none | ran | 75.4% [70.6, 80.2] | 91.4% [88.2, 94.2] | 93.0% [90.1, 95.5] | 0.822 [0.784, 0.858] | 0.792 [0.756, 0.825] | 0 | 100.0% / 0.0% | 0.0% | 3.7 | 6.5 | 0 | 0.0000 | - |
| `split-tokens+identifiers-0` | `default` | none | ran | 76.0% [71.2, 80.5] | 91.0% [87.9, 94.2] | 92.7% [89.5, 95.5] | 0.823 [0.785, 0.860] | 0.791 [0.755, 0.825] | 0 | 100.0% / 0.0% | 0.0% | 3.9 | 6.7 | 0 | 0.0000 | - |
| `prefix-all+split-tokens+identifiers-0` | `default` | none | ran | 78.0% [73.2, 82.4] | 93.3% [90.4, 95.9] | 94.9% [92.3, 97.1] | 0.846 [0.810, 0.878] | 0.813 [0.780, 0.844] | 0 | 100.0% / 0.0% | 0.0% | 6.5 | 11.3 | 0 | 0.0000 | - |
| `prefix-all+split-tokens` | `default` | none | ran | 77.6% [72.8, 82.1] | 93.6% [90.7, 96.2] | 94.9% [92.3, 97.1] | 0.845 [0.810, 0.878] | 0.813 [0.779, 0.844] | 0 | 100.0% / 0.0% | 0.0% | 6.3 | 10.6 | 0 | 0.0000 | - |
| `prefix-all+split-beside+identifiers-0` | `default` | none | ran | 77.6% [72.8, 82.1] | 93.0% [90.1, 95.5] | 94.9% [92.3, 97.1] | 0.845 [0.809, 0.877] | 0.812 [0.779, 0.844] | 0 | 100.0% / 0.0% | 0.0% | 6.8 | 12.0 | 0 | 0.0000 | - |
| `prefix-all+identifiers-1` | `default` | none | ran | 75.7% [70.9, 80.5] | 92.0% [88.8, 94.9] | 92.7% [89.5, 95.5] | 0.824 [0.787, 0.860] | 0.792 [0.757, 0.826] | 0 | 100.0% / 0.0% | 0.0% | 6.9 | 11.3 | 0 | 0.0000 | - |
| `prefix-all+split-beside+content-words` | `default` | none | ran | 77.0% [72.2, 81.5] | 93.3% [90.4, 95.9] | 94.6% [92.0, 96.8] | 0.840 [0.804, 0.873] | 0.808 [0.775, 0.840] | 0 | 100.0% / 0.0% | 0.0% | 4.1 | 8.1 | 0 | 0.0000 | - |
| `prefix-all+split-beside+stemmed` | `default` | none | ran | 77.6% [72.8, 82.1] | 92.7% [89.5, 95.2] | 93.9% [91.0, 96.5] | 0.843 [0.806, 0.876] | 0.804 [0.770, 0.836] | 0 | 100.0% / 0.0% | 0.0% | 7.3 | 13.0 | 0 | 0.0000 | - |
| `prefix-all+split-beside+identifiers-0.5` | `default` | none | ran | 76.7% [71.9, 81.2] | 93.0% [90.1, 95.5] | 94.2% [91.4, 96.8] | 0.835 [0.799, 0.868] | 0.803 [0.769, 0.835] | 0 | 100.0% / 0.0% | 0.0% | 6.9 | 11.9 | 0 | 0.0000 | - |
| `prefix-all+split-beside+news-0.8` | `default` | none | ran | 77.6% [72.8, 82.1] | 93.6% [90.7, 96.2] | 94.9% [92.3, 97.1] | 0.845 [0.810, 0.878] | 0.813 [0.781, 0.845] | 0 | 100.0% / 0.0% | 0.0% | 6.8 | 11.9 | 0 | 0.0000 | - |
| `prefix-all+split-beside+content-words+news-0.8` | `default` | none | ran | 77.3% [72.5, 81.8] | 93.0% [90.1, 95.5] | 94.6% [92.0, 96.8] | 0.841 [0.806, 0.874] | 0.810 [0.776, 0.841] | 0 | 100.0% / 0.0% | 0.0% | 4.2 | 8.1 | 0 | 0.0000 | - |
| `news-0.8` | `default` | none | ran | 69.7% [64.5, 74.8] | 91.0% [87.5, 94.2] | 92.7% [89.5, 95.5] | 0.786 [0.746, 0.823] | 0.765 [0.728, 0.799] | 0 | 100.0% / 0.0% | 0.0% | 3.7 | 6.4 | 0 | 0.0000 | - |
| `content-words+news-0.8` | `default` | none | ran | 71.9% [66.8, 76.7] | 91.0% [87.5, 93.9] | 92.3% [89.1, 95.2] | 0.804 [0.766, 0.840] | 0.774 [0.739, 0.807] | 0 | 100.0% / 0.0% | 0.0% | 1.7 | 3.0 | 0 | 0.0000 | - |

In brackets: the 95% interval, a percentile bootstrap over the cases (10,000 resamples, seed 489).

#### Against the shipped search

Each result against its budget's default, on the answerable cases both answered: the difference (recall@k in points, MRR and nDCG@10 as scores), its paired bootstrap interval in brackets, and the p-value of McNemar's test (mid-p) for recall@k or of a sign-flip permutation test for MRR and nDCG@10. **Bold**: significant at 5%.

| configuration | chunking | budget | against | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | none | `prefix-all+split-beside` at `default` | **-9.3** [-13.4, -5.4], p < 0.001 | **-2.9** [-5.4, -0.6], p 0.021 | **-2.6** [-4.8, -0.6], p 0.022 | **-0.066** [-0.091, -0.041], p < 0.001 | **-0.053** [-0.073, -0.034], p < 0.001 |
| `content-words` | `default` | none | `prefix-all+split-beside` at `default` | **-6.7** [-10.5, -2.9], p < 0.001 | **-2.6** [-5.1, -0.3], p 0.035 | **-2.6** [-4.5, -0.6], p 0.012 | **-0.047** [-0.072, -0.023], p < 0.001 | **-0.042** [-0.062, -0.023], p < 0.001 |
| `clean-tokens` | `default` | none | `prefix-all+split-beside` at `default` | **-6.4** [-9.6, -3.2], p < 0.001 | -1.6 [-3.8, +0.6], p 0.18 | -1.6 [-3.8, +0.3], p 0.15 | **-0.049** [-0.071, -0.028], p < 0.001 | **-0.041** [-0.059, -0.024], p < 0.001 |
| `stemmed` | `default` | none | `prefix-all+split-beside` at `default` | **-4.5** [-8.9, +0.0], p 0.049 | **-2.9** [-5.8, -0.3], p 0.041 | **-2.9** [-5.4, -0.6], p 0.021 | **-0.040** [-0.070, -0.011], p 0.0079 | **-0.038** [-0.062, -0.016], p 0.0015 |
| `content-words+clean-tokens` | `default` | none | `prefix-all+split-beside` at `default` | **-4.5** [-7.7, -1.3], p 0.0059 | -1.6 [-3.8, +0.6], p 0.18 | **-1.9** [-3.8, -0.3], p 0.039 | **-0.036** [-0.058, -0.015], p < 0.001 | **-0.033** [-0.051, -0.016], p < 0.001 |
| `content-words+clean-tokens+stemmed` | `default` | none | `prefix-all+split-beside` at `default` | -0.6 [-4.8, +3.5], p 0.76 | -0.3 [-2.9, +1.9], p 0.8 | -0.6 [-2.6, +1.3], p 0.55 | -0.010 [-0.036, +0.016], p 0.48 | -0.013 [-0.034, +0.007], p 0.21 |
| `identifiers-0.5` | `default` | none | `prefix-all+split-beside` at `default` | **-4.8** [-8.0, -1.9], p 0.0025 | -1.9 [-3.8, +0.0], p 0.065 | **-1.9** [-3.8, -0.3], p 0.039 | **-0.036** [-0.056, -0.018], p < 0.001 | **-0.032** [-0.048, -0.018], p < 0.001 |
| `content-words+identifiers-0.5` | `default` | none | `prefix-all+split-beside` at `default` | **-4.8** [-7.7, -1.9], p 0.0015 | -1.6 [-3.8, +0.3], p 0.15 | -1.3 [-2.9, +0.0], p 0.12 | **-0.031** [-0.050, -0.012], p 0.0018 | **-0.026** [-0.042, -0.011], p < 0.001 |
| `heading-10` | `default` | none | `prefix-all+split-beside` at `default` | **-9.9** [-13.7, -6.1], p < 0.001 | **-2.6** [-4.8, -0.3], p 0.035 | **-2.6** [-4.8, -0.6], p 0.022 | **-0.068** [-0.092, -0.044], p < 0.001 | **-0.054** [-0.073, -0.036], p < 0.001 |
| `proximity-phrase` | `default` | none | `prefix-all+split-beside` at `default` | **-9.3** [-14.1, -4.8], p < 0.001 | **-4.2** [-7.0, -1.6], p 0.0026 | **-3.5** [-6.1, -1.0], p 0.0075 | **-0.073** [-0.104, -0.043], p < 0.001 | **-0.057** [-0.082, -0.033], p < 0.001 |
| `proximity-near-10@0.25` | `default` | none | `prefix-all+split-beside` at `default` | **-8.0** [-11.8, -4.5], p < 0.001 | **-3.2** [-5.8, -1.0], p 0.013 | **-2.2** [-4.5, -0.3], p 0.039 | **-0.058** [-0.083, -0.035], p < 0.001 | **-0.048** [-0.068, -0.030], p < 0.001 |
| `prefix-identifiers` | `default` | none | `prefix-all+split-beside` at `default` | **-6.1** [-9.6, -2.9], p < 0.001 | **-2.9** [-5.4, -0.6], p 0.021 | **-2.9** [-5.1, -1.0], p 0.0063 | **-0.050** [-0.072, -0.028], p < 0.001 | **-0.046** [-0.066, -0.028], p < 0.001 |
| `prefix-all` | `default` | none | `prefix-all+split-beside` at `default` | -1.6 [-4.8, +1.6], p 0.34 | -1.9 [-3.8, +0.0], p 0.065 | **-2.2** [-4.2, -0.6], p 0.0078 | -0.019 [-0.040, +0.001], p 0.063 | -0.015 [-0.031, +0.001], p 0.063 |
| `split-tokens` | `default` | none | `prefix-all+split-beside` at `default` | -2.2 [-4.8, +0.3], p 0.12 | -2.2 [-4.5, +0.0], p 0.057 | **-1.9** [-3.8, -0.3], p 0.039 | **-0.023** [-0.042, -0.005], p 0.012 | **-0.021** [-0.037, -0.006], p 0.0053 |
| `split-tokens+identifiers-0` | `default` | none | `prefix-all+split-beside` at `default` | -1.6 [-4.2, +1.0], p 0.24 | **-2.6** [-4.8, -0.3], p 0.035 | **-2.2** [-4.2, -0.6], p 0.021 | **-0.022** [-0.040, -0.004], p 0.019 | **-0.021** [-0.037, -0.006], p 0.0056 |
| `prefix-all+split-tokens+identifiers-0` | `default` | none | `prefix-all+split-beside` at `default` | +0.3 [+0.0, +1.0], p 0.5 | -0.3 [-1.3, +0.6], p 0.62 | +0.0 [+0.0, +0.0], p 1 | +0.001 [-0.003, +0.005], p 0.85 | +0.000 [-0.002, +0.003], p 0.83 |
| `prefix-all+split-tokens` | `default` | none | `prefix-all+split-beside` at `default` | +0.0 [-1.0, +1.0], p 1 | +0.0 [-1.0, +1.0], p 1 | +0.0 [+0.0, +0.0], p 1 | +0.000 [-0.005, +0.005], p 0.88 | +0.000 [-0.003, +0.004], p 0.97 |
| `prefix-all+split-beside+identifiers-0` | `default` | none | `prefix-all+split-beside` at `default` | +0.0 [+0.0, +0.0], p 1 | -0.6 [-1.6, +0.0], p 0.25 | +0.0 [+0.0, +0.0], p 1 | -0.000 [-0.003, +0.002], p 0.72 | -0.001 [-0.004, +0.003], p 0.73 |
| `prefix-all+identifiers-1` | `default` | none | `prefix-all+split-beside` at `default` | -1.9 [-4.8, +1.0], p 0.21 | -1.6 [-3.5, +0.0], p 0.07 | **-2.2** [-4.2, -0.3], p 0.021 | **-0.021** [-0.040, -0.002], p 0.032 | **-0.021** [-0.037, -0.006], p 0.0065 |
| `prefix-all+split-beside+content-words` | `default` | none | `prefix-all+split-beside` at `default` | -0.6 [-2.6, +1.3], p 0.55 | -0.3 [-1.9, +1.3], p 0.73 | -0.3 [-1.0, +0.0], p 0.5 | -0.005 [-0.018, +0.006], p 0.39 | -0.005 [-0.015, +0.005], p 0.39 |
| `prefix-all+split-beside+stemmed` | `default` | none | `prefix-all+split-beside` at `default` | +0.0 [-3.5, +3.5], p 1 | -1.0 [-3.8, +1.9], p 0.5 | -1.0 [-3.2, +1.0], p 0.39 | -0.003 [-0.027, +0.022], p 0.84 | -0.008 [-0.030, +0.013], p 0.45 |
| `prefix-all+split-beside+identifiers-0.5` | `default` | none | `prefix-all+split-beside` at `default` | -1.0 [-2.6, +0.3], p 0.22 | -0.6 [-1.9, +0.6], p 0.38 | -0.6 [-1.6, +0.0], p 0.25 | **-0.010** [-0.019, -0.002], p 0.016 | **-0.009** [-0.017, -0.003], p 0.0099 |
| `prefix-all+split-beside+news-0.8` | `default` | none | `prefix-all+split-beside` at `default` | +0.0 [-1.3, +1.3], p 1 | +0.0 [+0.0, +0.0], p 1 | +0.0 [+0.0, +0.0], p 1 | +0.000 [-0.006, +0.007], p 0.9 | +0.001 [-0.005, +0.006], p 0.77 |
| `prefix-all+split-beside+content-words+news-0.8` | `default` | none | `prefix-all+split-beside` at `default` | -0.3 [-2.6, +1.9], p 0.79 | -0.6 [-2.6, +1.0], p 0.51 | -0.3 [-1.0, +0.0], p 0.5 | -0.004 [-0.018, +0.009], p 0.6 | -0.003 [-0.015, +0.008], p 0.61 |
| `news-0.8` | `default` | none | `prefix-all+split-beside` at `default` | **-8.0** [-12.1, -4.2], p < 0.001 | **-2.6** [-4.8, -0.3], p 0.035 | **-2.2** [-4.5, -0.3], p 0.039 | **-0.059** [-0.084, -0.034], p < 0.001 | **-0.048** [-0.068, -0.029], p < 0.001 |
| `content-words+news-0.8` | `default` | none | `prefix-all+split-beside` at `default` | **-5.8** [-9.6, -2.2], p 0.0026 | **-2.6** [-5.1, -0.3], p 0.035 | **-2.6** [-4.5, -0.6], p 0.012 | **-0.041** [-0.066, -0.018], p 0.0014 | **-0.038** [-0.058, -0.020], p < 0.001 |

#### Within a token budget

Recall within the first 1,000, 2,000 and 4,000 estimated tokens (characters / 4) of the text returned, the results read whole and in order: a case counts when the result that first answers it ends within the budget (#575). Context: the estimated tokens of all the text returned per question (each chunk's content); to the first hit: up to and including the first result that answers. In brackets: the 95% interval. Against: the shipped search, the difference in points and the p-value of McNemar's test (mid-p), **bold** when significant.

| configuration | chunking | context tokens / q | tokens to first hit | within 1,000 | within 2,000 | within 4,000 | against | 1,000 | 2,000 | 4,000 |
|---|---|---|---|---|---|---|---|---|---|---|
| `prefix-all+split-beside` | `default` | 3,527 [3,377, 3,681] | 1,409 [1,288, 1,538] | 44.4% [39.0, 49.8] | 72.2% [67.4, 77.3] | 91.4% [88.2, 94.2] | - | - | - | - |
| `bm25` | `default` | 3,425 [3,287, 3,572] | 1,429 [1,307, 1,562] | 40.3% [34.8, 45.7] | 70.3% [65.2, 75.4] | 89.8% [86.3, 93.0] | `prefix-all+split-beside` at `default` | **-4.2** [-8.0, -0.3], p 0.044 | -1.9 [-5.4, +1.6], p 0.28 | -1.6 [-4.5, +1.3], p 0.29 |
| `content-words` | `default` | 3,326 [3,185, 3,471] | 1,364 [1,248, 1,484] | 40.3% [34.8, 45.7] | 72.5% [67.4, 77.3] | 89.5% [85.9, 93.0] | `prefix-all+split-beside` at `default` | -4.2 [-8.3, +0.0], p 0.054 | +0.3 [-3.5, +4.2], p 0.87 | -1.9 [-4.5, +0.6], p 0.14 |
| `clean-tokens` | `default` | 3,464 [3,321, 3,615] | 1,423 [1,296, 1,556] | 41.2% [35.8, 46.7] | 71.6% [66.5, 76.4] | 89.8% [86.3, 93.0] | `prefix-all+split-beside` at `default` | -3.2 [-7.0, +0.3], p 0.099 | -0.6 [-3.8, +2.2], p 0.69 | -1.6 [-4.5, +1.3], p 0.29 |
| `stemmed` | `default` | 3,494 [3,361, 3,638] | 1,396 [1,265, 1,532] | 44.4% [39.0, 49.8] | 71.9% [66.8, 76.7] | 88.2% [84.4, 91.7] | `prefix-all+split-beside` at `default` | +0.0 [-4.5, +4.5], p 1 | -0.3 [-4.2, +3.5], p 0.87 | **-3.2** [-6.1, -0.6], p 0.027 |
| `content-words+clean-tokens` | `default` | 3,373 [3,227, 3,523] | 1,385 [1,264, 1,510] | 40.9% [35.5, 46.3] | 72.2% [67.1, 77.3] | 90.1% [86.6, 93.3] | `prefix-all+split-beside` at `default` | -3.5 [-7.3, +0.3], p 0.073 | +0.0 [-3.5, +3.5], p 1 | -1.3 [-3.5, +1.0], p 0.27 |
| `content-words+clean-tokens+stemmed` | `default` | 3,490 [3,348, 3,637] | 1,405 [1,281, 1,536] | 43.5% [38.0, 48.9] | 73.8% [68.7, 78.6] | 90.1% [86.6, 93.3] | `prefix-all+split-beside` at `default` | -1.0 [-5.4, +3.5], p 0.68 | +1.6 [-1.9, +5.1], p 0.39 | -1.3 [-3.8, +1.3], p 0.36 |
| `identifiers-0.5` | `default` | 3,640 [3,493, 3,792] | 1,434 [1,306, 1,566] | 41.5% [36.1, 47.0] | 69.7% [64.5, 74.8] | 89.1% [85.6, 92.3] | `prefix-all+split-beside` at `default` | -2.9 [-6.1, +0.3], p 0.076 | -2.6 [-5.8, +0.6], p 0.12 | -2.2 [-4.8, +0.0], p 0.077 |
| `content-words+identifiers-0.5` | `default` | 3,496 [3,348, 3,653] | 1,411 [1,286, 1,538] | 41.2% [35.8, 46.7] | 71.6% [66.5, 76.4] | 90.4% [86.9, 93.6] | `prefix-all+split-beside` at `default` | **-3.2** [-6.4, -0.3], p 0.043 | -0.6 [-3.5, +2.2], p 0.66 | -1.0 [-2.9, +1.0], p 0.34 |
| `heading-10` | `default` | 3,426 [3,288, 3,571] | 1,432 [1,308, 1,565] | 40.6% [35.1, 46.3] | 70.0% [64.9, 75.1] | 90.1% [86.6, 93.3] | `prefix-all+split-beside` at `default` | -3.8 [-7.7, +0.0], p 0.06 | -2.2 [-5.4, +1.0], p 0.18 | -1.3 [-4.2, +1.6], p 0.38 |
| `proximity-phrase` | `default` | 3,358 [3,217, 3,505] | 1,382 [1,258, 1,512] | 41.5% [36.1, 47.0] | 70.3% [65.2, 75.4] | 88.5% [85.0, 92.0] | `prefix-all+split-beside` at `default` | -2.9 [-7.3, +1.6], p 0.21 | -1.9 [-5.8, +1.9], p 0.34 | -2.9 [-5.8, +0.0], p 0.064 |
| `proximity-near-10@0.25` | `default` | 3,389 [3,249, 3,536] | 1,400 [1,278, 1,529] | 41.9% [36.4, 47.3] | 70.9% [65.8, 75.7] | 89.8% [86.3, 93.0] | `prefix-all+split-beside` at `default` | -2.6 [-6.4, +1.3], p 0.21 | -1.3 [-4.8, +2.2], p 0.5 | -1.6 [-4.2, +1.0], p 0.24 |
| `prefix-identifiers` | `default` | 3,330 [3,198, 3,467] | 1,372 [1,251, 1,497] | 41.5% [36.1, 47.3] | 70.0% [64.9, 75.1] | 90.1% [86.6, 93.3] | `prefix-all+split-beside` at `default` | -2.9 [-6.4, +0.3], p 0.099 | -2.2 [-5.8, +1.0], p 0.2 | -1.3 [-3.8, +1.3], p 0.33 |
| `prefix-all` | `default` | 3,463 [3,322, 3,608] | 1,360 [1,241, 1,485] | 43.8% [38.3, 49.5] | 71.6% [66.5, 76.4] | 90.4% [86.9, 93.6] | `prefix-all+split-beside` at `default` | -0.6 [-3.8, +2.6], p 0.7 | -0.6 [-3.5, +2.2], p 0.66 | -1.0 [-3.5, +1.6], p 0.45 |
| `split-tokens` | `default` | 3,527 [3,378, 3,682] | 1,386 [1,260, 1,519] | 43.1% [37.7, 48.9] | 72.5% [67.4, 77.3] | 89.5% [85.9, 92.7] | `prefix-all+split-beside` at `default` | -1.3 [-4.5, +1.9], p 0.44 | +0.3 [-2.6, +3.2], p 0.83 | -1.9 [-4.2, +0.3], p 0.12 |
| `split-tokens+identifiers-0` | `default` | 3,445 [3,298, 3,603] | 1,362 [1,238, 1,488] | 44.1% [38.7, 49.8] | 72.2% [67.1, 77.3] | 89.1% [85.6, 92.7] | `prefix-all+split-beside` at `default` | -0.3 [-3.5, +2.9], p 0.84 | +0.0 [-2.6, +2.6], p 1 | -2.2 [-4.8, +0.0], p 0.077 |
| `prefix-all+split-tokens+identifiers-0` | `default` | 3,484 [3,334, 3,638] | 1,394 [1,273, 1,525] | 44.7% [39.3, 50.5] | 72.8% [67.7, 77.6] | 91.7% [88.5, 94.6] | `prefix-all+split-beside` at `default` | +0.3 [+0.0, +1.0], p 0.5 | +0.6 [-0.6, +1.9], p 0.38 | +0.3 [+0.0, +1.0], p 0.5 |
| `prefix-all+split-tokens` | `default` | 3,544 [3,396, 3,699] | 1,418 [1,294, 1,551] | 44.4% [38.7, 49.8] | 72.2% [67.1, 77.0] | 91.0% [87.9, 93.9] | `prefix-all+split-beside` at `default` | +0.0 [-1.3, +1.3], p 1 | +0.0 [-1.3, +1.3], p 1 | -0.3 [-1.0, +0.0], p 0.5 |
| `prefix-all+split-beside+identifiers-0` | `default` | 3,462 [3,315, 3,616] | 1,392 [1,271, 1,520] | 44.7% [39.3, 50.5] | 72.8% [68.0, 78.0] | 91.7% [88.5, 94.6] | `prefix-all+split-beside` at `default` | +0.3 [+0.0, +1.0], p 0.5 | +0.6 [+0.0, +1.6], p 0.25 | +0.3 [+0.0, +1.0], p 0.5 |
| `prefix-all+identifiers-1` | `default` | 3,899 [3,739, 4,061] | 1,455 [1,325, 1,590] | 42.2% [36.7, 47.6] | 68.4% [63.3, 73.5] | 88.2% [84.7, 91.7] | `prefix-all+split-beside` at `default` | -2.2 [-4.8, +0.3], p 0.096 | **-3.8** [-7.3, -0.6], p 0.024 | **-3.2** [-5.8, -1.0], p 0.0074 |
| `prefix-all+split-beside+content-words` | `default` | 3,413 [3,268, 3,565] | 1,387 [1,267, 1,512] | 43.8% [38.3, 49.5] | 72.8% [67.7, 77.6] | 92.3% [89.1, 95.2] | `prefix-all+split-beside` at `default` | -0.6 [-2.9, +1.6], p 0.61 | +0.6 [-1.6, +2.9], p 0.58 | +1.0 [+0.0, +2.2], p 0.12 |
| `prefix-all+split-beside+stemmed` | `default` | 3,581 [3,435, 3,729] | 1,405 [1,274, 1,546] | 44.4% [38.7, 49.8] | 72.8% [67.7, 77.6] | 89.5% [85.9, 92.7] | `prefix-all+split-beside` at `default` | +0.0 [-3.5, +3.5], p 1 | +0.6 [-2.9, +4.2], p 0.74 | -1.9 [-4.8, +1.0], p 0.21 |
| `prefix-all+split-beside+identifiers-0.5` | `default` | 3,792 [3,638, 3,952] | 1,501 [1,360, 1,647] | 42.8% [37.4, 48.2] | 68.0% [62.9, 73.2] | 88.2% [84.7, 91.7] | `prefix-all+split-beside` at `default` | -1.6 [-3.8, +0.6], p 0.18 | **-4.2** [-7.0, -1.6], p 0.0013 | **-3.2** [-5.1, -1.3], p < 0.001 |
| `prefix-all+split-beside+news-0.8` | `default` | 3,569 [3,418, 3,725] | 1,442 [1,316, 1,575] | 43.5% [38.0, 49.2] | 71.2% [66.5, 76.4] | 90.1% [86.6, 93.3] | `prefix-all+split-beside` at `default` | -1.0 [-2.6, +0.6], p 0.29 | -1.0 [-2.6, +0.3], p 0.22 | -1.3 [-2.6, -0.3], p 0.062 |
| `prefix-all+split-beside+content-words+news-0.8` | `default` | 3,461 [3,316, 3,614] | 1,411 [1,290, 1,538] | 42.8% [37.4, 48.2] | 71.9% [66.8, 76.7] | 92.3% [89.1, 95.2] | `prefix-all+split-beside` at `default` | -1.6 [-4.2, +0.6], p 0.21 | -0.3 [-2.9, +1.9], p 0.8 | +1.0 [+0.0, +2.2], p 0.12 |
| `news-0.8` | `default` | 3,462 [3,321, 3,609] | 1,431 [1,309, 1,557] | 39.6% [34.2, 45.1] | 69.3% [64.2, 74.4] | 90.1% [86.6, 93.3] | `prefix-all+split-beside` at `default` | **-4.8** [-8.9, -1.0], p 0.02 | -2.9 [-6.4, +0.6], p 0.11 | -1.3 [-4.2, +1.6], p 0.38 |
| `content-words+news-0.8` | `default` | 3,360 [3,220, 3,506] | 1,374 [1,258, 1,497] | 39.9% [34.5, 45.4] | 71.9% [66.8, 76.7] | 89.5% [85.9, 93.0] | `prefix-all+split-beside` at `default` | **-4.5** [-8.6, -0.3], p 0.036 | -0.3 [-4.5, +3.8], p 0.88 | -1.9 [-4.5, +0.6], p 0.14 |
<!-- /bench -->

## Through TEI, every table

The two runs of #744 above. `bm25+ce` is BM25 at `default` reranked by
`gte-reranker-modernbert-base`:

<!-- bench:retrieval-tei-modernbert -->
#### Every configuration

| configuration | chunking | budget | status | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 | wrong version | unanswerable clean / no answer | answerable empty | p50 ms | p95 ms | tokens/q | USD/1000q | index s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | none | ran | 77.6% [72.8, 82.1] | 93.9% [91.0, 96.5] | 94.9% [92.3, 97.1] | 0.845 [0.810, 0.877] | 0.813 [0.780, 0.844] | 0 | 100.0% / 0.0% | 0.0% | 53.0 | 69.5 | 0 | 0.0000 | - |
| `bm25+ce` | `default` | local | ran | 87.9% [84.0, 91.4] | 97.1% [95.2, 98.7] | 97.1% [95.2, 98.7] | 0.917 [0.890, 0.942] | 0.877 [0.850, 0.902] | 0 | 100.0% / 0.0% | 0.0% | 219.4 | 302.7 | 11408 | 0.0000 | - |

In brackets: the 95% interval, a percentile bootstrap over the cases (10,000 resamples, seed 489).

#### Against the shipped search

Each result against its budget's default, on the answerable cases both answered: the difference (recall@k in points, MRR and nDCG@10 as scores), its paired bootstrap interval in brackets, and the p-value of McNemar's test (mid-p) for recall@k or of a sign-flip permutation test for MRR and nDCG@10. **Bold**: significant at 5%.

| configuration | chunking | budget | against | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|---|---|
| `bm25+ce` | `default` | local | `bm25` at `default` | **+10.2** [+5.8, +15.0], p < 0.001 | **+3.2** [+1.3, +5.1], p < 0.001 | **+2.2** [+0.6, +3.8], p 0.0078 | **+0.072** [+0.043, +0.102], p < 0.001 | **+0.065** [+0.042, +0.088], p < 0.001 |

#### Within a token budget

Recall within the first 1,000, 2,000 and 4,000 estimated tokens (characters / 4) of the text returned, the results read whole and in order: a case counts when the result that first answers it ends within the budget (#575). Context: the estimated tokens of all the text returned per question (each chunk's content); to the first hit: up to and including the first result that answers. In brackets: the 95% interval. Against: the shipped search, the difference in points and the p-value of McNemar's test (mid-p), **bold** when significant.

| configuration | chunking | context tokens / q | tokens to first hit | within 1,000 | within 2,000 | within 4,000 | against | 1,000 | 2,000 | 4,000 |
|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | 3,530 [3,381, 3,685] | 1,406 [1,285, 1,536] | 44.4% [39.0, 49.8] | 72.2% [67.4, 77.3] | 91.4% [88.2, 94.2] | - | - | - | - |
| `bm25+ce` | `default` | 3,613 [3,436, 3,790] | 1,310 [1,195, 1,428] | 48.6% [43.1, 54.0] | 78.9% [74.4, 83.4] | 94.6% [92.0, 96.8] | `bm25` at `default` | +4.2 [-0.6, +8.9], p 0.092 | **+6.7** [+2.2, +11.2], p 0.0038 | **+3.2** [+0.6, +5.8], p 0.019 |
<!-- /bench -->

And by `bge-reranker-v2-m3`:

<!-- bench:retrieval-tei-bge -->
#### Every configuration

| configuration | chunking | budget | status | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 | wrong version | unanswerable clean / no answer | answerable empty | p50 ms | p95 ms | tokens/q | USD/1000q | index s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | none | ran | 77.6% [72.8, 82.1] | 93.9% [91.0, 96.5] | 94.9% [92.3, 97.1] | 0.845 [0.810, 0.877] | 0.813 [0.780, 0.844] | 0 | 100.0% / 0.0% | 0.0% | 53.5 | 70.9 | 0 | 0.0000 | - |
| `bm25+ce` | `default` | local | ran | 82.4% [78.0, 86.6] | 94.9% [92.3, 97.1] | 95.5% [93.0, 97.8] | 0.881 [0.850, 0.910] | 0.841 [0.810, 0.869] | 0 | 100.0% / 0.0% | 0.0% | 322.0 | 453.3 | 11408 | 0.0000 | - |

In brackets: the 95% interval, a percentile bootstrap over the cases (10,000 resamples, seed 489).

#### Against the shipped search

Each result against its budget's default, on the answerable cases both answered: the difference (recall@k in points, MRR and nDCG@10 as scores), its paired bootstrap interval in brackets, and the p-value of McNemar's test (mid-p) for recall@k or of a sign-flip permutation test for MRR and nDCG@10. **Bold**: significant at 5%.

| configuration | chunking | budget | against | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|---|---|
| `bm25+ce` | `default` | local | `bm25` at `default` | **+4.8** [+0.0, +9.6], p 0.048 | +1.0 [-1.3, +3.2], p 0.42 | +0.6 [-1.3, +2.6], p 0.51 | **+0.036** [+0.007, +0.067], p 0.019 | **+0.028** [+0.005, +0.052], p 0.02 |

#### Within a token budget

Recall within the first 1,000, 2,000 and 4,000 estimated tokens (characters / 4) of the text returned, the results read whole and in order: a case counts when the result that first answers it ends within the budget (#575). Context: the estimated tokens of all the text returned per question (each chunk's content); to the first hit: up to and including the first result that answers. In brackets: the 95% interval. Against: the shipped search, the difference in points and the p-value of McNemar's test (mid-p), **bold** when significant.

| configuration | chunking | context tokens / q | tokens to first hit | within 1,000 | within 2,000 | within 4,000 | against | 1,000 | 2,000 | 4,000 |
|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | 3,530 [3,381, 3,685] | 1,406 [1,285, 1,536] | 44.4% [39.0, 49.8] | 72.2% [67.4, 77.3] | 91.4% [88.2, 94.2] | - | - | - | - |
| `bm25+ce` | `default` | 5,441 [5,241, 5,642] | 1,719 [1,557, 1,887] | 39.9% [34.5, 45.4] | 63.6% [58.1, 68.7] | 87.9% [84.0, 91.4] | `bm25` at `default` | -4.5 [-9.3, +0.3], p 0.063 | **-8.6** [-13.4, -3.8], p < 0.001 | -3.5 [-7.0, +0.0], p 0.058 |
<!-- /bench -->

## Through Ollama, every table

The run of #1101 above. `bm25+judge` is BM25 at `default` reranked by the decision model `nimble`. Its
budget reads `hosted` because the benchmark counts every judge as hosted; this one ran on the
project's own GPU.

<!-- bench:retrieval-system-one -->
#### Every configuration

| configuration | chunking | budget | status | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 | wrong version | unanswerable clean / no answer | answerable empty | p50 ms | p95 ms | tokens/q | USD/1000q | index s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | none | ran | 77.6% [72.8, 82.1] | 93.9% [91.0, 96.5] | 94.9% [92.3, 97.1] | 0.845 [0.810, 0.877] | 0.813 [0.780, 0.844] | 0 | 100.0% / 0.0% | 0.0% | 109.9 | 356.0 | 0 | 0.0000 | - |
| `bm25+judge` | `default` | hosted | ran | 88.5% [84.7, 92.0] | 96.5% [94.2, 98.4] | 96.5% [94.2, 98.4] | 0.920 [0.893, 0.945] | 0.876 [0.847, 0.902] | 0 | 100.0% / 0.0% | 0.0% | 7207.1 | 9826.4 | 248881 | 0.0000 | - |

In brackets: the 95% interval, a percentile bootstrap over the cases (10,000 resamples, seed 489).

#### Against the shipped search

Each result against its budget's default, on the answerable cases both answered: the difference (recall@k in points, MRR and nDCG@10 as scores), its paired bootstrap interval in brackets, and the p-value of McNemar's test (mid-p) for recall@k or of a sign-flip permutation test for MRR and nDCG@10. **Bold**: significant at 5%.

| configuration | chunking | budget | against | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|---|---|
| `bm25+judge` | `default` | hosted | `bm25` at `default` | **+10.9** [+6.1, +16.0], p < 0.001 | **+2.6** [+0.6, +4.8], p 0.012 | +1.6 [+0.0, +3.2], p 0.07 | **+0.075** [+0.043, +0.108], p < 0.001 | **+0.064** [+0.039, +0.089], p < 0.001 |

#### Within a token budget

Recall within the first 1,000, 2,000 and 4,000 estimated tokens (characters / 4) of the text returned, the results read whole and in order: a case counts when the result that first answers it ends within the budget (#575). Context: the estimated tokens of all the text returned per question (each chunk's content); to the first hit: up to and including the first result that answers. In brackets: the 95% interval. Against: the shipped search, the difference in points and the p-value of McNemar's test (mid-p), **bold** when significant.

| configuration | chunking | context tokens / q | tokens to first hit | within 1,000 | within 2,000 | within 4,000 | against | 1,000 | 2,000 | 4,000 |
|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | 3,530 [3,381, 3,685] | 1,406 [1,285, 1,536] | 44.4% [39.0, 49.8] | 72.2% [67.4, 77.3] | 91.4% [88.2, 94.2] | - | - | - | - |
| `bm25+judge` | `default` | 3,882 [3,726, 4,036] | 1,321 [1,199, 1,448] | 47.9% [42.5, 53.3] | 76.7% [71.9, 81.2] | 92.7% [89.5, 95.2] | `bm25` at `default` | +3.5 [-1.6, +8.6], p 0.19 | +4.5 [-0.6, +9.6], p 0.082 | +1.3 [-1.3, +3.8], p 0.36 |
<!-- /bench -->
