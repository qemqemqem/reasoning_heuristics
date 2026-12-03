# Run 2026-12-03-prereg-gpt-oss-120b-thinking-low

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `openai/gpt-oss-120b`; returned `openai/gpt-oss-120b`.
- **Provider:** routing `{'order': ['deepinfra/bf16'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['bf16']}`; served {'DeepInfra': 3560}.
- **Condition:** `thinking-low`; max_tokens 32768; reasoning `{'effort': 'low'}`; sampling `{'temperature': 1.0, 'top_p': 1.0}`; no system prompt.
- **Items:** 1780 (data/items/prereg-2026-12-02/C_E2-COL_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/C_E1-COL_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/I_E6-L_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/AH_E5-ENT_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/C_E5-COL_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/C_E2-KNAP_dev_s20261202.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 0, 'not_included': 0}.
- **Status:** complete; 3560 responses, 0 failed calls, 0 from cache.
- **Spend:** $0.6923 API-reported over 2 invocation(s) (last cap $2.02; dry-run estimate $4.70, worst case $19.91).
- **Code:** git `4db57fcec0123b2ca772189f8b144084b959d0d6`; scorer `scorer-1.14.0` at `4db57fcec0123b2ca772189f8b144084b959d0d6`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | parse_fail | Correct of ok |
|---|---|---|---|---|---|
| A/H | E5 | 320 | 316 | 4 | 95/316 (30%) |
| C | E1 | 480 | 480 | 0 | 260/480 (54%) |
| C | E2 | 1800 | 1800 | 0 | 869/1800 (48%) |
| C | E5 | 640 | 640 | 0 | 59/640 (9%) |
| I | E6 | 320 | 320 | 0 | 176/320 (55%) |
| **All** | | **3560** | **3556** | **4** | **1459/3556 (41%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A/H | E5 | ENT | 320 | 784 | 834 | 634 | 666 | 249 | 0 (0%) | 320 (100%) | 0.00015 |
| C | E1 | COL | 480 | 976 | 1,089 | 566 | 640 | 478 | 0 (0%) | 480 (100%) | 0.00020 |
| C | E2 | COL | 600 | 898 | 1,009 | 521 | 591 | 471 | 0 (0%) | 600 (100%) | 0.00019 |
| C | E2 | KNAP | 1200 | 704 | 720 | 490 | 500 | 203 | 0 (0%) | 1200 (100%) | 0.00013 |
| C | E5 | COL | 640 | 1,688 | 1,625 | 964 | 984 | 520 | 0 (0%) | 640 (100%) | 0.00029 |
| I | E6 | COL | 320 | 1,472 | 1,404 | 1,400 | 1,334 | 2,570 | 0 (0%) | 320 (100%) | 0.00031 |
| **All** | | | **3560** | **863** | **1,053** | **565** | **711** | | **0** | **3560** | **0.00019** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 0, max 397; 6 responses (0%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `order_differs_from_requested` | 3 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `AH-E5-2e1ffe9c86-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['not dial is turned', 'not valve is open'] |
| `AH-E5-eef806f27a-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['pump is running or sensor is not active'] |
| `AH-E5-032552353a-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['lamp is lit or screen is on'] |
| `AH-E5-8f849252e9-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['relay is open', 'switch is down'] |

