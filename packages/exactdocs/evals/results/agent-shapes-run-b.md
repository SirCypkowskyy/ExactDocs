# Agent benchmark

60 golden questions (2 per kind and project, seed 495) per agent model and arm (none, exactdocs); judge `openrouter:z-ai/glm-5.3`; ExactDocs 0.1.1.post389.dev0+bfd8ccb5 at `0ce05df1ed40`; at most 20 model requests per question; thinking: medium.

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | none | 53.3 % [40.0, 65.0] | 30 | 7 | 20 | 3 | 0 | 0 | 8 (13.3 % [5.0, 21.7]) | 1 (2.0 % [0.0, 6.0]) | 2 (20.0 % [0.0, 50.0]) | n/a (no tools) | 0 | 0.0 [0.0, 0.0] | 75.5 % [66.7, 83.7] |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 93.3 % [86.7, 98.3] | 47 | 3 | 1 | 9 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 9 (90.0 % [70.0, 100.0]) | 40.0 % [26.0, 54.0] | 0 | 2.95 [2.733, 3.167] | 90.8 % [86.0, 95.2] |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (full1000) | 91.7 % [85.0, 98.3] | 45 | 2 | 3 | 10 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 10 (100.0 % [100.0, 100.0]) | 56.0 % [42.0, 70.0] | 1 | 2.183 [2.017, 2.367] | 93.0 % [88.0, 97.2] |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 0 of 60 | 0 | - |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (full1000) | 0 of 60 | 0 | - |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | none | 4.4 [4.1, 4.7]; p50 4.3; p95 6.3 | 140 [138, 142]; p50 140; p95 151 | 516 [480, 555]; p50 520; p95 748 | 22 [5, 43]; p50 0; p95 236 | 0.00545 [0.00507, 0.00583]; p50 0.00546; p95 0.00776 | 0 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 6.2 [5.8, 6.5]; p50 5.8; p95 8.8 | 33,731 [31,746, 35,714]; p50 37,026; p95 41,579 | 578 [528, 630]; p50 552; p95 949 | 3 [1, 5]; p50 0; p95 25 | 0.07324 [0.06900, 0.07747]; p50 0.07976; p95 0.09026 | 0 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (full1000) | 5.3 [5.0, 5.6]; p50 5.3; p95 8.0 | 25,507 [23,986, 27,168]; p50 25,835; p95 38,391 | 536 [491, 584]; p50 523; p95 863 | 2 [0, 5]; p50 0; p95 0 | 0.05638 [0.05307, 0.06001]; p50 0.05568; p95 0.08521 | 0 |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | none | 0.00 [0.00, 0.00]; p50 0.00; p95 0.00 | 0 [0, 0]; p50 0; p95 0 | n/a |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 2.95 [2.73, 3.17]; p50 3.00; p95 4.00 | 2,618 [2,387, 2,856]; p50 2,524; p95 4,070 | 3,893 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (full1000) | 2.18 [2.02, 2.37]; p50 2.00; p95 4.00 | 2,128 [1,888, 2,382]; p50 2,156; p95 4,520 | 3,893 |

## Against the other arms, on the same cases

Each arm against `none` (and `exactdocs`), for the same agent model and the cases both answered without a provider failure: the difference (this arm minus the other), its paired bootstrap interval and the p-value; accuracy by McNemar's test (mid-p), time and tokens by a paired sign-flip permutation test. The ratio is this arm's mean over the other's. **Bold**: significant at 5%.

| Agent model | Arm | Against | Cases | Accuracy (points) | Gained / lost | Wall time (s) | Time ratio | Output tokens | Output ratio | Input tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | none | 60 | **+40.0** [+26.7, +53.3]; p 4.2e-07 | 25 / 1 | **+1.8** [+1.4, +2.1]; p 0.0001 | 1.4x | **+61** [+16, +106]; p 0.012 | 1.12x | **+33,591** [+31,606, +35,574]; p 0.0001 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (full1000) | none | 60 | **+38.3** [+23.3, +53.3]; p 8.4e-06 | 26 / 3 | **+0.9** [+0.7, +1.2]; p 0.0001 | 1.21x | +20 [-18, +58]; p 0.33 | 1.04x | **+25,366** [+23,846, +27,029]; p 0.0001 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (full1000) | bm25 | -1.7 [-8.3, +5.0] | 2 / 3 | 0.69 | **-0.77** [-0.97, -0.57]; p 0.0001 | **-490** [-676, -292]; p 0.0001 | **-8,225** [-9,835, -6,608]; p 0.0001 | **-41** [-70, -14]; p 0.0058 |

## Accuracy per kind

| Agent model | Arm | conceptual | cross-page | how-to | identifier-lookup | unanswerable | version-change |
|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | none | 60.0 % [30.0, 90.0] (10) | 30.0 % [0.0, 60.0] (10) | 80.0 % [50.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 20.0 % [0.0, 50.0] (10) | 60.0 % [30.0, 90.0] (10) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (full1000) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | none | 41.7 % [16.7, 66.7] (12) | 75.0 % [50.0, 100.0] (12) | 33.3 % [8.3, 58.3] (12) | 58.3 % [33.3, 83.3] (12) | 58.3 % [33.3, 83.3] (12) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 75.0 % [50.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (full1000) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |

## Documentation servers

- **exactdocs (bm25)**: server: exactdocs serve --stdio; version: 0.1.1.post389.dev0+bfd8ccb5; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 15574
- **exactdocs (full1000)**: server: exactdocs serve --stdio; version: 0.1.1.post389.dev0+bfd8ccb5; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 15574

## Retrieval configurations

- **bm25**: `EXACTDOCS_AI__MODE=bm25`; searches answered by bm25: 70
- **full1000**: `EXACTDOCS_AI__MODE=bm25`, `shape=full1000`; searches answered by bm25: 75
