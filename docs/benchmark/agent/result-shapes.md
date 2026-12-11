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
      three agents. Accuracy rose 13.3 points for `claude-sonnet-5.5` (p = 0.012) and did not
      change significantly for the other two (+8.3 and -8.3): [below](#with-models).
    - The instructions candidate changed no accuracy in this harness, and the nothing-found
      line is not shown to matter.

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

These runs were judged on the old rubric, which needed every listed fact. They have not been
judged again on the facts each question asks for (#749), so their accuracies are not comparable
with the recorded run's on [Every table](results.md).

Against `bm25` (the server as shipped) on the same questions: accuracy by McNemar's test, the
rest by a paired permutation test. **Bold**: significant at 5%. No correction for the nine
comparisons.

| Agent | Shape | Accuracy | Against `bm25` | Gained / lost | Tool calls | Tool-result tokens | Input tokens |
|---|---|---|---|---|---|---|---|
| `gpt-oss-120b` | `bm25` | 41.7% [30.0, 55.0] | | | 4.17 | 7,931 | 39,986 |
| | `full1000` | 50.0% [36.7, 63.3] | +8.3 [-1.7, +18.3], p 0.11 | 7 / 2 | -0.20, p 0.52 | -1,466, p 0.12 | **-7,681** [-15,310, -1,104], p 0.035 |
| | `hints` | 36.7% [25.0, 50.0] | -5.0 [-15.0, +5.0], p 0.34 | 3 / 6 | +0.28, p 0.26 | +89, p 0.91 | +3,529, p 0.37 |
| | `full1000+few+nothing+hints` | 46.7% [33.3, 58.4] | +5.0 [-5.0, +15.0], p 0.34 | 6 / 3 | **+1.00** [+0.27, +1.83], p 0.013 | **-2,645** [-4,677, -552], p 0.013 | **-11,375** [-19,537, -2,967], p 0.0058 |
| `claude-haiku-5.5` | `bm25` | 75.0% [63.3, 85.0] | | | 3.80 | 2,852 | 36,472 |
| | `full1000` | 66.7% [55.0, 78.3] | -8.3 [-20.0, +5.0], p 0.21 | 5 / 10 | **-1.15** [-1.40, -0.90], p 0.0001 | **-812** [-1,149, -512], p 0.0001 | **-9,708** [-12,215, -7,475], p 0.0001 |
| | `hints` | 75.0% [63.3, 85.0] | +0.0 [-10.0, +10.0], p 1 | 4 / 4 | **+0.68** [+0.45, +0.97], p 0.0001 | +225, p 0.29 | **+4,704** [+2,074, +7,941], p 0.0009 |
| | `full1000+few+nothing+hints` | 66.7% [55.0, 78.3] | -8.3 [-20.0, +5.0], p 0.21 | 5 / 10 | **-0.73** [-1.00, -0.47], p 0.0001 | **-648** [-972, -333], p 0.0001 | **-21,092** [-22,696, -19,474], p 0.0001 |
| `claude-sonnet-5.5` | `bm25` | 71.7% [60.0, 83.3] | | | 2.95 | 2,618 | 33,731 |
| | `full1000` | 85.0% [75.0, 93.3] | **+13.3** [+3.3, +23.3], p 0.012 | 9 / 1 | **-0.77** [-0.97, -0.57], p 0.0001 | **-490** [-676, -292], p 0.0001 | **-8,225** [-9,835, -6,608], p 0.0001 |

Without documentation the three answered 10.0%, 28.3% and 45.0%.

### What the runs say

- **`full1000` costs less with every model.** Input tokens fell by 7,700 to 9,700 a question
  (19% to 27%), significantly for all three. The two Claude models made about one tool call
  fewer and read 19% and 28% fewer tokens of tool results.
- **Accuracy went three ways:** up 13.3 points for Sonnet (significant on its own, one of
  nine tests), up 8.3 for `gpt-oss-120b` and down 8.3 for Haiku, neither significant. On 60
  questions that is "not shown worse", and not a gain to count on.
- **Why Haiku lost ten.** With the chunk in the search result it stopped after one search:
  `read_chunk` calls fell from 65 to 1. Seven of the ten lost answers are right and lack a
  fact the question does not ask for, the same pattern as in
  [the failure report](failures.md#the-golden-case-asks-more-than-the-question). One was
  graded `wrong` for "inventing" `npx install-electron --no`, which the pinned documentation
  has; one for an option the pinned documentation names only in an old migration guide. One
  answered an unanswerable question.
- **`hints` did not help.** The instructions candidate changed no accuracy and made both
  models search more (131 searches against 89 for Haiku). In this harness the agent is
  already told to search, so the text's main job, getting a model to search at all, is not
  tested here.
- **The combined shape** adds four tools and the nothing-found line to `full1000`. Its input
  fell furthest (58% for Haiku: the tool list is on every request), and accuracy moved as
  with `full1000`. `gpt-oss-120b` made one call more with it: without `view_article` and
  `list_articles` it used `read_chunk` 46 times.
- **The nothing-found line is not shown to matter:** right refusals on the 10 unanswerable
  questions were 10 with it and 9 without for Haiku, 6 and 8 for `gpt-oss-120b`.

Tool-result tokens a question, the measure of #734: 2,618 to 2,852 for the Claude models as
shipped, 2,040 to 2,128 with `full1000`. A third of today's would be about 900.

## Not measured

- Claude Code as the harness (#497), and so whether an agent searches at all when nothing
  tells it to. The harness benchmark records the share of runs that called the documentation
  server; the instructions candidate should be judged there.
- `passage`, `text` alone, `detail`, `few` and `brief` with a model. The no-model numbers
  rank them; the budget went to the arms above.
- More than one sample per answer. The recorded run's re-runs moved four to six answers each
  way with nothing changed ([What each run found](findings.md)).
