# Smaller search results by default

!!! abstract "TL;DR"
    - When a reranker reordered the results, a call that names no size gets less: `search_docs`
      returns 3 results instead of 5, and `query-docs` answers within 1,000 tokens instead of
      10,000.
    - Without a reranker, `query-docs` answers within 3,000 tokens and `search_docs` keeps 5
      results. Without a reranker no cut reaches a third of today's size without a loss.
    - A caller who asks for more still gets it: `limit` up to 50, and an operator's
      `EXACTDOCS_QUERY_DOCS_TOKEN_BUDGET` replaces both budgets.

| | |
|---|---|
| **Status** | Accepted, 2026-12-09 |
| **Scope** | The default size of `search_docs`, `view_search`, `GET .../search` and `query-docs` |
| **Issue** | #734 |
| **Decided by** | The owner, from the measurements of #743 and #742 |

## Context

Whatever a search returns goes into the agent's context, and the agent pays for it on every later
turn. On the held-out part of the golden set (133 answerable questions), ten BM25 chunks are 3,435
estimated tokens a question, and the answer is within the first 1,000 of them for 41.3%
([Rerankers, the query and result size](../benchmark/retrieval/variants.md)). #734 asked for a
third of that, about 1,150 tokens, with recall@1, recall@5 and MRR not significantly worse.

What the measurements say:

| Search | Returned | tokens / question | recall@1 | recall@5 | MRR |
|---|---|---:|---|---|---|
| BM25 | 10 chunks (before) | 3,435 | 69.9% | 93.2% | 0.798 |
| BM25 | a budget of 3,000 tokens | 2,436 | 69.2% | 91.7% | 0.786 |
| BM25 | 5 chunks | 1,626 | 69.2% | *89.5%* | *0.779* |
| BM25 | 3 chunks | 950 | 66.9% | *82.7%* | *0.743* |
| `gte-reranker-modernbert-base` | 3 chunks | 971 | **80.5%** | 92.5% (p 0.69) | **0.863** |
| `gte-reranker-modernbert-base` | a budget of 1,000 tokens | 783 | **79.7%** | 90.2% (p 0.18) | 0.847 |

Against BM25's ten chunks: **bold** significantly better, *italic* significantly worse (paired
tests). The held-out part can only confirm losses of about 8 points, so three reranked chunks were
chosen over two (651 tokens, recall@5 3.8 points down, p 0.11) for the margin.

## Decision

The default size depends on whether a reranker reordered the results of that call. A reranker
that is configured but failed or timed out counts as none: its results keep the mode's order, and
three of them would lose recall.

| Tool | Reranked | Not reranked | Before |
|---|---|---|---|
| `search_docs`, `view_search`, `GET /api/v1/libraries/{owner}/{repo}/search` (no `limit`) | 3 results | 5 results | 5 results |
| `query-docs` (no `EXACTDOCS_QUERY_DOCS_TOKEN_BUDGET`) | 1,000 tokens | 3,000 tokens | 10,000 tokens |

- **With a reranker the target is met.** Three reranked chunks are 28% of ten BM25 chunks, with
  rank 1 10.5 points better and no metric significantly worse. `query-docs` packs whole chunks
  into a budget, so it gets the budget of the same size: a 1,000-token budget filled best first
  behaves like three chunks. As in the measurement, the best chunk always comes whole, even when
  it alone is over the budget, and the rest fill what is left. The shipped budget also pays for
  the notice and footer (about 60 tokens) and up to a quarter for the library's rules, which the
  measured one did not, so the chunks after the first get 700 to 940 tokens. An operator's
  `EXACTDOCS_QUERY_DOCS_TOKEN_BUDGET` stays a hard cap: a chunk over it is a `read_chunk`
  pointer. The best chunk is kept whole only while the answer stays within 10,000 tokens, the
  default before #734, so no default answer is larger than before.
- **Without a reranker the target is not met.** Every way to return less than about 2,400 tokens
  loses recall@5 or MRR. `query-docs` takes the mildest cut that measured with no loss on
  recall@1, recall@5 or MRR, a budget of 3,000 tokens (2,436 returned, 29% less); it loses
  nDCG@10, the later parts of answers spread over several pages. `search_docs` keeps its 5
  results: they are already less than the 3,000-token cut, and fewer would lose recall.
- **A caller can still ask for more.** `limit` takes 1 to 50 as before, and the operator's
  `EXACTDOCS_QUERY_DOCS_TOKEN_BUDGET`, when set, is the budget whatever ran. `query-docs` takes no
  size argument, as in context7.
- `search_all_docs` is unchanged (10 results): it searches many libraries at once and was not
  measured.

## Considered options

- **Two reranked chunks** (651 tokens, a fifth). Rejected for now: no loss was significant, but
  recall@5 fell 3.8 points on a part that can only confirm about 8.
- **A cut at half the first score** without a reranker (2,683 tokens). Rejected: it saves less
  than the 3,000-token budget and loses nDCG@10 the same way.
- **The matching passage of a long chunk.** Not measured: chunk-ID scoring cannot score part of a
  chunk. #742 measured it on the agent side as a poor trade.
- **Whole chunks as compact text in `search_docs`.** That changes the shape of the result, not its
  default size; it is #748.

## Consequences

- An agent on an instance with a reranker reads about a third of the text per search. An agent
  that needs more context passes a larger `limit`, or reads the chunks the result points to.
- `query-docs` on an instance without a reranker answers within 3,000 tokens instead of 10,000,
  at a cost in nDCG@10.
- The Context7 comparison keeps its 10,000-token cut (`TOKEN_BUDGET` in
  `evals/retrieval_eval/context7.py`), so its recorded runs stay comparable.
- On the agent benchmark (the second scenario of #734), the reranked default left accuracy
  level for `claude-haiku-5.5` and `gpt-oss-120b` and cut Haiku's tool-result tokens by 17%;
  `gpt-oss-120b`, which names its own `limit`, read no fewer
  ([The smaller default](../benchmark/agent/result-shapes.md#the-smaller-default-734)). With
  the search text that shipped later (#798), `claude-sonnet-5.5` read 46% fewer tool-result
  tokens after a reranker than without one (p 0.0001), with accuracy level. Only 22 of the 60
  questions were asked before the credit ran out
  ([The shipped text after a reranker](../benchmark/agent/result-shapes.md#the-shipped-text-after-a-reranker-734)).
  No agent reached a third of the old tool-result tokens: Sonnet got to 51%.
- `qwen4-35b-a3b`, on the owner's own server, answered all 60 questions with the reranked text. It
  read 33% fewer tool-result tokens than without a reranker (p 0.0002), with accuracy not
  significantly different (44 against 39 right, p 0.21). It also reranked and judged. This is the
  smallest size any agent was asked, and the default stays as it is
  ([The reranked text with a local model](../benchmark/agent/result-shapes.md#the-reranked-text-with-a-local-model-734)).
