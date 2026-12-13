# Result shapes, measured without a model

60 golden questions (2 per kind and project, seed 495); ExactDocs 0.1.1.post436.dev0+e2c1c579 at `e2c1c5797d60`; the scripted policy asks `search_docs` for 5 results. Tokens are characters / 4. In brackets: the 95% interval.

## The tool list and one search

| Shape | Tools | Tool list tokens | Instructions tokens | Search result tokens | Answer whole in the search result | Answering sections' text shown | Weak-match signal, unanswerable | Weak-match signal, answerable |
|---|---|---|---|---|---|---|---|---|
| `json` | 11 | 4,082 | 0 | 1,101 [1,081, 1,124] | 0.0 % [0.0, 0.0] | 16.9 % [12.5, 22.0] | n/a | n/a |
| `full1000` | 11 | 4,082 | 0 | 1,046 [1,011, 1,080] | 62.0 % [48.0, 76.0] | 73.0 % [62.6, 83.3] | n/a | n/a |
| `served` | 11 | 4,082 | 0 | 1,818 [1,669, 1,968] | 62.0 % [48.0, 76.0] | 76.7 % [67.3, 85.3] | n/a | n/a |

## Reaching the answer with the scripted policy

| Shape | Answer reached | Tool calls | Tool-result tokens | Estimated input tokens |
|---|---|---|---|---|
| `json` | 62.0 % [48.0, 76.0] | 3.48 [3.26, 3.74] | 1,878 [1,749, 2,015] | 22,380 [20,883, 24,059] |
| `full1000` | 62.0 % [48.0, 76.0] | 2.00 [2.00, 2.00] | 1,197 [1,160, 1,232] | 13,557 [13,520, 13,592] |
| `served` | 62.0 % [48.0, 76.0] | 2.00 [2.00, 2.00] | 1,799 [1,622, 1,984] | 14,159 [13,982, 14,344] |

## Against `json`, on the same questions

The difference (this shape minus the first), its paired bootstrap interval and the p-value of a paired sign-flip permutation test. **Bold**: significant at 5%.

| Shape | Search result tokens | Tool calls | Tool-result tokens | Estimated input tokens |
|---|---|---|---|---|
| `full1000` | **-55** [-96, -17]; p 0.011 | **-1.48** [-1.74, -1.26]; p 0.0001 | **-680** [-819, -546]; p 0.0001 | **-8,822** [-10,503, -7,330]; p 0.0001 |
| `served` | **+717** [+571, +862]; p 0.0001 | **-1.48** [-1.74, -1.26]; p 0.0001 | -79 [-270, +111]; p 0.41 | **-8,221** [-9,874, -6,723]; p 0.0001 |

## The recorded run's searches, asked again

The `search_docs` calls the agents of the run started 2026-11-25T22:04:39+00:00 made, with the arguments they gave, rendered in each shape.

| Shape | Searches | Tokens per search | Search tokens per question | Questions with a weak-match signal, unanswerable | answerable |
|---|---|---|---|---|---|
| `json` | 214 | 1,603 [1,475, 1,732] | 2,931 [2,429, 3,503] | 0.0 % | 0.0 % |
| `full1000` | 214 | 1,141 [1,083, 1,196] | 2,086 [1,772, 2,444] | 0.0 % | 0.0 % |
| `served` | 214 | 2,009 [1,888, 2,125] | 3,674 [3,095, 4,341] | 0.0 % | 0.0 % |
