# Run 2026-12-03-prereg-gpt-oss-20b-thinking-low

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `openai/gpt-oss-20b`; returned `openai/gpt-oss-20b`.
- **Provider:** routing `{'order': ['deepinfra/bf16/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['bf16']}`; served {'DeepInfra': 3560}.
- **Condition:** `thinking-low`; max_tokens 32768; reasoning `{'effort': 'low'}`; sampling `{'temperature': 1.0, 'top_p': 1.0}`; no system prompt.
- **Items:** 1780 (data/items/prereg-2026-12-02/C_E2-COL_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/C_E1-COL_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/I_E6-L_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/AH_E5-ENT_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/C_E5-COL_dev_s20261202.jsonl.gz, data/items/prereg-2026-12-02/C_E2-KNAP_dev_s20261202.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 0, 'not_included': 0}.
- **Status:** complete; 3560 responses, 0 failed calls, 0 from cache.
- **Spend:** $0.4502 API-reported over 1 invocation(s) (last cap $1.23; dry-run estimate $3.10, worst case $13.11).
- **Code:** git `4db57fcec0123b2ca772189f8b144084b959d0d6`; scorer `scorer-1.14.0` at `4db57fcec0123b2ca772189f8b144084b959d0d6`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | parse_fail | refusal | partial | Correct of ok |
|---|---|---|---|---|---|---|---|
| A/H | E5 | 320 | 288 | 32 | 0 | 0 | 200/288 (69%) |
| C | E1 | 480 | 475 | 5 | 0 | 0 | 220/475 (46%) |
| C | E2 | 1800 | 1798 | 2 | 0 | 0 | 746/1798 (41%) |
| C | E5 | 640 | 628 | 9 | 2 | 1 | 12/628 (2%) |
| I | E6 | 320 | 320 | 0 | 0 | 0 | 45/320 (14%) |
| **All** | | **3560** | **3509** | **48** | **2** | **1** | **1223/3509 (35%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A/H | E5 | ENT | 320 | 670 | 714 | 552 | 597 | 249 | 0 (0%) | 320 (100%) | 0.00008 |
| C | E1 | COL | 480 | 1,350 | 1,424 | 786 | 868 | 478 | 0 (0%) | 480 (100%) | 0.00017 |
| C | E2 | COL | 600 | 1,238 | 1,299 | 706 | 783 | 471 | 0 (0%) | 600 (100%) | 0.00015 |
| C | E2 | KNAP | 1200 | 815 | 853 | 532 | 549 | 203 | 0 (0%) | 1200 (100%) | 0.00010 |
| C | E5 | COL | 640 | 474 | 948 | 306 | 555 | 520 | 0 (0%) | 640 (100%) | 0.00012 |
| I | E6 | COL | 320 | 387 | 1,105 | 395 | 1,025 | 2,570 | 0 (0%) | 320 (100%) | 0.00017 |
| **All** | | | **3560** | **905** | **1,032** | **592** | **680** | | **0** | **3560** | **0.00013** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 0, max 19; 0 responses (0%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `terse_fact` | 29 |
| `order_differs_from_requested` | 9 |
| `extra_text_in_block` | 5 |
| `no_answer_marker` | 3 |
| `answer_only_in_reasoning` | 2 |
| `fenced_answer_no_marker` | 1 |
| `no_answer_label` | 1 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `C-E1-cd7337eece-COL_c3-ANS-LABEL` | parse_fail | no `vertex: value` pairs: 'v11: C' |
| `C-E1-543da3507d-COL_c4-ANS-RAND` | parse_fail | no `vertex: value` pairs: 'v39: D' |
| `C-E1-2f120940ff-COL_c4-ANS-RAND` | parse_fail | empty content |
| `C-E1-3eb418d463-COL_c3-ANS-LABEL` | parse_fail | no `vertex: value` pairs: 'v11: A' |
| `C-E1-3eb418d463-COL_c3-ANS-LABEL` | parse_fail | no `vertex: value` pairs: 'v11: B' |
| `AH-E5-a605004a57-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['switch is down'] |
| `AH-E5-bdc49ce36b-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['heater is off'] |
| `AH-E5-bdc49ce36b-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['heater is off'] |
| `AH-E5-40243a8f7e-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['The screen is off'] |
| `AH-E5-40243a8f7e-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['screen is off'] |
| `AH-E5-78eb1912b1-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['switch is down'] |
| `AH-E5-94589c54ed-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['the dial is turned (D is true)', 'the heater is not on (H is false)', 'the gauge is not high (G is false)', 'the lam |
| `AH-E5-94589c54ed-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['gauge is low', 'heater is off'] |
| `AH-E5-ee0c710792-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['screen is off'] |
| `AH-E5-ee0c710792-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['screen is off'] |
| `AH-E5-ee0c710792-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['screen is off'] |
| `AH-E5-529d58250f-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['Bell ringing', 'Door closed', 'Switch not up', 'Fan not spinning'] |
| `AH-E5-529d58250f-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['The switch is down'] |
| `AH-E5-f50eba63dd-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['heater is off'] |
| `AH-E5-f50eba63dd-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['heater is off'] |
| `AH-E5-f50eba63dd-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['heater is off'] |
| `AH-E5-de45119753-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['relay is open', 'screen is off'] |
| `AH-E5-0e06dfe71a-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['Timer not set', 'Relay open', 'Door not open'] |
| `AH-E5-0e06dfe71a-ENT-ENT_I+R` | parse_fail | unrecognised fact(s): ['relay_not_closed', 'screen_not_on', 'timer_not_set', 'door_closed'] |
| `AH-E5-e22df7032d-ENT-ENT_I` | parse_fail | unrecognised fact(s): ['sensor is inactive'] |

