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
    - The shipped search text (#748) asked with all three agents: accuracy +3.3, +3.3 and -1.7
      points (p 0.61, 0.55, 0.69), about one tool call fewer and 25% to 39% fewer input tokens a
      question (p 0.0001): [below](#the-shipped-search-text-748).
    - The weak-match signal (#747) on the 54 unanswerable questions: it fired on 91% to 98% of
      them and changed no agent's refusals (`gpt-oss-120b` 23 wrong both ways, p 1; Haiku 4
      against 5, p 0.75): [below](#the-weak-match-signal-747).
    - The shipped text after a reranker (3 results, at most 1,000 tokens), asked of
      `claude-sonnet-5.5`: it read 46% fewer tool-result tokens than with the unreranked text
      (p 0.0001), and accuracy was level, 20 of 22 both ways. The run stopped at 22 of 60
      questions when the credit ran out:
      [below](#the-shipped-text-after-a-reranker-734).
    - All 60 questions asked of `qwen4-35b-a3b` on the owner's own server: with the reranked text it
      read 33% fewer tool-result tokens than with the unreranked text (p 0.0002), and accuracy was
      not significantly different (44 against 39 of 60, p 0.21). The same model also reranked and
      judged: [below](#the-reranked-text-with-a-local-model-734).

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
| `served` | `search_docs` and `read_chunk` as the server sends their text (#748), as a client that reads the text blocks shows them; the harness renders it with the server's own function. No budget; only with `few`, `brief`, `hints`, `quiet` |
| `quiet` | `served` without the weak-match signal (#747): the control for it |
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
picks its own. Only 3 results ran here. `claude-sonnet-5.5` was asked later, with the shipped
text after a reranker ([below](#the-shipped-text-after-a-reranker-734)).

## The shipped search text (#748)

#798 made the text of `search_docs` the best chunks whole, in rank order, within 3,000 tokens
without a reranker ([Whole sections in the search result](../../decisions/search-text.md)).
pydantic-ai hands its agents the structured content, so `served` gives them the text as the
server sends it, rendered by the server's own function. `bm25` is the structured content as
JSON, which is what every agent saw before #798.

The same 60 questions, asked on 16 December 2026 through OpenRouter, ExactDocs at `c3138fcf15d0`,
judge `z-ai/glm-5.3`, thinking `medium`, BM25 with no reranker:

- `gpt-oss-120b` and `claude-haiku-5.5` ran both configurations in one run.
- `claude-sonnet-5.5` ran `served` only. Its `bm25` answers are the 2 December run's above
  (`agent-shapes-run-b.json`, judged again on 11 December by the same judge and rubric), paired
  on the same questions with `--resume-from`. With `bm25`'s result unchanged since then for a
  search without a reranker, this saves about $4.6. It also adds two weeks of provider drift to
  the comparison.

The reports are `evals/results/agent-served.json` and `agent-served-sonnet.json`. Against `bm25`
on the same questions, accuracy by McNemar's test, the rest by a paired permutation test;
**bold** significant at 5%:

| Agent | Configuration | Accuracy | Against `bm25` | Gained / lost | Tool calls | Tool-result tokens | Input tokens |
|---|---|---|---|---|---|---|---|
| `gpt-oss-120b` | `bm25` | 75.0% [63.3, 85.0] | | | 4.12 | 9,458 | 39,539 |
| | `served` | 78.3% [68.3, 88.3] | +3.3 [-8.3, +15.0], p 0.61 | 8 / 6 | **-0.97** [-1.32, -0.62], p 0.0001 | **-5,124** [-7,149, -3,327], p 0.0001 | **-15,429** [-22,222, -9,557], p 0.0001 |
| `claude-haiku-5.5` | `bm25` | 86.7% [78.3, 95.0] | | | 3.78 | 2,902 | 38,680 |
| | `served` | 90.0% [81.7, 96.7] | +3.3 [-6.7, +13.3], p 0.55 | 6 / 4 | **-1.40** [-1.63, -1.15], p 0.0001 | -108 [-594, +337], p 0.68 | **-9,828** [-11,937, -7,664], p 0.0001 |
| `claude-sonnet-5.5` | `bm25` (2 December) | 93.3% [86.7, 98.3] | | | 2.95 | 2,618 | 33,731 |
| | `served` | 91.7% [83.3, 98.3] | -1.7 [-8.3, +5.0], p 0.69 | 2 / 3 | **-0.88** [-1.10, -0.67], p 0.0001 | **-345** [-594, -95], p 0.0097 | **-8,404** [-10,244, -6,494], p 0.0001 |

What it says:

- **Accuracy is not worse** with the shipped text for any of the three agents: +3.3, +3.3 and
  -1.7 points, none significant. On 60 questions that is "not shown worse", as for `full1000`.
- **Every agent made about one tool call fewer** a question, and read 25% to 39% fewer input
  tokens. The answering chunk is in the search result, so the reads stop: `read_chunk` calls
  fell from 66 to 0 for Haiku and from 48 to 1 for Sonnet, and `gpt-oss-120b`'s `read_article`
  calls from 57 to 13.
- **Tool-result tokens fell where an agent used to read whole articles.** For `gpt-oss-120b`
  they more than halved (9,458 to 4,334 a question). For Haiku they did not change: a search
  without a reranker carries up to 3,000 tokens, about what it used to read after a smaller
  search. The saving for the Claude models is the tool calls, each of which resends the
  conversation.
- Right refusals on the 10 unanswerable questions: 6 and 6 for `gpt-oss-120b`, 8 and 10 for
  Haiku, 9 and 10 for Sonnet.

## The weak-match signal (#747)

A reranked search says `weak match` when its best candidate scored under the threshold measured
for its reranker ([A weak best match after reranking](../../decisions/weak-match.md)). Do agents
answer unanswerable questions wrongly less often with it?

All 54 unanswerable golden cases, asked on 16 December 2026 through OpenRouter, ExactDocs at
`c3138fcf15d0` with this branch's `quiet` switch, judge `z-ai/glm-5.3`, thinking `medium`. Both
configurations rerank BM25's candidates with `claude-haiku-5.5` as the LLM judge
(`rerank_with=judge`, threshold 0.9) and hand the agent the served text:

- `weak`: as shipped, so the text's first line ends in `; weak match` when the signal fires;
- `quiet` (`served+quiet`): the same search with the signal taken out, the control.

The judge was not the first choice. `jina-reranker-v3` ran first, but Jina's account ran out of
credit after a few questions (HTTP 402 on every rerank), and the local
`gte-reranker-modernbert-base` took 100 to 350 s a question on this Mac's CPU and timed out
under load. Every answer with a search that was not reranked (a reranker failure, or the
server's own spend cap) was dropped and asked again, so every search of the report was
reranked. The report is `evals/results/agent-weak-match.json`.

| Agent | Configuration | Wrong or no answer | Right refusals | Questions the signal fired on | With `weak` against `quiet` |
|---|---|---|---|---|---|
| `gpt-oss-120b` | `weak` | 23 of 54 (42.6%) | 57.4% [44.4, 70.4] | 49 (91%) | +0.0 [-13.0, +13.0], 6 / 6, p 1 |
| | `quiet` | 23 of 54 (42.6%) | 57.4% [44.4, 70.4] | 47 (87%), not shown | |
| `claude-haiku-5.5` | `weak` | 4 of 54 (7.4%) | 92.6% [85.2, 98.1] | 53 (98%) | +1.9 [-9.3, +13.0], 5 / 4, p 0.75 |
| | `quiet` | 5 of 54 (9.3%) | 90.7% [81.5, 98.1] | 53 (98%), not shown | |

Right refusals by McNemar's test, gained / lost with the signal. "Fired on" counts a question
when any of its searches was weak; the agents' first search was weak for 40 or 41 of the 54.

What it says:

- **The signal did not make either agent refuse more often.** `gpt-oss-120b` answered 23 of the
  54 wrongly with it and without it; 6 questions went each way. Haiku went from 5 wrong answers
  to 4, not significant.
- **It fired on almost every question**, so it was there to read: 65% to 74% of all searches
  were weak. `gpt-oss-120b` searched 5.1 times a question with it and 5.3 without, and the
  signal did not end its searches sooner.
- **Haiku already refuses** 91% of these questions without the signal, which leaves it little
  to gain. `gpt-oss-120b` answered 23 wrongly in each configuration, though the signal fired on
  most of those questions too.
- The agents got the signal as the served text shows it, with no explanation. The server's
  instructions say what `weak_match` means, but this harness does not pass a server's
  instructions to the agent (Claude Code does). The signal with them is not measured.
- The answerable questions were not asked: the threshold flags about 5% of them for the judge
  ([held-out part](../../decisions/weak-match.md#decision)), and whether an agent then refuses
  a question it could answer is not measured here.

## The shipped text after a reranker (#734)

With a reranker, a search that names no size returns 3 results (#768), and the served text
holds at most 1,000 tokens of whole chunks (#798). Without one it holds up to 3,000. #785 asked
the smaller default of two agents as JSON, before the text shipped. This run asks
`claude-sonnet-5.5` the same questions with the text as shipped after a reranker.

It ran on 17 December 2026 through OpenRouter, with ExactDocs at `eb483fb43ad7`, judge
`z-ai/glm-5.3` and thinking `medium`:

- `rerank`: the served text, with `claude-haiku-5.5` reranking BM25's candidates as the LLM judge
  (`rerank_with=judge`, a 30 s timeout). Jina's account has no credit, and the local
  `gte-reranker-modernbert-base` is too slow on this Mac's CPU. The default size is the same
  whichever reranker runs. Every search in the answers below was reranked; none fell back.
- `served` and `bm25` are Sonnet's answers from [the runs above](#the-shipped-search-text-748)
  (16 and 2 December), paired with `--resume-from`.
- The questions are the same 60. #954 added cases to the golden set after those runs, and that
  moves the seed-495 sample, so the run read the cases as of `c3138fcf15d0` (`--cases`).

**The run is incomplete.** The OpenRouter account ran out of credit after 22 of the 60
questions (zod 12, electron 10). The other 38 failed with HTTP 402 and are recorded as provider
errors, so they are left out of every rate and test. Running the same command with
`--resume-from evals/results/agent-result-size-sonnet.json` asks only those 38. The report is
`evals/results/agent-result-size-sonnet.json`; its per-configuration tables mix the 60 earlier
answers with the 22 new ones. The table below pairs the 22 only:

| Configuration | Accuracy | Gained / lost | Tool calls | Tool-result tokens | Input tokens |
|---|---|---|---|---|---|
| `bm25` (2 December, JSON) | 20 of 22 | | 2.91 | 2,406 | 31,641 |
| `served` (16 December) | 20 of 22 | | 2.18 | 2,264 | 26,126 |
| `rerank`, against `served` | 20 of 22, +0.0 [-13.6, +13.6], p 1 | 1 / 1 | -0.14, p 0.50 | **-1,036** [-1,465, -652], p 0.0001 | **-2,948** [-5,492, -1,213], p 0.0004 |
| `rerank`, against `bm25` | | 1 / 1, p 1 | **-0.86**, p 0.0037 | **-1,178** [-1,638, -750], p 0.0001 | **-8,462**, p 0.0001 |

Accuracy is tested with McNemar's test, the rest with a paired permutation test. **Bold** is
significant at 5%.

What it says:

- **Sonnet read less than half the tool-result tokens** with the reranked text: 1,228 tokens a
  question against 2,264 with the text unreranked and 2,406 with the old JSON. Its 26 searches
  averaged 770 tokens, and one named a `limit`. It made no more calls to make up for that.
- **No loss in accuracy was seen**, but 22 questions settle little. One answer went each way,
  and the interval still allows a 13.6-point loss.
- **A third is not reached on the agent benchmark.** Against the old JSON, Sonnet's tool-result
  tokens are 51% of what they were (Haiku's were 83% in #785, as JSON). The smallest size asked
  of an agent with no significant loss is the shipped reranked default: 3 results, or 1,000
  tokens of text. Nothing smaller was asked. The scripted replay suggests a 500-token budget
  holds the whole answer less often (44% of answerable questions against 62%,
  [Reaching the answer](#reaching-the-answer)).
- `gpt-oss-120b` with the reranked text was not asked, because the credit ran out first. Its
  tool-result tokens did not fall with the reranked JSON (#785), and they halved with the text
  unreranked (9,458 to 4,334, p 0.0001, [above](#the-shipped-search-text-748)). Whether the
  reranked text lowers them further is open.

## The reranked text with a local model (#734)

The run above stopped at 22 questions. This one asks all 60 with the same three configurations and
the same tests, using a model on the owner's own server, so it cost nothing. It ran on 22 December
2026 with ExactDocs at `37010f00` and the golden cases as of `c3138fcf15d0`.

`qwen4-35b-a3b` had three jobs: it answered as the agent, reranked BM25's candidates in `rerank`
(`rerank_with=judge`, a 120 s timeout), and judged every answer. Every search in `rerank` was
reranked. No answer was lost to a provider error.

| Configuration | Accuracy | Right refusals | Tool calls | Tool-result tokens | Input tokens |
|---|---|---|---|---|---|
| `bm25` (JSON, 5 results) | 45 of 60 (75.0%) | 7 of 10 | 3.53 | 2,731 | 27,772 |
| `served` (text, at most 3,000 tokens) | 39 of 60 (65.0%) | 7 of 10 | 2.55 | 2,760 | 22,163 |
| `rerank` (text, 3 results, at most 1,000 tokens) | 44 of 60 (73.3%) | 5 of 10 | 3.03 | 1,846 | 22,816 |

The paired differences, accuracy by McNemar's test and the rest by a paired permutation test.
**Bold** is significant at 5%.

| Compared | Accuracy | Gained / lost | Tool calls | Tool-result tokens | Input tokens |
|---|---|---|---|---|---|
| `rerank` with `served` | +8.3 [-3.4, +21.7], p 0.21 | 10 / 5 | **+0.48** [+0.10, +0.93], p 0.022 | **-914** [-1,291, -533], p 0.0002 | +653 [-2,706, +4,687], p 0.77 |
| `rerank` with `bm25` | -1.7 [-13.3, +10.0], p 0.79 | 6 / 7 | **-0.50** [-0.88, -0.02], p 0.022 | **-885** [-1,512, -407], p 0.0003 | **-4,956** [-7,796, -1,007], p 0.0014 |
| `served` with `bm25` | -10.0 [-23.3, +3.3], p 0.17 | 6 / 12 | **-0.98** [-1.25, -0.70], p 0.0001 | +29 [-486, +450], p 0.92 | **-5,609** [-7,697, -3,171], p 0.0001 |

What it says:

- The smaller results cost a third fewer tool-result tokens than either larger one. A search that
  named no `limit` averaged 750 tokens reranked, 1,596 unreranked and 1,044 as JSON.
- Accuracy was not significantly worse. Against `served` the interval leaves room for a loss of
  about 3 points, against `bm25` for one of about 13.
- The agent made about one more tool call in every two questions than with `served`, so its total
  input did not fall. The reranker's own input, 9,000 to 13,000 tokens a search in the pilot, is
  not in these numbers.
- `served` lost 12 answers that `bm25` had right and gained 6. That is not significant, but it
  points the other way from the first two agents [above](#the-shipped-search-text-748).

### The smallest size that is safe

- On the golden set's held-out part (133 answerable questions, measured in #743) the smallest size
  with no quality metric significantly worse is two reranked chunks, about 650 tokens. Three
  chunks, 971 tokens or 28% of the ten BM25 chunks returned before, ship because that part can only
  confirm losses of about 8 points
  ([How little a search can return](../retrieval/variants.md#how-little-a-search-can-return-734)).
- On the agent benchmark the smallest size asked is the shipped default after a reranker: 3
  results, at most 1,000 tokens of text. No agent's accuracy was significantly worse with it.
  Nothing smaller was asked, so a smaller size may be safe too.
- A third of the earlier size is reached per search on the held-out part, and not in what an agent
  reads per question. There the reranked text left 68% of the JSON's tool-result tokens for
  `qwen4-35b-a3b`, and 51% for `claude-sonnet-5.5` on its 22 questions.

### Limits of this run

- One model answered, reranked and judged. It may favour its own answers. All three configurations
  share the judge, so the comparison is paired, but the accuracies cannot be compared with those of
  the runs above, which `glm-5.3` judged.
- The judge agrees only moderately with `glm-5.3`: on 38 of 50 answers for right or not. It was the
  stricter one in all 12 others ([Checking the local judge](judge.md#checking-the-local-judge-734)).
- The reranker was an LLM. The run says nothing about the order `gte-reranker-modernbert-base` or
  `jina-reranker-v3` would give.
- `rerank` differs from `served` in the order of the results and in their size, so the two effects
  cannot be told apart.
- The model thought at its server's default. The runs above asked for `medium`, which pydantic-ai
  does not send for a model it does not know.

### Running it again

The report is `evals/results/agent-result-size-local.json`. The server speaks the OpenAI API through
LiteLLM, which still lists the model under an old alias, `qwen3.8-27b`. Every answer's
`x-litellm-model-name` header said `qwen4-35b-a3b`, with no fallback. The requests went through a
small local proxy (the `127.0.0.1` address in the report) that replaced the alias with the real
name, refused answers from any other model, and let two requests through at a time. With a server
that lists the model under its own name, no proxy is needed:

```bash
git archive c3138fcf15d0 packages/exactdocs/evals/golden | tar -x -C <folder>
export OLLAMA_BASE_URL=<server>/v1 OLLAMA_API_KEY=...
export EXACTDOCS_AI__PROVIDERS__OWN__KIND=vllm EXACTDOCS_AI__PROVIDERS__OWN__BASE_URL=<server>/v1
export EXACTDOCS_AI__PROVIDERS__OWN__API_KEY=...
just agent-bench run --agent-model ollama:qwen4-35b-a3b --judge-model ollama:qwen4-35b-a3b \
  --arm exactdocs --retrieval bm25:mode=bm25 --retrieval served:mode=bm25,shape=served \
  --retrieval rerank:mode=bm25,rerank_with=judge,judge.model=own:qwen4-35b-a3b,judge.timeout=120,shape=served \
  --per-stratum 2 --concurrency 2 \
  --cases <folder>/packages/exactdocs/evals/golden/cases \
  --corpus <folder>/packages/exactdocs/evals/golden/corpus.yaml
```

The report compares each configuration with `bm25`. The row of `rerank` with `served` comes from
the same function (`report.against_reference`) with `served` first.

## Not measured

- Claude Code as the harness (#497), and so whether an agent searches at all when nothing
  tells it to. The harness benchmark records the share of runs that called the documentation
  server; the instructions candidate should be judged there.
- `passage`, `text` alone, `detail`, `few` and `brief` with a model. The no-model numbers
  rank them; the budget went to the arms above.
- More than one sample per answer. The recorded run's re-runs moved four to six answers each
  way with nothing changed ([What each run found](findings.md)).
- `claude-sonnet-5.5` with the shipped text and the JSON on the same day, and the weak-match
  signal with the server's instructions, on answerable questions, or with Sonnet. The budget
  went to the runs above.
