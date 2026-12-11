# Agent benchmark

60 golden questions (2 per kind and project, seed 495) per agent model and arm (exactdocs); judge `openrouter:z-ai/glm-5.3`; ExactDocs 0.1.1.post420.dev0+64d8bbab at `64d8bbab878f`; at most 20 model requests per question; thinking: medium. 231 of the answers were kept from an earlier run (`--resume`).

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 90.0 % [81.7, 96.7] | 45 | 5 | 1 | 9 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 9 (90.0 % [70.0, 100.0]) | 52.0 % [38.0, 66.0] | 0 | 3.7 [3.45, 3.967] | 89.7 % [84.3, 94.5] |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (rerank) | 91.7 % [83.3, 98.3] | 45 | 4 | 1 | 10 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 10 (100.0 % [100.0, 100.0]) | 52.0 % [38.0, 66.0] | 0 | 3.65 [3.383, 3.917] | 83.5 % [77.7, 89.0] |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 73.3 % [61.7, 83.3] | 38 | 7 | 8 | 6 | 1 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 6 (60.0 % [30.0, 90.0]) | 32.0 % [20.0, 46.0] | 0 | 3.817 [3.383, 4.3] | 71.2 % [62.8, 78.8] |
| `openrouter:openai/gpt-oss-120b` | exactdocs (rerank) | 78.3 % [68.3, 88.3] | 40 | 7 | 5 | 7 | 1 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 7 (70.0 % [40.0, 100.0]) | 42.0 % [28.0, 56.0] | 0 | 4.067 [3.5, 4.783] | 73.8 % [66.7, 80.3] |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 0 of 60 | 0 | - |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (rerank) | 0 of 60 | 0 | - |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 1 of 60 | 1 | `read_article` 1 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (rerank) | 0 of 60 | 0 | - |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 7.2 [6.9, 7.6]; p50 7.0; p95 10.0 | 37,148 [35,006, 39,381]; p50 34,360; p95 53,181 | 864 [804, 928]; p50 828; p95 1,404 | 227 [200, 256]; p50 217; p95 442 | 0.01901 [0.01792, 0.02014]; p50 0.01765; p95 0.02704 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (rerank) | 7.8 [7.4, 8.3]; p50 7.6; p95 11.4 | 35,539 [33,398, 37,795]; p50 33,655; p95 50,907 | 834 [772, 900]; p50 812; p95 1,199 | 210 [181, 240]; p50 192; p95 391 | 0.01819 [0.01709, 0.01934]; p50 0.01728; p95 0.02627 | 0 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 9.5 [7.9, 11.3]; p50 7.0; p95 25.0 | 34,575 [28,321, 41,791]; p50 25,518; p95 80,407 | 749 [666, 844]; p50 688; p95 1,293 | 385 [340, 433]; p50 344; p95 702 | 0.00383 [0.00319, 0.00458]; p50 0.00283; p95 0.00868 | 0 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (rerank) | 11.1 [8.9, 13.5]; p50 7.3; p95 28.5 | 37,763 [29,675, 49,108]; p50 25,996; p95 83,903 | 773 [654, 952]; p50 648; p95 1,237 | 398 [352, 447]; p50 367; p95 763 | 0.00416 [0.00331, 0.00538]; p50 0.00290; p95 0.00883 | 0 |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 3.70 [3.45, 3.97]; p50 4.00; p95 5.00 | 3,148 [2,679, 3,702]; p50 2,412; p95 6,085 | 3,982 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (rerank) | 3.65 [3.38, 3.92]; p50 3.00; p95 6.00 | 2,616 [2,256, 3,001]; p50 2,173; p95 5,529 | 3,982 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 3.82 [3.38, 4.30]; p50 3.00; p95 7.00 | 7,572 [5,902, 9,469]; p50 5,043; p95 21,078 | 3,982 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (rerank) | 4.07 [3.50, 4.78]; p50 3.00; p95 7.00 | 8,434 [6,540, 10,544]; p50 5,388; p95 27,380 | 3,982 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (rerank) | bm25 | +1.7 [-5.0, +8.3] | 3 / 2 | 0.69 | -0.05 [-0.28, +0.18]; p 0.78 | **-533** [-1,110, -48]; p 0.044 | -1,609 [-4,038, +747]; p 0.2 | -30 [-68, +6]; p 0.11 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (rerank) | bm25 | +5.0 [-5.0, +15.0] | 6 / 3 | 0.34 | +0.25 [-0.27, +0.85]; p 0.46 | +863 [-1,204, +3,052]; p 0.46 | +3,187 [-5,432, +13,591]; p 0.58 | +24 [-68, +150]; p 0.78 |

## Accuracy per kind

| Agent model | Arm | conceptual | cross-page | how-to | identifier-lookup | unanswerable | version-change |
|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (rerank) | 100.0 % [100.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 90.0 % [70.0, 100.0] (10) | 50.0 % [20.0, 80.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 60.0 % [30.0, 90.0] (10) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (rerank) | 90.0 % [70.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 66.7 % [41.7, 91.7] (12) | 91.7 % [75.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (rerank) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 33.3 % [8.3, 58.3] (12) | 75.0 % [50.0, 100.0] (12) | 75.0 % [50.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (rerank) | 50.0 % [25.0, 75.0] (12) | 83.3 % [58.3, 100.0] (12) | 75.0 % [50.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) |

## Runs without an answer

2 runs: `no_answer` is the agent's (a miss, counted), `error` the provider's or the judge's (left out of every rate and test).

| Agent model | Arm | Case | Grade | Why |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | zod v4.0.17: How do I define a two-way schema so I can decode an ISO string into a Date and .encode() it back? | no_answer | no answer: UnexpectedModelBehavior: Exceeded maximum output retries (1) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (rerank) | zod v4.0.17: How do I define a two-way schema so I can decode an ISO string into a Date and .encode() it back? | no_answer | no answer: UsageLimitExceeded: The next request would exceed the request_limit of 20. Consider raising the limit, or see the docs on usage limits for budget-awa |

## Documentation servers

- **exactdocs (bm25)**: server: exactdocs serve --stdio; version: 0.1.1.post420.dev0+64d8bbab; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 15929
- **exactdocs (rerank)**: server: exactdocs serve --stdio; version: 0.1.1.post420.dev0+64d8bbab; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 15929

## Retrieval configurations

- **bm25**: `EXACTDOCS_AI__MODE=bm25`; searches answered by bm25: 208
- **rerank**: `EXACTDOCS_AI__MODE=bm25`, `EXACTDOCS_AI__RERANKER__MODEL=jina:jina-reranker-v3`, `EXACTDOCS_AI__RERANKER__TIMEOUT=10`; searches answered by bm25: 219
