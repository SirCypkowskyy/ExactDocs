# Agent benchmark

60 golden questions (2 per kind and project, seed 495) per agent model and arm (exactdocs); judge `openrouter:z-ai/glm-5.3`; ExactDocs 0.1.1.post491.dev0+c3138fcf at `c3138fcf15d0`; at most 20 model requests per question; thinking: medium.

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 75.0 % [63.3, 85.0] | 39 | 7 | 8 | 6 | 0 | 0 | 3 (5.0 % [0.0, 11.7]) | 0 (0.0 % [0.0, 0.0]) | 6 (60.0 % [30.0, 90.0]) | 42.0 % [28.0, 56.0] | 0 | 4.117 [3.683, 4.6] | 73.3 % [66.2, 80.0] |
| `openrouter:openai/gpt-oss-120b` | exactdocs (served) | 78.3 % [68.3, 88.3] | 41 | 6 | 7 | 6 | 0 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 6 (60.0 % [30.0, 90.0]) | 52.0 % [38.0, 66.0] | 0 | 3.15 [2.733, 3.617] | 70.2 % [62.7, 77.2] |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 86.7 % [78.3, 95.0] | 44 | 5 | 3 | 8 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 8 (80.0 % [50.0, 100.0]) | 58.0 % [44.0, 72.0] | 0 | 3.783 [3.55, 4.033] | 87.7 % [81.3, 93.0] |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (served) | 90.0 % [81.7, 96.7] | 44 | 4 | 2 | 10 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 10 (100.0 % [100.0, 100.0]) | 60.0 % [46.0, 74.0] | 0 | 2.383 [2.167, 2.617] | 84.8 % [79.8, 89.7] |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 2 of 60 | 2 | `read_article` 1, `search_docs` 1 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (served) | 2 of 60 | 2 | `read_article` 2 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 1 of 60 | 1 | `search_docs` 1 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (served) | 0 of 60 | 0 | - |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 7.0 [5.9, 8.4]; p50 5.6; p95 14.8 | 39,539 [33,015, 47,235]; p50 27,759; p95 83,803 | 757 [682, 845]; p50 696; p95 1,279 | 465 [414, 524]; p50 415; p95 738 | 0.00433 [0.00365, 0.00513]; p50 0.00316; p95 0.00894 | 0 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (served) | 5.5 [4.6, 6.6]; p50 4.5; p95 16.4 | 24,110 [19,804, 29,214]; p50 14,602; p95 68,581 | 663 [592, 744]; p50 556; p95 1,232 | 398 [350, 451]; p50 347; p95 798 | 0.00274 [0.00229, 0.00328]; p50 0.00182; p95 0.00723 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 8.9 [8.1, 10.2]; p50 7.9; p95 12.6 | 38,680 [36,571, 41,079]; p50 34,968; p95 57,804 | 873 [805, 943]; p50 811; p95 1,332 | 205 [177, 234]; p50 174; p95 405 | 0.01978 [0.01870, 0.02100]; p50 0.01791; p95 0.02957 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (served) | 7.2 [6.7, 7.7]; p50 6.6; p95 10.9 | 28,851 [26,839, 31,158]; p50 25,378; p95 43,433 | 756 [698, 819]; p50 690; p95 1,226 | 220 [192, 250]; p50 201; p95 408 | 0.01480 [0.01378, 0.01598]; p50 0.01301; p95 0.02231 | 0 |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 4.12 [3.68, 4.60]; p50 3.00; p95 8.00 | 9,458 [7,642, 11,465]; p50 7,460; p95 27,437 | 4,082 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (served) | 3.15 [2.73, 3.62]; p50 2.00; p95 7.00 | 4,334 [3,348, 5,518]; p50 2,863; p95 10,289 | 4,082 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 3.78 [3.55, 4.03]; p50 4.00; p95 6.00 | 2,902 [2,559, 3,312]; p50 2,351; p95 5,031 | 4,082 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (served) | 2.38 [2.17, 2.62]; p50 2.00; p95 4.00 | 2,794 [2,457, 3,155]; p50 2,298; p95 5,397 | 4,082 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (served) | bm25 | +3.3 [-8.3, +15.0] | 8 / 6 | 0.61 | **-0.97** [-1.32, -0.62]; p 0.0001 | **-5,124** [-7,149, -3,327]; p 0.0001 | **-15,429** [-22,222, -9,557]; p 0.0001 | **-94** [-141, -49]; p 0.0002 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (served) | bm25 | +3.3 [-6.7, +13.3] | 6 / 4 | 0.55 | **-1.40** [-1.63, -1.15]; p 0.0001 | -108 [-594, +337]; p 0.68 | **-9,828** [-11,937, -7,664]; p 0.0001 | **-116** [-162, -69]; p 0.0001 |

## Accuracy per kind

| Agent model | Arm | conceptual | cross-page | how-to | identifier-lookup | unanswerable | version-change |
|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 60.0 % [30.0, 90.0] (10) | 80.0 % [50.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 70.0 % [40.0, 100.0] (10) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (served) | 70.0 % [40.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 80.0 % [50.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (served) | 70.0 % [40.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 58.3 % [33.3, 83.3] (12) | 75.0 % [50.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 75.0 % [50.0, 100.0] (12) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (served) | 50.0 % [25.0, 75.0] (12) | 100.0 % [100.0, 100.0] (12) | 58.3 % [33.3, 83.3] (12) | 100.0 % [100.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 75.0 % [50.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (served) | 75.0 % [50.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |

## Documentation servers

- **exactdocs (bm25)**: server: exactdocs serve --stdio; version: 0.1.1.post491.dev0+c3138fcf; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330
- **exactdocs (served)**: server: exactdocs serve --stdio; version: 0.1.1.post491.dev0+c3138fcf; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330

## Retrieval configurations

- **bm25**: `EXACTDOCS_AI__MODE=bm25`; searches answered by bm25: 206
- **served**: `EXACTDOCS_AI__MODE=bm25`, `shape=served`; searches answered by bm25: 195
