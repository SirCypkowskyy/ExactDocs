# Result shapes

!!! abstract "TL;DR"
    - Candidate changes to what the ExactDocs tools show a model are built as eval-only
      *shapes* (#733): the server is not changed, the benchmark reshapes its results and tool
      list on the way to the model.
    - Measured with no model on the 60 recorded questions: a default search hands over about
      1,100 tokens of JSON and none of the answer. As compact text it is 421 tokens. With
      whole chunks, best first, under a 1,000-token budget it is 1,046 tokens and holds the
      whole answer for 62% of the answerable questions.
    - Reaching the answer then takes 2.0 tool calls instead of 3.5, and 1,197 tokens of tool
      results instead of 1,878 (both p = 0.0001).
    - The tool list is 3,894 tokens on every request of a client that loads it upfront. Four
      tools are 1,383.
    - A line on an empty result fires on 40% of the recorded unanswerable questions and on no
      answerable one. A "weak match" line by missing query words fires on 36% of the
      answerable ones: too noisy to ship as it is.
    - With models, whole chunks under 1,000 tokens cut input tokens by 19% to 27% for all
      three agents, and no accuracy changed significantly (-1.7 to -3.3 points), judged on the
      facts each question asks for (#749): [below](#with-models).
    - The instructions candidate changed no accuracy in this harness, and the nothing-found
      line is not shown to matter.
    - The shipped smaller default (#734: 3 results after a reranker) asked again with two
      agents: accuracy not worse for either, tool-result tokens 17% lower for
      `claude-haiku-5.5` (p = 0.044) and not lower for `gpt-oss-120b`, which reads whole
      articles: [below](#the-smaller-default-734).

## The shapes

A shape is the `shape` key of a retrieval configuration, switches joined with `+`
(`--retrieval full:mode=bm25,shape=full1000+few`). It is compared with the first configuration
on the same questions ([Running the agent benchmark](../../evals/agent-bench-running.md)).

| Switch | What the model is shown |
|---|---|
| `json` | the server's own result (the baseline) |
| `text` | search results and chunks as compact text: no null fields, highlight offsets, repeated commit SHAs or URLs; the server's snippets |
| `passage<N>` | text; each result carries the paragraphs of its chunk around the match, N tokens shared between the results |
| `full<N>` | text; the results carry whole chunks, best chunk first whatever its article, until N tokens are filled; the rest are listed with their chunk IDs |
| `served` | `search_docs` and `read_chunk` as the server sends their text since #748, which a client that reads the text blocks hands its model (pydantic-ai hands it the structured content, so the harness renders the text with the server's own function) |
| `detail` | `search_docs` takes `detail`: `concise`, or `detailed` for three times the budget |
| `nothing` | a search with no result says the version may not cover it, and what to do |
| `signal` | `nothing`, and a line naming the query words no result contains |
| `few` | four tools: `resolve-library-id`, `search_docs`, `read_chunk`, `read_article` (92% of the recorded agents' calls) |
| `brief` | one-sentence descriptions and only the arguments the recorded agents used |
| `hints` | the agent's instructions end with a candidate for the server's instructions: when to use the server, and how to search by identifier and by question (1,387 characters) |

A token-budget argument the model sets was not built: Context7 removed its own, and
Anthropic's guidance prefers a choice of detail over a number
([What other documentation tools return](other-tools.md#token-budgets)). `detail` stands in
for it.

## Without a model

`just agent-bench replay` asks the real server (`exactdocs serve --stdio`, BM25, the pinned
corpus) and measures two things per shape. Tokens are characters / 4.

- **A scripted policy** on each of the 60 questions: find the library, search with the
  question at its version (5 results), then read results from the top until every part of
  the answer is in the context in full. It never rephrases, so it reaches the answer on 62%
  of the 50 answerable questions (none of the 10 cross-page ones); calls and tokens are over
  those.
- **The recorded searches**: the 214 `search_docs` calls the recorded run's agents made, asked
  again and rendered in each shape.

### One search

| Shape | Search result tokens | Answer whole in the result | Answering sections' text shown | Recorded searches: tokens per question |
|---|---|---|---|---|
| `json` | 1,101 | 0% | 17% | 2,931 |
| `text` | 421 | 0% | 17% | 1,215 |
| `passage1000` | 988 | 20% | 51% | 1,856 |
| `full500` | 654 | 44% | 56% | 1,357 |
| `full750` | 864 | 58% | 69% | 1,717 |
| `full1000` | 1,046 | 62% | 73% | 2,086 |
| `full2000` | 1,583 | 62% | 76% | 3,241 |

- Of a default result's 1,101 tokens about 680 are fields a model does not use.
- A passage is a poor trade: `passage1000` costs as much as `full1000` and holds the whole
  answer a third as often. The golden sections are short (a chunk is one heading's text), so
  cutting inside them saves little.
- Beyond 1,000 tokens nothing is gained at five results.
- The recorded agents asked for 10 or 20 results on many searches, hence 2,931 tokens of
  search results a question.

### Reaching the answer

| Shape | Tool calls | Tool-result tokens | Against `json`: calls | Tool-result tokens |
|---|---|---|---|---|
| `json` | 3.48 [3.26, 3.74] | 1,878 [1,749, 2,015] | | |
| `text` | 3.48 | 1,083 [973, 1,203] | +0.00 | **-794** [-827, -764], p 0.0001 |
| `passage1000` | 2.81 | 1,478 | **-0.68** [-1.00, -0.39], p 0.0002 | **-400** [-509, -301], p 0.0001 |
| `full500` | 2.35 | 956 [847, 1,078] | **-1.13** [-1.35, -0.90], p 0.0001 | **-921** [-1,031, -815], p 0.0001 |
| `full750` | 2.06 | 1,013 [964, 1,066] | **-1.42** [-1.68, -1.19], p 0.0001 | **-865** [-984, -753], p 0.0001 |
| `full1000` | 2.00 | 1,197 [1,160, 1,232] | **-1.48** [-1.74, -1.26], p 0.0001 | **-680** [-819, -546], p 0.0001 |
| `full2000` | 2.00 | 1,617 | **-1.48**, p 0.0001 | **-260** [-436, -87], p 0.0073 |

Paired, on the 31 questions reached; a sign-flip permutation test. With 10 results a search,
the policy reaches 82% and the same order holds (`json` 4.95 calls and 4,188 tokens,
`full1000` 2.85 and 2,280).

Against #734's target of a third of today's size: no shape gets there on tool-result tokens.
The smallest, `full500`, is at 51% of `json` (956 against 1,878); `text` alone is at 58%.

### The tool list

| Shape | Tools | Tool list tokens | Estimated input tokens to the answer |
|---|---|---|---|
| `json` | 11 | 3,894 | 21,532 |
| `few` | 4 | 1,383 | 10,275 |
| `brief` | 11 | 1,072 | 8,881 |
| `few+brief` | 4 | 449 | 6,086 |
| `hints` | 11 | 3,894 (+347 of instructions) | 23,087 |
| `full1000+few` | 4 | 1,383 | 5,459 |

- The estimate adds what each model request of the scripted run carries. The tool list is
  sent with every request, so over 4.5 requests it outweighs the results.
- This holds for a client that loads every tool upfront, as the benchmark's does. Claude Code
  defers MCP tools by default and loads a description only when it finds the tool, so `few`
  and `brief` save it little ([What Claude Code does](other-tools.md#what-claude-code-does-with-them)).
  Shorter descriptions are not recommended on this evidence alone.

### The nothing-found line

| | Unanswerable questions signalled | Answerable questions signalled |
|---|---|---|
| `nothing`, the scripted search (the whole question as the query) | 0% | 0% |
| `nothing`, the recorded agents' searches | 40% (8 of 20) | 0% (0 of 97) |
| `signal`, the scripted search | 90% | 80% |
| `signal`, the recorded agents' searches | 90% | 36% |

- BM25 matches any word, so a whole question never returns nothing. An agent's narrower
  query does: `Bun`, `msgpack`, `encode(`.
- Missing query words separate the two kinds too weakly to tell an agent "this is not
  covered". A score-based signal is being measured on the golden set under #732.

## With models

The same 60 questions, asked on 2 December 2026 through OpenRouter: `openai/gpt-oss-120b`,
`anthropic/claude-haiku-5.5` and `anthropic/claude-sonnet-5.5` as agents, `z-ai/glm-5.3` as the
judge (the recorded run's judge model, another host), thinking `medium`, ExactDocs at
`1b11d7538129` and `0ce05df1ed40` (this branch with `develop` after #730). Every configuration of a model ran in the same
run, so the shaped answers are compared with that day's `bm25` answers, not with the recorded
run's. The reports are `evals/results/agent-shapes-run-a.json` and `-run-b.json`.

Both runs were judged again on 11 December 2026 with `just agent-bench rejudge`, by the same
judge, on the facts each question asks for and with the answering sections' text (#749), as the
recorded run on [Every table](results.md) was. The answers, tool calls and costs are as recorded;
the unanswerable questions keep their first grades. The first judgement needed every listed fact
and gave lower accuracies: `bm25` was 41.7%, 75.0% and 71.7% for the three agents.

Against `bm25` (the server as shipped) on the same questions: accuracy by McNemar's test, the
rest by a paired permutation test. **Bold**: significant at 5%. No correction for the nine
comparisons.

| Agent | Shape | Accuracy | Against `bm25` | Gained / lost | Tool calls | Tool-result tokens | Input tokens |
|---|---|---|---|---|---|---|---|
| `gpt-oss-120b` | `bm25` | 80.0% [70.0, 90.0] | | | 4.17 | 7,931 | 39,986 |
| | `full1000` | 78.3% [66.7, 88.3] | -1.7 [-13.3, +10.0], p 0.79 | 6 / 7 | -0.20, p 0.52 | -1,466, p 0.12 | **-7,681** [-15,310, -1,104], p 0.035 |
| | `hints` | 73.3% [61.7, 83.3] | -6.7 [-18.3, +3.3], p 0.27 | 4 / 8 | +0.28, p 0.26 | +89, p 0.91 | +3,529, p 0.37 |
| | `full1000+few+nothing+hints` | 75.0% [63.3, 85.0] | -5.0 [-16.7, +6.7], p 0.42 | 5 / 8 | **+1.00** [+0.27, +1.83], p 0.013 | **-2,645** [-4,677, -552], p 0.013 | **-11,375** [-19,537, -2,967], p 0.0058 |
| `claude-haiku-5.5` | `bm25` | 90.0% [81.7, 96.7] | | | 3.80 | 2,852 | 36,472 |
| | `full1000` | 86.7% [78.3, 95.0] | -3.3 [-11.7, +5.0], p 0.45 | 2 / 4 | **-1.15** [-1.40, -0.90], p 0.0001 | **-812** [-1,149, -512], p 0.0001 | **-9,708** [-12,215, -7,475], p 0.0001 |
| | `hints` | 85.0% [75.0, 93.3] | -5.0 [-13.3, +3.3], p 0.29 | 2 / 5 | **+0.68** [+0.45, +0.97], p 0.0001 | +225, p 0.29 | **+4,704** [+2,074, +7,941], p 0.0009 |
| | `full1000+few+nothing+hints` | 90.0% [81.7, 96.7] | +0.0 [-8.3, +8.3], p 1 | 3 / 3 | **-0.73** [-1.00, -0.47], p 0.0001 | **-648** [-972, -333], p 0.0001 | **-21,092** [-22,696, -19,474], p 0.0001 |
| `claude-sonnet-5.5` | `bm25` | 93.3% [86.7, 98.3] | | | 2.95 | 2,618 | 33,731 |
| | `full1000` | 91.7% [85.0, 98.3] | -1.7 [-8.3, +5.0], p 0.69 | 2 / 3 | **-0.77** [-0.97, -0.57], p 0.0001 | **-490** [-676, -292], p 0.0001 | **-8,225** [-9,835, -6,608], p 0.0001 |

Without documentation the three answered 18.3%, 50.0% and 53.3%.

### What the runs say

- **`full1000` costs less with every model.** Input tokens fell by 7,700 to 9,700 a question
  (19% to 27%), significantly for all three. The two Claude models made about one tool call
  fewer and read 19% and 28% fewer tokens of tool results.
- **Accuracy did not change significantly** for any agent or shape: -1.7 to -3.3 points with
  `full1000`, -5.0 to -6.7 with `hints`. On 60 questions that is "not shown worse". The first
  judgement's +13.3 for Sonnet and -8.3 for Haiku were the old rubric's: it counted facts the
  question does not ask for.
- **Haiku stopped reading.** With the chunk in the search result it stopped after one search:
  `read_chunk` calls fell from 65 to 1. The old rubric marked ten of its answers down for
  that, seven of them right but without a fact the question does not ask for
  ([the failure report](failures.md#the-golden-case-asks-more-than-the-question)). Judged on
  the asked facts it lost four and gained two.
- **`hints` did not help.** The instructions candidate changed no accuracy and made both
  models search more (131 searches against 89 for Haiku). In this harness the agent is
  already told to search, so the text's main job, getting a model to search at all, is not
  tested here.
- **The combined shape** adds four tools and the nothing-found line to `full1000`. Its input
  fell furthest (58% for Haiku: the tool list is on every request), and accuracy did not
  change significantly. `gpt-oss-120b` made one call more with it: without `view_article` and
  `list_articles` it used `read_chunk` 46 times.
- **The nothing-found line is not shown to matter:** right refusals on the 10 unanswerable
  questions were 10 with it and 9 without for Haiku, 6 and 8 for `gpt-oss-120b`.

Tool-result tokens a question, the measure of #734: 2,618 to 2,852 for the Claude models as
shipped, 2,040 to 2,128 with `full1000`. A third of today's would be about 900.

## The smaller default (#734)

#768 made a search that names no size smaller: after a reranker `search_docs` returns 3 results
instead of 5 and `query-docs` answers within 1,000 tokens instead of 10,000; without one
`search_docs` keeps 5 and `query-docs` gets 3,000 ([Smaller search results by
default](../../decisions/result-size.md)). The second scenario of #734 asks whether an agent is as
accurate with that, and reads fewer tokens of tool results.

The same 60 questions, asked on 11 December 2026 through OpenRouter, ExactDocs at `64d8bbab878f`
(`develop` with #768, #781 and #745), one run for both configurations of a model:

- `bm25`: the server with no reranker, as most instances run it. For the recorded agents it
  differs from the server before #768 only in `query-docs`' budget, which they called once in
  about 650 calls in the runs above.
- `rerank`: the same with `jina-reranker-v3` as the reranker (Jina's API, `top_n` 32, a 10 s
  timeout), so every default search returns 3 results. The local
  `gte-reranker-modernbert-base` takes 10 to 20 s a search on this Mac's CPU and would time
  out; the default size is the same whichever reranker reorders.
- Agents `openai/gpt-oss-120b` and `anthropic/claude-haiku-5.5`, judge `z-ai/glm-5.3`, thinking
  `medium`, as in the runs above. All three are paid models: OpenRouter has no free variant of
  any of them. `claude-sonnet-5.5` did not run: both of its configurations cost about $9, over
  what the budget had left.
- Jina's API answered 15 of the first run's 209 reranked searches with HTTP 429 (all zod, the
  largest chunks), and those searches kept BM25's 5 results. The 9 questions they touched were
  asked again one at a time (`--resume`), with no failure.

The report is `evals/results/agent-result-size.json`. Against `bm25` on the same questions,
accuracy by McNemar's test, the rest by a paired permutation test; **bold** significant at 5%:

| Agent | Configuration | Accuracy | Against `bm25` | Gained / lost | Tool calls | Tool-result tokens | Input tokens |
|---|---|---|---|---|---|---|---|
| `gpt-oss-120b` | `bm25` | 73.3% [61.7, 83.3] | | | 3.82 | 7,572 | 34,575 |
| | `rerank` | 78.3% [68.3, 88.3] | +5.0 [-5.0, +15.0], p 0.34 | 6 / 3 | +0.25, p 0.46 | +863 [-1,204, +3,052], p 0.46 | +3,187, p 0.58 |
| `claude-haiku-5.5` | `bm25` | 90.0% [81.7, 96.7] | | | 3.70 | 3,148 | 37,148 |
| | `rerank` | 91.7% [83.3, 98.3] | +1.7 [-5.0, +8.3], p 0.69 | 3 / 2 | -0.05, p 0.78 | **-533** [-1,110, -48], p 0.044 | -1,609, p 0.2 |

Tool-result tokens a question by tool (characters / 4 of what each call returned):

| Agent | Configuration | Searches with no `limit` | tokens each | Searches with a `limit` | `read_article` and `view_article` |
|---|---|---|---|---|---|
| `gpt-oss-120b` | `bm25` | 14 | 899 | 97 | 5,378 a question |
| | `rerank` | 35 | 633 | 84 | 6,417 a question |
| `claude-haiku-5.5` | `bm25` | 57 | 993 | 36 | 699 a question |
| | `rerank` | 60 | 630 | 33 | 483 a question |

What it says:

- **Accuracy is not worse** with the smaller default, for either agent; both gained a little,
  neither significantly.
- **Haiku read 17% fewer tokens of tool results** (533 a question, p = 0.044). A search it left
  at the default fell from 993 tokens to 630, and it did not search or read more to make up.
- **`gpt-oss-120b` read no fewer.** It names a `limit` (10 or 20) on most searches, so the
  default reaches few of them, and most of its tool results are whole articles. Those varied
  more between the two runs (5,378 and 6,417 tokens a question) than the searches could save.
- A default search after the reranker is about 630 tokens as JSON, against about 1,000 for five
  results; as compact text it would be smaller still ([One search](#one-search), #748).

So the scenario holds for an agent that leaves the size to the server, and not for one that
picks its own. The criterion of a smallest size on the agent benchmark is open: only 3 results
ran here, and `claude-sonnet-5.5` did not.

## The shipped text (#748)

#748 shipped whole chunks in `search_docs`' text, within 1,000 tokens after a reranker and 3,000
without ([Whole sections in the search result](../../decisions/search-text.md)). The `served`
shape renders what the server sends with the server's own function. Replayed with no model on the
same 60 questions and the same server (BM25, so the 3,000-token budget), on 12 December 2026:

| Shape | Search result tokens | Answer whole in the result | Answering sections' text shown | Tool calls to the answer | Tool-result tokens | Estimated input tokens | Recorded searches: tokens per question |
|---|---|---|---|---|---|---|---|
| `json` | 1,101 | 0% | 17% | 3.48 | 1,878 | 22,380 | 2,931 |
| `full1000` | 1,046 | 62% | 73% | 2.00 | 1,197 | 13,557 | 2,086 |
| `served` | 1,862 | 62% | 77% | 2.00 | 1,856 | 14,216 | 4,019 |

Against `json` on the same questions: `served` needs 1.48 calls fewer (p 0.0001) and an estimated
8,163 input tokens fewer (p 0.0001); its tool-result tokens to the answer do not differ (-21
[-242, +211], p 0.85); one search is 761 tokens larger (p 0.0001). The tool list is 4,082 tokens
here, against 3,894 in the runs above: tools and descriptions added since, `detail` among them.

- **On these questions 3,000 tokens holds the answer no more often than 1,000.** It shows a little
  more of the answering sections, and costs 816 tokens more a search. The budget was chosen on the
  held-out part of the golden set instead, where 1,000 tokens without a reranker loses 12 points
  of recall@5.
- **The recorded agents' searches would cost more**: 4,019 tokens a question against 2,931. Many
  asked for 10 or 20 results, and every one of those fills its 3,000 tokens.
- The run with models that #748 asks for (`shape=served` on the three agents) is still to do.

The report is `evals/results/agent-shapes-served.json`.

## Not measured

- Claude Code as the harness (#497), and so whether an agent searches at all when nothing
  tells it to. The harness benchmark records the share of runs that called the documentation
  server; the instructions candidate should be judged there.
- `passage`, `text` alone, `detail`, `few` and `brief` with a model. The no-model numbers
  rank them; the budget went to the arms above.
- More than one sample per answer. The recorded run's re-runs moved four to six answers each
  way with nothing changed ([What each run found](findings.md)).
