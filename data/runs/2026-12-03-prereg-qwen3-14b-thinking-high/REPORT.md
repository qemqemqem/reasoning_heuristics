# Run 2026-12-03-prereg-qwen3-14b-thinking-high

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `qwen/qwen3-14b`; returned `qwen/qwen3-14b`.
- **Provider:** routing `{'order': ['deepinfra/fp8/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['fp8']}`; served {'DeepInfra': 2360}.
- **Condition:** `thinking-high`; max_tokens 32768; reasoning `{'effort': 'high'}`; sampling `{'temperature': 0.6, 'top_p': 0.95, 'top_k': 20}`; no system prompt.
- **Items:** 1180 (data/items/prereg-2026-12-02/C_E2-COL_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/C_E1-COL_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/I_E6-L_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/AH_E5-ENT_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/C_E5-COL_dev_s20261202.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 0, 'not_included': 0}.
- **Status:** complete; 2360 responses, 0 failed calls, 0 from cache.
- **Spend:** $4.7227 API-reported over 1 invocation(s) (last cap $8.19; dry-run estimate $4.02, worst case $15.02).
- **Code:** git `4db57fcec0123b2ca772189f8b144084b959d0d6`; scorer `scorer-1.14.0` at `1be2ece28334bc90d6d6dc0ccabb7ac3b5838a5d`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | parse_fail | truncated | Correct of ok |
|---|---|---|---|---|---|---|
| A/H | E5 | 320 | 299 | 21 | 0 | 257/299 (86%) |
| C | E1 | 480 | 480 | 0 | 0 | 426/480 (89%) |
| C | E2 | 600 | 597 | 0 | 3 | 227/597 (38%) |
| C | E5 | 640 | 630 | 0 | 10 | 197/630 (31%) |
| I | E6 | 320 | 320 | 0 | 0 | 301/320 (94%) |
| **All** | | **2360** | **2326** | **21** | **13** | **1408/2326 (61%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A/H | E5 | ENT | 320 | 2,554 | 2,743 | 2,446 | 2,612 | 204 | 0 (0%) | 320 (100%) | 0.00055 |
| C | E1 | COL | 480 | 9,032 | 9,669 | 5,770 | 6,104 | 554 | 0 (0%) | 480 (100%) | 0.00191 |
| C | E2 | COL | 600 | 8,624 | 9,014 | 5,477 | 5,679 | 545 | 3 (0%) | 600 (100%) | 0.00178 |
| C | E5 | COL | 640 | 15,534 | 15,754 | 9,198 | 9,270 | 626 | 10 (2%) | 640 (100%) | 0.00308 |
| I | E6 | COL | 320 | 7,832 | 8,232 | 6,828 | 7,169 | 2,649 | 0 (0%) | 320 (100%) | 0.00183 |
| **All** | | | **2360** | **9,117** | **10,019** | **6,184** | **6,526** | | **13** | **2360** | **0.00200** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 83, max 894; 525 responses (22%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `no_answer_marker` | 123 |
| `latex_unwrapped` | 45 |
| `extra_text_in_block` | 25 |
| `label_variant` | 12 |
| `fenced_answer_no_marker` | 7 |
| `no_answer_label` | 3 |
| `answer_repeated` | 1 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `AH-E5-a605004a57-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['the switch is down'] |
| `AH-E5-bdc49ce36b-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['heater is off'] |
| `AH-E5-bdc49ce36b-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['heater is off'] |
| `AH-E5-ee0c710792-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['screen is off'] |
| `AH-E5-8b08535445-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['gate is open'] |
| `AH-E5-8b08535445-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['gate is open'] |
| `AH-E5-529d58250f-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['switch is down'] |
| `AH-E5-529d58250f-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['the door is closed', 'the switch is down'] |
| `AH-E5-de45119753-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['relay is open'] |
| `AH-E5-032552353a-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['valve is closed'] |
| `AH-E5-7d867e51f5-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['D'] |
| `AH-E5-383824b136-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['gate is open'] |
| `AH-E5-383824b136-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['gate is open'] |
| `AH-E5-383824b136-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['gate is open'] |
| `AH-E5-8e3b17cec9-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['the valve is closed'] |
| `AH-E5-418c4c2b0b-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['gate is open'] |
| `AH-E5-418c4c2b0b-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['the gate is open'] |
| `AH-E5-9acde8a055-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['the door is closed', 'the valve is closed', 'the relay is open'] |
| `AH-E5-9acde8a055-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['the door is closed', 'the valve is closed', 'the relay is open'] |
| `AH-E5-9acde8a055-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['The relay is open'] |
| `AH-E5-b2f25b6810-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['the door is closed', 'the heater is off'] |

## Truncation by cell (censored, SCOPE §6 rule 2)

| Eval | Cell | Truncated |
|---|---|---|
| E2 | COL/DSATUR-vs-LF/D(LF|DSATUR) | 1 |
| E2 | COL/DSATUR-vs-LF/PLACEBO | 1 |
| E2 | COL/FF-vs-DSATUR/G-ONLY | 1 |
| E5 | COL/CONTROL/vA/eA | 4 |
| E5 | COL/CONTROL/vA/eA/FEWEST | 2 |
| E5 | COL/STUCK/vA/eA | 1 |
| E5 | COL/STUCK/vA/eA/FEWEST | 3 |

