# Agent benchmark

60 golden questions (2 per kind and project, seed 495) per agent model and arm (none, exactdocs); judge `openrouter:z-ai/glm-5.3`; ExactDocs 0.1.1.post389.dev0+bfd8ccb5 at `1b11d7538129`; at most 20 model requests per question; thinking: medium. 71 of the answers were kept from an earlier run (`--resume`).

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | none | 18.3 % [8.3, 28.3] | 11 | 5 | 44 | 0 | 0 | 0 | 15 (25.0 % [15.0, 36.7]) | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | n/a (no tools) | 0 | 0.0 [0.0, 0.0] | 36.3 % [26.3, 46.3] |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 80.0 % [70.0, 90.0] | 42 | 4 | 7 | 6 | 1 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 6 (60.0 % [30.0, 90.0]) | 36.0 % [24.0, 50.0] | 0 | 4.167 [3.617, 4.817] | 74.0 % [67.7, 80.2] |
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | 78.3 % [66.7, 88.3] | 39 | 7 | 5 | 8 | 1 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 8 (80.0 % [50.0, 100.0]) | 56.0 % [42.0, 70.0] | 2 | 3.967 [3.367, 4.65] | 74.3 % [67.5, 80.8] |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | 73.3 % [61.7, 83.3] | 38 | 6 | 9 | 6 | 1 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 6 (60.0 % [30.0, 90.0]) | 38.0 % [26.0, 52.0] | 0 | 4.45 [3.833, 5.217] | 69.3 % [61.7, 76.5] |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | 75.0 % [63.3, 85.0] | 39 | 6 | 8 | 6 | 1 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 6 (60.0 % [30.0, 90.0]) | 52.0 % [38.0, 66.0] | 0 | 5.167 [4.317, 6.15] | 72.3 % [64.5, 79.7] |
| `openrouter:anthropic/claude-haiku-5.5` | none | 50.0 % [38.3, 63.3] | 26 | 13 | 15 | 6 | 0 | 0 | 4 (6.7 % [1.7, 13.3]) | 2 (4.0 % [0.0, 10.0]) | 4 (40.0 % [10.0, 70.0]) | n/a (no tools) | 0 | 0.0 [0.0, 0.0] | 58.3 % [48.8, 67.5] |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 90.0 % [81.7, 96.7] | 44 | 4 | 2 | 10 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 10 (100.0 % [100.0, 100.0]) | 54.0 % [40.0, 68.0] | 0 | 3.8 [3.583, 4.033] | 87.3 % [80.8, 93.0] |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (full1000) | 86.7 % [78.3, 95.0] | 43 | 4 | 4 | 9 | 0 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 9 (90.0 % [70.0, 100.0]) | 58.0 % [44.0, 72.0] | 3 | 2.65 [2.417, 2.917] | 88.3 % [82.7, 93.2] |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (hints) | 85.0 % [75.0, 93.3] | 41 | 7 | 2 | 10 | 0 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 10 (100.0 % [100.0, 100.0]) | 54.0 % [40.0, 68.0] | 0 | 4.483 [4.2, 4.783] | 90.2 % [85.0, 94.8] |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (combined) | 90.0 % [81.7, 96.7] | 44 | 3 | 3 | 10 | 0 | 0 | 1 (1.7 % [0.0, 5.0]) | 0 (0.0 % [0.0, 0.0]) | 10 (100.0 % [100.0, 100.0]) | 54.0 % [40.0, 68.0] | 0 | 3.067 [2.767, 3.4] | 87.7 % [82.0, 92.7] |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 0 of 60 | 0 | - |
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | 0 of 60 | 0 | - |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | 0 of 60 | 0 | - |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | 4 of 60 | 6 | `read_article` 4, `read_chunk` 1, `search_docs` 1 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 0 of 60 | 0 | - |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (full1000) | 0 of 60 | 0 | - |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (hints) | 0 of 60 | 0 | - |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (combined) | 0 of 60 | 0 | - |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | none | 5.3 [4.5, 6.3]; p50 4.1; p95 12.5 | 304 [294, 312]; p50 319; p95 331 | 958 [773, 1,163]; p50 727; p95 2,574 | 359 [285, 436]; p50 302; p95 1,021 | 0.00051 [0.00042, 0.00061]; p50 0.00040; p95 0.00131 | 0 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 7.8 [6.6, 9.1]; p50 5.9; p95 16.9 | 39,986 [31,336, 50,828]; p50 27,659; p95 106,028 | 798 [688, 935]; p50 670; p95 1,419 | 328 [279, 380]; p50 288; p95 582 | 0.00440 [0.00348, 0.00554]; p50 0.00313; p95 0.01131 | 0 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | 7.0 [6.0, 8.3]; p50 5.5; p95 16.8 | 32,305 [25,771, 40,501]; p50 21,466; p95 74,928 | 713 [630, 814]; p50 623; p95 1,307 | 307 [258, 358]; p50 260; p95 729 | 0.00359 [0.00290, 0.00445]; p50 0.00245; p95 0.00782 | 0 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | 8.3 [7.0, 9.9]; p50 6.8; p95 19.8 | 43,514 [34,747, 55,199]; p50 29,602; p95 87,970 | 868 [750, 1,029]; p50 795; p95 1,445 | 382 [324, 440]; p50 348; p95 790 | 0.00479 [0.00386, 0.00604]; p50 0.00340; p95 0.00920 | 0 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | 8.6 [7.2, 10.2]; p50 6.4; p95 19.7 | 28,611 [20,789, 38,219]; p50 14,817; p95 76,266 | 902 [759, 1,080]; p50 779; p95 1,682 | 354 [294, 419]; p50 321; p95 853 | 0.00331 [0.00247, 0.00435]; p50 0.00177; p95 0.00808 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | none | 4.3 [3.9, 4.7]; p50 4.0; p95 6.9 | 140 [138, 142]; p50 140; p95 151 | 802 [710, 899]; p50 727; p95 1,422 | 464 [398, 534]; p50 395; p95 955 | 0.00047 [0.00042, 0.00052]; p50 0.00043; p95 0.00079 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 7.3 [6.9, 7.8]; p50 6.7; p95 10.6 | 36,472 [34,184, 39,442]; p50 33,663; p95 50,158 | 852 [793, 916]; p50 775; p95 1,352 | 191 [162, 223]; p50 163; p95 417 | 0.01866 [0.01750, 0.02017]; p50 0.01717; p95 0.02573 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (full1000) | 6.4 [6.0, 6.9]; p50 6.0; p95 9.9 | 26,764 [24,886, 28,992]; p50 22,587; p95 44,439 | 790 [727, 859]; p50 703; p95 1,359 | 207 [180, 234]; p50 191; p95 428 | 0.01378 [0.01281, 0.01491]; p50 0.01173; p95 0.02282 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (hints) | 7.6 [7.2, 8.1]; p50 7.5; p95 11.0 | 41,176 [38,485, 44,339]; p50 38,221; p95 60,094 | 939 [870, 1,012]; p50 879; p95 1,428 | 185 [155, 217]; p50 165; p95 368 | 0.02106 [0.01969, 0.02265]; p50 0.01962; p95 0.03071 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (combined) | 6.0 [5.5, 6.5]; p50 5.3; p95 9.7 | 15,379 [13,604, 17,542]; p50 12,881; p95 27,018 | 771 [702, 846]; p50 700; p95 1,225 | 148 [122, 176]; p50 131; p95 279 | 0.00808 [0.00716, 0.00919]; p50 0.00686; p95 0.01401 | 0 |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | none | 0.00 [0.00, 0.00]; p50 0.00; p95 0.00 | 0 [0, 0]; p50 0; p95 0 | n/a |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 4.17 [3.62, 4.82]; p50 3.00; p95 10.00 | 7,931 [6,460, 9,584]; p50 5,276; p95 18,997 | 3,893 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | 3.97 [3.37, 4.65]; p50 3.00; p95 9.00 | 6,465 [4,981, 8,108]; p50 4,161; p95 16,377 | 3,893 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | 4.45 [3.83, 5.22]; p50 3.00; p95 9.00 | 8,020 [6,371, 9,842]; p50 5,060; p95 23,242 | 3,893 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | 5.17 [4.32, 6.15]; p50 4.00; p95 12.00 | 5,285 [3,785, 7,077]; p50 2,573; p95 21,463 | 1,383 |
| `openrouter:anthropic/claude-haiku-5.5` | none | 0.00 [0.00, 0.00]; p50 0.00; p95 0.00 | 0 [0, 0]; p50 0; p95 0 | n/a |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 3.80 [3.58, 4.03]; p50 4.00; p95 5.00 | 2,852 [2,489, 3,309]; p50 2,484; p95 4,866 | 3,893 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (full1000) | 2.65 [2.42, 2.92]; p50 2.00; p95 5.00 | 2,040 [1,804, 2,306]; p50 1,600; p95 3,854 | 3,893 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (hints) | 4.48 [4.20, 4.78]; p50 4.00; p95 6.00 | 3,077 [2,753, 3,434]; p50 2,819; p95 5,910 | 3,893 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (combined) | 3.07 [2.77, 3.40]; p50 3.00; p95 5.00 | 2,204 [1,919, 2,516]; p50 2,078; p95 3,789 | 1,383 |

## Against the other arms, on the same cases

Each arm against `none` (and `exactdocs`), for the same agent model and the cases both answered without a provider failure: the difference (this arm minus the other), its paired bootstrap interval and the p-value; accuracy by McNemar's test (mid-p), time and tokens by a paired sign-flip permutation test. The ratio is this arm's mean over the other's. **Bold**: significant at 5%.

| Agent model | Arm | Against | Cases | Accuracy (points) | Gained / lost | Wall time (s) | Time ratio | Output tokens | Output ratio | Input tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | none | 60 | **+61.7** [+48.3, +75.0]; p 7.5e-11 | 38 / 1 | **+2.4** [+1.2, +3.8]; p 0.0004 | 1.46x | -160 [-373, +40]; p 0.14 | 0.83x | **+39,682** [+31,031, +50,525]; p 0.0001 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | none | 60 | **+60.0** [+46.7, +71.7]; p 1.5e-11 | 36 / 0 | **+1.7** [+0.5, +3.0]; p 0.0075 | 1.32x | **-245** [-439, -70]; p 0.01 | 0.74x | **+32,001** [+25,464, +40,197]; p 0.0001 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | none | 60 | **+55.0** [+40.0, +68.3]; p 5.4e-09 | 35 / 2 | **+3.0** [+1.7, +4.4]; p 0.0001 | 1.56x | -90 [-291, +112]; p 0.4 | 0.91x | **+43,211** [+34,443, +54,894]; p 0.0001 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | none | 60 | **+56.7** [+43.3, +70.0]; p 5.5e-10 | 35 / 1 | **+3.3** [+1.9, +4.8]; p 0.0001 | 1.61x | -57 [-282, +167]; p 0.63 | 0.94x | **+28,307** [+20,487, +37,918]; p 0.0001 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | none | 60 | **+40.0** [+25.0, +53.3]; p 1.6e-06 | 26 / 2 | **+3.0** [+2.6, +3.5]; p 0.0001 | 1.7x | +50 [-38, +132]; p 0.25 | 1.06x | **+36,332** [+34,045, +39,303]; p 0.0001 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (full1000) | none | 60 | **+36.7** [+21.7, +51.7]; p 1.5e-05 | 25 / 3 | **+2.1** [+1.6, +2.6]; p 0.0001 | 1.48x | -11 [-98, +71]; p 0.79 | 0.99x | **+26,624** [+24,746, +28,852]; p 0.0001 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (hints) | none | 60 | **+35.0** [+21.7, +48.3]; p 1e-05 | 23 / 2 | **+3.3** [+2.8, +3.8]; p 0.0001 | 1.76x | **+137** [+42, +231]; p 0.0074 | 1.17x | **+41,035** [+38,346, +44,198]; p 0.0001 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (combined) | none | 60 | **+40.0** [+25.0, +55.0]; p 4.6e-06 | 27 / 3 | **+1.7** [+1.1, +2.2]; p 0.0001 | 1.39x | -30 [-129, +61]; p 0.54 | 0.96x | **+15,239** [+13,466, +17,402]; p 0.0001 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | bm25 | -1.7 [-13.3, +10.0] | 6 / 7 | 0.79 | -0.20 [-0.75, +0.33]; p 0.52 | -1,466 [-3,270, +328]; p 0.12 | **-7,681** [-15,310, -1,104]; p 0.035 | **-85** [-163, -16]; p 0.025 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | bm25 | -6.7 [-18.3, +3.3] | 4 / 8 | 0.27 | +0.28 [-0.18, +0.72]; p 0.26 | +89 [-1,501, +1,700]; p 0.91 | +3,529 [-4,155, +10,503]; p 0.37 | **+70** [+7, +135]; p 0.035 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | bm25 | -5.0 [-16.7, +6.7] | 5 / 8 | 0.42 | **+1.00** [+0.27, +1.83]; p 0.013 | **-2,645** [-4,677, -552]; p 0.013 | **-11,375** [-19,537, -2,967]; p 0.0058 | +104 [+2, +216]; p 0.061 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (full1000) | bm25 | -3.3 [-11.7, +5.0] | 2 / 4 | 0.45 | **-1.15** [-1.40, -0.90]; p 0.0001 | **-812** [-1,149, -512]; p 0.0001 | **-9,708** [-12,215, -7,475]; p 0.0001 | **-62** [-99, -26]; p 0.0021 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (hints) | bm25 | -5.0 [-13.3, +3.3] | 2 / 5 | 0.29 | **+0.68** [+0.45, +0.97]; p 0.0001 | +225 [-166, +632]; p 0.29 | **+4,704** [+2,074, +7,941]; p 0.0009 | **+87** [+45, +133]; p 0.0004 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (combined) | bm25 | +0.0 [-8.3, +8.3] | 3 / 3 | 1 | **-0.73** [-1.00, -0.47]; p 0.0001 | **-648** [-972, -333]; p 0.0001 | **-21,092** [-22,696, -19,474]; p 0.0001 | **-81** [-121, -42]; p 0.0001 |

## Accuracy per kind

| Agent model | Arm | conceptual | cross-page | how-to | identifier-lookup | unanswerable | version-change |
|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | none | 20.0 % [0.0, 50.0] (10) | 10.0 % [0.0, 30.0] (10) | 40.0 % [10.0, 70.0] (10) | 20.0 % [0.0, 50.0] (10) | 0.0 % [0.0, 0.0] (10) | 20.0 % [0.0, 50.0] (10) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 80.0 % [50.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 70.0 % [40.0, 100.0] (10) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | 80.0 % [50.0, 100.0] (10) | 50.0 % [20.0, 80.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | 80.0 % [50.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 100.0 % [100.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 70.0 % [40.0, 100.0] (10) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | 80.0 % [50.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | none | 60.0 % [30.0, 90.0] (10) | 30.0 % [0.0, 60.0] (10) | 80.0 % [50.0, 100.0] (10) | 50.0 % [20.0, 80.0] (10) | 40.0 % [10.0, 70.0] (10) | 40.0 % [10.0, 70.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 100.0 % [100.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (full1000) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (hints) | 100.0 % [100.0, 100.0] (10) | 60.0 % [30.0, 90.0] (10) | 80.0 % [50.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (combined) | 100.0 % [100.0, 100.0] (10) | 70.0 % [40.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | none | 16.7 % [0.0, 41.7] (12) | 25.0 % [0.0, 50.0] (12) | 16.7 % [0.0, 41.7] (12) | 16.7 % [0.0, 41.7] (12) | 16.7 % [0.0, 41.7] (12) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | 75.0 % [50.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 66.7 % [41.7, 91.7] (12) | 91.7 % [75.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | 41.7 % [16.7, 66.7] (12) | 91.7 % [75.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | 50.0 % [25.0, 75.0] (12) | 83.3 % [58.3, 100.0] (12) | 66.7 % [41.7, 91.7] (12) | 91.7 % [75.0, 100.0] (12) | 75.0 % [50.0, 100.0] (12) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | 50.0 % [25.0, 75.0] (12) | 75.0 % [50.0, 100.0] (12) | 66.7 % [41.7, 91.7] (12) | 91.7 % [75.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) |
| `openrouter:anthropic/claude-haiku-5.5` | none | 33.3 % [8.3, 58.3] (12) | 50.0 % [25.0, 75.0] (12) | 58.3 % [33.3, 83.3] (12) | 58.3 % [33.3, 83.3] (12) | 50.0 % [25.0, 75.0] (12) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (bm25) | 75.0 % [50.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (full1000) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 75.0 % [50.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (hints) | 83.3 % [58.3, 100.0] (12) | 75.0 % [50.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 83.3 % [58.3, 100.0] (12) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (combined) | 91.7 % [75.0, 100.0] (12) | 75.0 % [50.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |

## Runs without an answer

4 runs: `no_answer` is the agent's (a miss, counted), `error` the provider's or the judge's (left out of every rate and test).

| Agent model | Arm | Case | Grade | Why |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (bm25) | zod v4.0.17: How do I define a two-way schema so I can decode an ISO string into a Date and .encode() it back? | no_answer | no answer: UnexpectedModelBehavior: Exceeded maximum output retries (1) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (full1000) | zod v4.0.17: How do I define a two-way schema so I can decode an ISO string into a Date and .encode() it back? | no_answer | no answer: UnexpectedModelBehavior: Exceeded maximum output retries (1) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (hints) | zod v4.0.17: How do I define a two-way schema so I can decode an ISO string into a Date and .encode() it back? | no_answer | no answer: UsageLimitExceeded: The next request would exceed the request_limit of 20. Consider raising the limit, or see the docs on usage limits for budget-awa |
| `openrouter:openai/gpt-oss-120b` | exactdocs (combined) | zod v4.0.17: How do I define a two-way schema so I can decode an ISO string into a Date and .encode() it back? | no_answer | no answer: UsageLimitExceeded: The next request would exceed the request_limit of 20. Consider raising the limit, or see the docs on usage limits for budget-awa |

## Documentation servers

- **exactdocs (bm25)**: server: exactdocs serve --stdio; version: 0.1.1.post389.dev0+bfd8ccb5; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 15574
- **exactdocs (full1000)**: server: exactdocs serve --stdio; version: 0.1.1.post389.dev0+bfd8ccb5; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 15574
- **exactdocs (hints)**: server: exactdocs serve --stdio; version: 0.1.1.post389.dev0+bfd8ccb5; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 15574
- **exactdocs (combined)**: server: exactdocs serve --stdio; version: 0.1.1.post389.dev0+bfd8ccb5; tools: read_article, read_chunk, resolve-library-id, search_docs; tool_list_chars: 5532

## Retrieval configurations

- **bm25**: `EXACTDOCS_AI__MODE=bm25`; searches answered by bm25: 213
- **full1000**: `EXACTDOCS_AI__MODE=bm25`, `shape=full1000`; searches answered by bm25: 224
- **hints**: `EXACTDOCS_AI__MODE=bm25`, `shape=hints`; searches answered by bm25: 279
- **combined**: `EXACTDOCS_AI__MODE=bm25`, `shape=full1000+few+nothing+hints`; searches answered by bm25: 299
