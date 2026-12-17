# Agent benchmark

60 golden questions (2 per kind and project, seed 495) per agent model and arm (exactdocs); judge `openrouter:z-ai/glm-5.3`; ExactDocs 0.1.1.post491.dev0+c3138fcf at `c3138fcf15d0`; at most 20 model requests per question; thinking: medium. 120 of the answers were kept from an earlier run (`--resume`).

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 93.3 % [86.7, 98.3] | 47 | 3 | 1 | 9 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 9 (90.0 % [70.0, 100.0]) | 40.0 % [26.0, 54.0] | 0 | 2.95 [2.733, 3.167] | 90.8 % [86.0, 95.2] |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 91.7 % [83.3, 98.3] | 45 | 4 | 1 | 10 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 10 (100.0 % [100.0, 100.0]) | 60.0 % [46.0, 74.0] | 0 | 2.067 [1.967, 2.183] | 92.2 % [87.3, 96.3] |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 0 of 60 | 0 | - |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 0 of 60 | 0 | - |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 6.2 [5.8, 6.5]; p50 5.8; p95 8.8 | 33,731 [31,746, 35,714]; p50 37,026; p95 41,579 | 578 [528, 630]; p50 552; p95 949 | 3 [1, 5]; p50 0; p95 25 | 0.07324 [0.06900, 0.07747]; p50 0.07976; p95 0.09026 | 0 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 5.0 [4.8, 5.3]; p50 4.9; p95 7.4 | 25,327 [24,341, 26,434]; p50 24,330; p95 33,057 | 546 [510, 585]; p50 531; p95 733 | 1 [0, 2]; p50 0; p95 0 | 0.05611 [0.05398, 0.05850]; p50 0.05407; p95 0.07188 | 0 |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 2.95 [2.73, 3.17]; p50 3.00; p95 4.00 | 2,618 [2,387, 2,856]; p50 2,524; p95 4,070 | 4,082 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 2.07 [1.97, 2.18]; p50 2.00; p95 3.00 | 2,273 [2,062, 2,500]; p50 2,243; p95 3,542 | 4,082 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | bm25 | -1.7 [-8.3, +5.0] | 2 / 3 | 0.69 | **-0.88** [-1.10, -0.67]; p 0.0001 | **-345** [-594, -95]; p 0.0097 | **-8,404** [-10,244, -6,494]; p 0.0001 | -32 [-65, +1]; p 0.066 |

## Accuracy per kind

| Agent model | Arm | conceptual | cross-page | how-to | identifier-lookup | unanswerable | version-change |
|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 75.0 % [50.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |

## Documentation servers

- **exactdocs (bm25)**: server: exactdocs serve --stdio; version: 0.1.1.post491.dev0+c3138fcf; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330
- **exactdocs (served)**: server: exactdocs serve --stdio; version: 0.1.1.post491.dev0+c3138fcf; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330

## Retrieval configurations

- **bm25**: `EXACTDOCS_AI__MODE=bm25`; searches answered by bm25: 70
- **served**: `EXACTDOCS_AI__MODE=bm25`, `shape=served`; searches answered by bm25: 65
