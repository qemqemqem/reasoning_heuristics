# Run 2026-12-03-c-e7-pilot-gpt-oss-20b-thinking-low

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `openai/gpt-oss-20b`; returned `openai/gpt-oss-20b`.
- **Provider:** routing `{'order': ['deepinfra/bf16/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['bf16']}`; served {'DeepInfra': 960}.
- **Condition:** `thinking-low`; max_tokens 32768; reasoning `{'effort': 'low'}`; sampling `{'temperature': 1.0, 'top_p': 1.0}`; no system prompt.
- **Items:** 480 (data/items/c-e7-pilot/C_E7_dev_s1.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 0, 'not_included': 0}.
- **Status:** complete; 960 responses, 0 failed calls, 0 from cache.
- **Spend:** $0.1522 API-reported over 1 invocation(s) (last cap $0.25; dry-run estimate $0.77, worst case $3.54).
- **Code:** git `f5fc5b732b8aaa34921c098cbf45b140458255d0`; scorer `scorer-1.14.0` at `f5fc5b732b8aaa34921c098cbf45b140458255d0`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | parse_fail | partial | Correct of ok |
|---|---|---|---|---|---|---|
| C | E7 | 960 | 948 | 10 | 2 | 515/948 (54%) |
| **All** | | **960** | **948** | **10** | **2** | **515/948 (54%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C | E7 | COL | 960 | 1,261 | 1,340 | 744 | 806 | 476 | 0 (0%) | 960 (100%) | 0.00016 |
| **All** | | | **960** | **1,261** | **1,340** | **744** | **806** | | **0** | **960** | **0.00016** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 0, max 45; 2 responses (0%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `extra_text_in_block` | 2 |
| `order_differs_from_requested` | 2 |
| `fenced_answer_no_marker` | 1 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `C-E7-c2854a89d6-BOTH-OPT_s6-ANS-DSATUR-FIRST` | parse_fail | no `vertex: value` pairs: 'v52: B' |
| `C-E7-3d5aedceb5-GAP_s4-ANS-RAND` | parse_fail | no `vertex: value` pairs: 'v44: A' |
| `C-E7-cb75ceea28-GAP_s2-ANS-DSATUR` | parse_fail | no answer block |
| `C-E7-22c445355a-BOTH-OPT_s4-ANS-RAND` | parse_fail | no `vertex: value` pairs: 'v14: A' |
| `C-E7-22c445355a-BOTH-OPT_s6-ANS-DSATUR-FIRST` | parse_fail | no `vertex: value` pairs: 'v18: C' |
| `C-E7-3c16dfaa0f-GAP_s2-ANS-DSATUR` | parse_fail | no `vertex: value` pairs: '<incomplete>' |
| `C-E7-3c16dfaa0f-GAP_s4-ANS-RAND` | parse_fail | no answer block |
| `C-E7-168368ba7c-GAP_s4-ANS-RAND` | parse_fail | no `vertex: value` pairs: 'v57: C' |
| `C-E7-832dcc4a61-GAP_s6-ANS-DSATUR-FIRST` | partial | missing 2 vertex(s): v43, v96 |
| `C-E7-3bc988bedb-BOTH-OPT_s6-ANS-DSATUR-FIRST` | partial | missing 4 vertex(s): v50, v44, v59, v85 |
| `C-E7-bb70d478e1-GAP_s6-ANS-DSATUR-FIRST` | parse_fail | no `vertex: value` pairs: 'v65: C' |
| `C-E7-2abd8ff341-GAP_s4-ANS-RAND` | parse_fail | no `vertex: value` pairs: 'v49: A' |

