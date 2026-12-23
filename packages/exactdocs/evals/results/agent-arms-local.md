# Agent benchmark

120 golden questions (held-out part; 4 per kind and project, seed 495) per agent model and arm (none, exactdocs, grounded-docs); judge `ollama:qwen4-35b-a3b`; ExactDocs 0.1.1.post602.dev0+818a9f36 at `a8c39974242a`; at most 20 model requests per question; thinking: model default.

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | none | 15.8 % [9.2, 22.5] | 16 | 21 | 68 | 14 | 1 | 0 | 16 (13.3 % [7.5, 20.0]) | 11 (11.0 % [5.0, 18.0]) | 3 (15.0 % [0.0, 30.0]) | n/a (no tools) | 0 | 0.0 [0.0, 0.0] | 37.6 % [30.8, 44.6] |
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 80.0 % [72.5, 86.7] | 84 | 15 | 9 | 12 | 0 | 0 | 2 (1.7 % [0.0, 4.2]) | 0 (0.0 % [0.0, 0.0]) | 12 (60.0 % [40.0, 80.0]) | 54.0 % [44.0, 63.0] | 0 | 3.95 [3.658, 4.25] | 92.1 % [88.2, 95.5] |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 70.8 % [62.5, 78.3] | 73 | 19 | 16 | 12 | 0 | 0 | 4 (3.3 % [0.8, 6.7]) | 0 (0.0 % [0.0, 0.0]) | 12 (60.0 % [40.0, 80.0]) | 64.0 % [55.0, 73.0] | 3 | 2.967 [2.683, 3.275] | 94.4 % [90.5, 97.6] |
| `ollama:qwen4-35b-a3b` | grounded-docs (full-text) | 65.0 % [56.7, 73.3] | 69 | 24 | 18 | 9 | 0 | 0 | 4 (3.3 % [0.8, 6.7]) | 0 (0.0 % [0.0, 0.0]) | 9 (45.0 % [25.0, 65.0]) | 5.0 % [1.0, 10.0] | 1 | 3.025 [2.708, 3.375] | 92.1 % [87.8, 95.7] |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 8 of 120 | 8 | `read_chunk` 3, `search_docs` 5 |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 6 of 120 | 6 | `search_docs` 6 |
| `ollama:qwen4-35b-a3b` | grounded-docs (full-text) | 10 of 120 | 16 | `find_version` 6, `read_page` 3, `search_docs` 7 |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | none | 67.5 [58.6, 77.2]; p50 51.0; p95 178.2 | 132 [131, 133]; p50 132; p95 140 | 1,891 [1,640, 2,166]; p50 1,394; p95 5,041 | 1,513 [1,277, 1,773]; p50 1,006; p95 4,178 | unpriced | 1 (76 s) |
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 28.7 [25.4, 32.5]; p50 23.3; p95 64.6 | 32,059 [29,046, 35,629]; p50 26,104; p95 69,127 | 751 [661, 859]; p50 605; p95 1,629 | 246 [176, 341]; p50 145; p95 738 | unpriced | 0 |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 26.4 [23.4, 29.7]; p50 21.1; p95 59.8 | 25,100 [22,595, 27,866]; p50 18,469; p95 58,069 | 668 [596, 748]; p50 546; p95 1,535 | 210 [164, 264]; p50 116; p95 670 | unpriced | 0 |
| `ollama:qwen4-35b-a3b` | grounded-docs (full-text) | 25.3 [22.7, 28.2]; p50 21.4; p95 48.0 | 19,730 [14,918, 26,281]; p50 11,107; p95 55,887 | 619 [562, 684]; p50 539; p95 1,120 | 149 [123, 179]; p50 94; p95 374 | unpriced | 2 (17 s) |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | none | 0.00 [0.00, 0.00]; p50 0.00; p95 0.00 | 0 [0, 0]; p50 0; p95 0 | n/a |
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 3.95 [3.66, 4.25]; p50 3.00; p95 7.00 | 2,936 [2,563, 3,368]; p50 2,346; p95 8,399 | 4,124 |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 2.97 [2.68, 3.27]; p50 2.00; p95 7.00 | 3,004 [2,670, 3,367]; p50 2,422; p95 6,734 | 4,124 |
| `ollama:qwen4-35b-a3b` | grounded-docs (full-text) | 3.02 [2.71, 3.38]; p50 2.00; p95 7.00 | 8,298 [7,068, 9,723]; p50 6,516; p95 19,781 | 864 |

## Against the other arms, on the same cases

Each arm against `none` (and `exactdocs`), for the same agent model and the cases both answered without a provider failure: the difference (this arm minus the other), its paired bootstrap interval and the p-value; accuracy by McNemar's test (mid-p), time and tokens by a paired sign-flip permutation test. The ratio is this arm's mean over the other's. **Bold**: significant at 5%.

| Agent model | Arm | Against | Cases | Accuracy (points) | Gained / lost | Wall time (s) | Time ratio | Output tokens | Output ratio | Input tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | none | 120 | **+64.2** [+55.0, +72.5]; p 1.3e-22 | 78 / 1 | **-38.8** [-48.5, -29.7]; p 0.0001 | 0.42x | **-1,140** [-1,414, -884]; p 0.0001 | 0.4x | **+31,927** [+28,914, +35,497]; p 0.0001 |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | none | 120 | **+55.0** [+45.0, +65.0]; p 6.8e-17 | 70 / 4 | **-41.1** [-50.4, -32.6]; p 0.0001 | 0.39x | **-1,223** [-1,482, -985]; p 0.0001 | 0.35x | **+24,968** [+22,463, +27,735]; p 0.0001 |
| `ollama:qwen4-35b-a3b` | grounded-docs (full-text) | none | 120 | **+49.2** [+38.3, +59.2]; p 5.9e-15 | 63 / 4 | **-42.2** [-51.8, -33.4]; p 0.0001 | 0.37x | **-1,272** [-1,538, -1,028]; p 0.0001 | 0.33x | **+19,598** [+14,786, +26,148]; p 0.0001 |
| `ollama:qwen4-35b-a3b` | grounded-docs (full-text) | exactdocs (bm25) | 120 | **-15.0** [-25.0, -5.0]; p 0.0034 | 10 / 28 | -3.4 [-7.5, +0.3]; p 0.082 | 0.88x | **-132** [-242, -40]; p 0.005 | 0.82x | **-12,329** [-17,586, -5,553]; p 0.0001 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | exactdocs (served) | bm25 | -9.2 [-18.3, +0.0] | 10 / 21 | 0.05 | **-0.98** [-1.24, -0.72]; p 0.0001 | +68 [-326, +435]; p 0.73 | **-6,959** [-9,598, -4,404]; p 0.0001 | -83 [-186, -1]; p 0.066 |

## Accuracy per kind

| Agent model | Arm | conceptual | cross-page | how-to | identifier-lookup | unanswerable | version-change |
|---|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | none | 30.0 % [10.0, 50.0] (20) | 0.0 % [0.0, 0.0] (20) | 10.0 % [0.0, 25.0] (20) | 15.0 % [0.0, 30.0] (20) | 20.0 % [5.0, 40.0] (20) | 20.0 % [5.0, 40.0] (20) |
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 95.0 % [85.0, 100.0] (20) | 85.0 % [70.0, 100.0] (20) | 80.0 % [60.0, 95.0] (20) | 75.0 % [55.0, 90.0] (20) | 75.0 % [55.0, 90.1] (20) | 70.0 % [50.0, 90.0] (20) |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 85.0 % [70.0, 100.0] (20) | 85.0 % [70.0, 100.0] (20) | 50.0 % [30.0, 70.0] (20) | 80.0 % [60.0, 95.0] (20) | 60.0 % [40.0, 80.0] (20) | 65.0 % [45.0, 85.0] (20) |
| `ollama:qwen4-35b-a3b` | grounded-docs (full-text) | 85.0 % [70.0, 100.0] (20) | 55.0 % [35.0, 75.0] (20) | 70.0 % [50.0, 90.0] (20) | 65.0 % [45.0, 85.0] (20) | 50.0 % [30.0, 70.0] (20) | 65.0 % [45.0, 85.0] (20) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | none | 12.5 % [0.0, 25.0] (24) | 25.0 % [8.3, 41.7] (24) | 12.5 % [0.0, 25.0] (24) | 16.7 % [4.2, 33.3] (24) | 12.5 % [0.0, 25.0] (24) |
| `ollama:qwen4-35b-a3b` | exactdocs (bm25) | 79.2 % [62.5, 95.8] (24) | 75.0 % [58.3, 91.7] (24) | 79.2 % [62.5, 95.8] (24) | 75.0 % [58.3, 91.7] (24) | 91.7 % [79.2, 100.0] (24) |
| `ollama:qwen4-35b-a3b` | exactdocs (served) | 58.3 % [37.5, 79.2] (24) | 62.5 % [41.7, 79.2] (24) | 83.3 % [66.7, 95.8] (24) | 75.0 % [58.3, 91.7] (24) | 75.0 % [58.3, 91.7] (24) |
| `ollama:qwen4-35b-a3b` | grounded-docs (full-text) | 70.8 % [50.0, 87.5] (24) | 50.0 % [29.2, 70.8] (24) | 75.0 % [58.3, 91.7] (24) | 66.7 % [45.8, 83.3] (24) | 62.5 % [41.7, 79.2] (24) |

## Runs without an answer

1 runs: `no_answer` is the agent's (a miss, counted), `error` the provider's or the judge's (left out of every rate and test).

| Agent model | Arm | Case | Grade | Why |
|---|---|---|---|---|
| `ollama:qwen4-35b-a3b` | none | pydantic v2.14.3: In what order do stacked BeforeValidator, WrapValidator and AfterValidator run in Annotated? | no_answer | no answer: OutputTokenLimitExceeded: Model token limit (provider default) exceeded before any response was generated. Increase the `max_tokens` model setting, o |

## Documentation servers

- **exactdocs (bm25)**: server: exactdocs serve --stdio; version: 0.1.1.post602.dev0+818a9f36; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16499
- **exactdocs (served)**: server: exactdocs serve --stdio; version: 0.1.1.post602.dev0+818a9f36; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16499
- **grounded-docs (full-text)**: server: @arabold/docs-mcp-server 3.4.1 (read-only, HTTP); integrity: `sha512-IZQKYKs3p939Tt7N14JDLdukWzDmjOyp1QLARdpFZljh25eAT7cfY0Krtajg0UPpzJOIsHWpp0UBslioskmNzA==`; configuration: full-text: no embedding model: full-text search only, what it does when no provider credentials are set; indexed: 15 pinned versions, 6,263 chunks; node: v26.15.1; tools: find_version, list_libraries, list_pages, read_page, search_docs; tool_list_chars: 3457

## Retrieval configurations

- **bm25**: `EXACTDOCS_AI__MODE=bm25`; searches answered by bm25: 192
- **served**: `EXACTDOCS_AI__MODE=bm25`, `shape=served`; searches answered by bm25: 216
