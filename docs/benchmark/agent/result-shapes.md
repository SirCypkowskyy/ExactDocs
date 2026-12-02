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
    - Model runs: [below](#with-models).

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

The model runs are in progress; their tables are added here when they finish.
