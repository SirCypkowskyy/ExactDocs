# Whole sections in the search result

!!! abstract "TL;DR"
    - The text `search_docs` hands a model holds the best chunks whole, in the search's rank
      whatever their article, as compact text: within 1,000 tokens after a reranker and 3,000
      without, packed by `query-docs`' rule. The rest are listed with their chunk IDs.
    - `detail: "detailed"` raises the budget to 10,000 tokens, the default answer size before
      #734.
    - The structured content of `search_docs`, `view_search`'s UI and the REST search keep their
      shape. A client that hands its model the structured content (pydantic-ai) still gets JSON
      with snippets.

| | |
|---|---|
| **Status** | Accepted, 2026-12-12 |
| **Scope** | The text blocks of `search_docs` and `view_search` |
| **Issue** | #748 |
| **Decided by** | The owner's rule for retrieval choices (the best retrieval quality that keeps setup as easy), from the measurements of #733 and #734 |

## Context

Until #748 the text of a `search_docs` result was its structured content as JSON: about 1,100
tokens for five results, of which about 680 were fields a model does not use (null fields,
highlight offsets, a commit SHA and a source link per result), and a snippet of about 140
characters per result. A model had to call `read_chunk` or `read_article` before it could answer.

#733 measured the alternative as an eval-only shape, `full<N>`: whole chunks as compact text, best
first, until N tokens are filled ([Result shapes](../benchmark/agent/result-shapes.md)). With no
model, at 1,000 tokens the search result held the whole answer for 62% of the answerable questions
(0% before), and a scripted policy reached the answer in 2.0 tool calls instead of 3.5. With three
models, `full1000` cut input tokens by 19% to 27%, and no accuracy changed significantly.

#734 measured budgets of whole chunks on the golden set's held-out part (133 answerable questions;
[Rerankers, the query and result size](../benchmark/retrieval/variants.md)), scoring a chunk as
found only when its text is within the budget:

| Search | Budget | recall@1 | recall@5 | MRR |
|---|---|---|---|---|
| BM25 | 1,000 tokens | *66.2%* (-3.8, p 0.031) | *81.2%* (-12.0) | *0.732* |
| BM25 | 2,000 tokens | 69.2% | 90.2% (-3.0, p 0.062) | *0.782* (p 0.015) |
| BM25 | 3,000 tokens | 69.2% | 91.7% | 0.786 |
| `gte-reranker-modernbert-base` | 1,000 tokens | **79.7%** | 90.2% (p 0.18) | 0.847 |

Against BM25's ten chunks: *italic* significantly worse, **bold** significantly better.

## Decision

- **The text is compact.** A first line names the library, version, commit (once) and how the
  search ran; then one line per result with its article, headings, chunk ID and part of the
  article, and its chunk whole and verbatim. No null fields, highlight offsets or per-result
  commit SHAs and source links. The notice stays the first text block and notes the last.
- **Best first, whatever the article.** The structured content groups results by article (#575);
  the text follows the search's rank, so the best chunk comes first. Not by score: when a reranker
  scored only its top N, the results after them keep scores of another scale.
- **The budget is `query-docs`' budget**: 1,000 tokens of text when a reranker reordered the
  results, 3,000 without one, for the whole text as for a whole `query-docs` answer. These are the mildest cuts with no significant loss on recall@1,
  recall@5 or MRR on the held-out part (#768). With BM25 alone 1,000 tokens loses 12 points of
  recall@5 and 2,000 loses MRR, so the text keeps 3,000 there although the agent benchmark
  measured `full1000`: the owner's rule takes retrieval quality first. One function of the
  retrieval domain packs both: the best chunk comes whole even past the budget, while the whole
  text stays within 10,000 tokens, and a chunk is never cut.
- **What does not fit is listed** with its chunk ID, part and size, and a closing line says how to
  read it: `read_chunk`, or the same search with `detail: "detailed"`. A smaller chunk after it
  may still fit. The list of results is the same as before: `limit` and the default of 3 or 5
  results (#768) decide how many there are, the budget only how many carry their text.
- **The caller can ask for more.** `detail` takes `concise` (the default) or `detailed`, which
  raises the budget to 10,000 tokens, the default answer size before #734. A number of tokens the
  model picks was not offered: Context7 removed its own, and a choice of detail is what was
  measured ([other tools](../benchmark/agent/other-tools.md#token-budgets)).
- **An operator's budget applies.** `EXACTDOCS_QUERY_DOCS_TOKEN_BUDGET` sizes the text as it sizes
  a `query-docs` answer, as a hard cap on the best chunk too, whatever `detail` asks for: an
  operator who set a size gets no larger result.
- **`view_search`'s text fallback is the same text** at the default budget. Its UI is unchanged.

## What stays and what changes for other clients

- **The structured content of `search_docs` is unchanged**: the same output schema and fields,
  grouped by article, with snippets and highlights. The search hands the text its chunks, in its
  rank, next to the results rather than in them, so neither the REST API nor `search_all_docs`
  carries them.
- **The REST search** (`GET /api/v1/libraries/{owner}/{repo}/search`) answers as before.
- **MCP Apps** render `view_search`'s structured content, which is unchanged.
- **The text no longer repeats the structured content.** The MCP specification asks that a tool
  with structured content also return it as JSON in a text block, for older clients; it is a
  recommendation, and the text is the point of this change. A client that hands its model the
  structured content instead of the text (pydantic-ai does whenever every block is text) gets the
  JSON as before, and none of the saving.
- `search_all_docs` is unchanged: it was not measured.

## Considered options

- **1,000 tokens with and without a reranker**, as `full1000` measured with models. Rejected for
  BM25: 12 points of recall@5 lost on the held-out part. The agent benchmark did not see a loss
  because an agent can read a listed chunk, but that costs it a call.
- **Cutting the best chunk to the budget**, as `full<N>` did. Rejected: every other tool returns
  chunks whole, and `query-docs` keeps its best chunk whole.
- **Passages around the match** (`passage1000`): cost as much as `full1000` and held the whole
  answer a third as often (#733).
- **The compact text in the structured content too**, so pydantic-ai clients get it: their model
  would read the JSON and the text, more than before.
- **No structured content**: every client would read the text, but programs reading the MCP
  results would lose them without notice.

## Consequences

- An agent that reads the text gets the answering section in the search result more often, and
  needs fewer `read_chunk` calls. On an instance without a reranker one search's text is larger
  than the old JSON when its chunks are large: the five chunks of a BM25 search average about
  1,600 tokens on the held-out part.
- The agent benchmark runs on pydantic-ai, whose agents get the structured content. Its
  `served` shape hands them the text as the server sends it ([below](#measured-with-models)).
  MCP sends no rank, so the shape orders the results by score: the same unless a reranker scored
  fewer results than were returned.

## Measured with no model

The agent benchmark's `served` shape renders what the server sends with the server's own function
([Result shapes](../benchmark/agent/result-shapes.md)). Replayed with no model on its 60 questions
and the scripted policy of #733 (BM25, so the 3,000-token budget), on 12 December 2026:

| Shape | Search result tokens | Answer whole in the result | Answering sections' text shown | Tool calls to the answer | Tool-result tokens | Estimated input tokens | Recorded searches: tokens per question |
|---|---|---|---|---|---|---|---|
| `json` | 1,101 | 0% | 17% | 3.48 | 1,878 | 22,380 | 2,931 |
| `full1000` | 1,046 | 62% | 73% | 2.00 | 1,197 | 13,557 | 2,086 |
| `served` | 1,818 | 62% | 77% | 2.00 | 1,799 | 14,159 | 3,674 |

Against `json` on the same questions: `served` needs 1.48 calls fewer (p 0.0001) and an estimated
8,221 input tokens fewer (p 0.0001); its tool-result tokens to the answer do not differ (-79
[-270, +111], p 0.41); one search is 717 tokens larger (p 0.0001). The tool list is 4,082 tokens
here, against 3,894 in #733's runs: tools and descriptions added since, `detail` among them.

- **On these questions 3,000 tokens holds the answer no more often than 1,000.** It shows a little
  more of the answering sections, and costs 772 tokens more a search. The budget was chosen on the
  held-out part of the golden set instead, where 1,000 tokens without a reranker loses 12 points
  of recall@5.
- **The recorded agents' searches would cost more**: 3,674 tokens a question against 2,931. Many
  asked for 10 or 20 results, and every one of those fills its 3,000 tokens.
The report is `evals/results/agent-shapes-served.json`; the run is `just agent-bench replay
--shape json --shape full1000 --shape served --recorded evals/results/agent.json`.

## Measured with models

On 16 December 2026 the agent benchmark asked its 60 questions with `served` and with the JSON
(`bm25`), BM25 without a reranker, judge `z-ai/glm-5.3`
([The shipped search text](../benchmark/agent/result-shapes.md#the-shipped-search-text-748)).
`claude-sonnet-5.5`'s JSON answers are its 2 December run's.

| Agent | Accuracy, JSON | with the text | McNemar | Tool calls | Input tokens |
|---|---|---|---|---|---|
| `gpt-oss-120b` | 75.0% | 78.3% | +3.3, p 0.61 | 4.12 to 3.15 | -39% (p 0.0001) |
| `claude-haiku-5.5` | 86.7% | 90.0% | +3.3, p 0.55 | 3.78 to 2.38 | -25% (p 0.0001) |
| `claude-sonnet-5.5` | 93.3% | 91.7% | -1.7, p 0.69 | 2.95 to 2.07 | -25% (p 0.0001) |

Accuracy is not significantly worse for any of the three, and each made about one tool call
fewer a question: the answering chunk comes with the search, so the agents stopped reading it.

