# Agent benchmark

60 golden questions (2 per kind and project, seed 495) per agent model and arm (exactdocs); judge `ollama:qwen4-35b-a3b`; ExactDocs 0.1.1.post591.dev0+37010f00 at `fe49e8423fe7`; at most 20 model requests per question; thinking: model default.

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 75.0 % [63.3, 85.0] | 38 | 8 | 7 | 7 | 0 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 7 (70.0 % [40.0, 100.0]) | 44.0 % [30.0, 58.0] | 0 | 3.533 [3.25, 3.85] | 88.7 % [82.0, 94.3] |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 65.0 % [53.3, 76.7] | 32 | 13 | 8 | 7 | 0 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 7 (70.0 % [40.0, 100.0]) | 56.0 % [42.0, 70.0] | 1 | 2.55 [2.25, 2.9] | 94.3 % [90.2, 97.8] |
| `ollama:qwen4-35b-a3b` | exactdocs (rerank) | 73.3 % [61.7, 85.0] | 41 | 9 | 7 | 3 | 0 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 3 (30.0 % [0.0, 60.0]) | 58.0 % [44.0, 72.0] | 0 | 3.033 [2.667, 3.483] | 96.5 % [93.7, 98.8] |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 1 of 60 | 1 | `search_docs` 1 |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 1 of 60 | 1 | `search_docs` 1 |
| `ollama:qwen4-35b-a3b` | exactdocs (rerank) | 2 of 60 | 3 | `search_docs` 3 |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 27.1 [24.4, 29.9]; p50 24.0; p95 51.0 | 27,772 [25,739, 30,055]; p50 25,072; p95 47,811 | 636 [579, 700]; p50 556; p95 1,187 | 169 [140, 201]; p50 139; p95 491 | unpriced | 0 |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 25.2 [22.2, 29.0]; p50 22.0; p95 44.7 | 22,163 [19,607, 25,214]; p50 18,082; p95 45,503 | 612 [550, 680]; p50 541; p95 1,082 | 168 [135, 207]; p50 140; p95 387 | unpriced | 1 (4 s) |
| `ollama:qwen4-35b-a3b` | exactdocs (rerank) | 72.7 [64.0, 82.8]; p50 58.2; p95 148.4 | 22,816 [20,106, 26,490]; p50 17,697; p95 42,818 | 659 [585, 740]; p50 548; p95 1,262 | 180 [146, 217]; p50 128; p95 464 | unpriced | 0 |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 3.53 [3.25, 3.85]; p50 3.00; p95 6.00 | 2,731 [2,247, 3,410]; p50 2,085; p95 5,764 | 4,124 |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 2.55 [2.25, 2.90]; p50 2.00; p95 5.00 | 2,760 [2,402, 3,151]; p50 2,304; p95 5,678 | 4,124 |
| `ollama:qwen4-35b-a3b` | exactdocs (rerank) | 3.03 [2.67, 3.48]; p50 3.00; p95 6.00 | 1,846 [1,545, 2,177]; p50 1,293; p95 4,340 | 4,124 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (served) | bm25 | -10.0 [-23.3, +3.3] | 6 / 12 | 0.17 | **-0.98** [-1.25, -0.70]; p 0.0001 | +29 [-486, +450]; p 0.92 | **-5,609** [-7,697, -3,171]; p 0.0001 | -25 [-75, +30]; p 0.37 |
| `ollama:qwen4-35b-a3b` | exactdocs (rerank) | bm25 | -1.7 [-13.3, +10.0] | 6 / 7 | 0.79 | **-0.50** [-0.88, -0.02]; p 0.021 | **-885** [-1,512, -407]; p 0.0003 | **-4,956** [-7,796, -1,007]; p 0.0014 | +22 [-50, +103]; p 0.59 |

## Accuracy per kind

| Agent model | Arm | conceptual | cross-page | how-to | identifier-lookup | unanswerable | version-change |
|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 60.0 % [30.0, 90.0] (10) | 80.0 % [50.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 60.0 % [30.0, 90.0] (10) | 50.0 % [20.0, 80.0] (10) | 50.0 % [20.0, 80.0] (10) | 80.0 % [50.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `ollama:qwen4-35b-a3b` | exactdocs (rerank) | 70.0 % [40.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 50.0 % [20.0, 80.0] (10) | 60.0 % [30.0, 90.0] (10) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 50.0 % [25.0, 75.0] (12) | 75.0 % [50.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 25.0 % [0.0, 50.0] (12) | 66.7 % [41.7, 91.7] (12) | 83.3 % [58.3, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 50.0 % [25.0, 75.0] (12) |
| `ollama:qwen4-35b-a3b` | exactdocs (rerank) | 50.0 % [25.0, 75.0] (12) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 66.7 % [41.7, 91.7] (12) |

## Documentation servers

- **exactdocs (bm25)**: server: exactdocs serve --stdio; version: 0.1.1.post591.dev0+37010f00; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16499
- **exactdocs (served)**: server: exactdocs serve --stdio; version: 0.1.1.post591.dev0+37010f00; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16499
- **exactdocs (rerank)**: server: exactdocs serve --stdio; version: 0.1.1.post591.dev0+37010f00; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16499

## Retrieval configurations

- **bm25**: `EXACTDOCS_AI__MODE=bm25`; searches answered by bm25: 91
- **served**: `EXACTDOCS_AI__MODE=bm25`, `shape=served`; searches answered by bm25: 95
- **rerank**: `EXACTDOCS_AI__MODE=bm25`, `EXACTDOCS_AI__RERANK_WITH=judge`, `EXACTDOCS_AI__JUDGE__MODEL=own:qwen4-35b-a3b`, `EXACTDOCS_AI__JUDGE__TIMEOUT=120`, `shape=served`; searches answered by bm25: 102
