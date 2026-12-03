# Run 2026-12-03-c-e7-pilot-qwen3-14b-thinking-high

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `qwen/qwen3-14b`; returned `qwen/qwen3-14b`.
- **Provider:** routing `{'order': ['deepinfra/fp8/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['fp8']}`; served {'DeepInfra': 960}.
- **Condition:** `thinking-high`; max_tokens 32768; reasoning `{'effort': 'high'}`; sampling `{'temperature': 0.6, 'top_p': 0.95, 'top_k': 20}`; no system prompt.
- **Items:** 480 (data/items/c-e7-pilot/C_E7_dev_s1.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 0, 'not_included': 0}.
- **Status:** complete; 960 responses, 0 failed calls, 0 from cache.
- **Spend:** $1.6198 API-reported over 1 invocation(s) (last cap $2.67; dry-run estimate $1.34, worst case $6.09).
- **Code:** git `c32f4cac1fe6681876afde8eb73e74a7d34132b5`; scorer `scorer-1.14.0` at `c32f4cac1fe6681876afde8eb73e74a7d34132b5`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | partial | truncated | Correct of ok |
|---|---|---|---|---|---|---|
| C | E7 | 960 | 958 | 1 | 1 | 897/958 (94%) |
| **All** | | **960** | **958** | **1** | **1** | **897/958 (94%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C | E7 | COL | 960 | 7,668 | 8,512 | 4,937 | 5,403 | 552 | 1 (0%) | 960 (100%) | 0.00169 |
| **All** | | | **960** | **7,668** | **8,512** | **4,937** | **5,403** | | **1** | **960** | **0.00169** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 52, max 863; 129 responses (13%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `no_answer_label` | 111 |
| `no_answer_marker` | 39 |
| `extra_text_in_block` | 10 |
| `latex_unwrapped` | 8 |
| `order_differs_from_requested` | 2 |
| `fenced_answer_no_marker` | 1 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `C-E7-e71f09ba6e-GAP_s2-ANS-DSATUR` | partial | missing 1 vertex(s): v98 |

## Truncation by cell (censored, SCOPE §6 rule 2)

| Eval | Cell | Truncated |
|---|---|---|
| E7 | GAP/s5-RELIST-DSATUR | 1 |

