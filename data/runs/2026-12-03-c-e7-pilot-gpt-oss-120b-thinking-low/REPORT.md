# Run 2026-12-03-c-e7-pilot-gpt-oss-120b-thinking-low

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `openai/gpt-oss-120b`; returned `openai/gpt-oss-120b`.
- **Provider:** routing `{'order': ['deepinfra/bf16'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['bf16']}`; served {'DeepInfra': 960}.
- **Condition:** `thinking-low`; max_tokens 32768; reasoning `{'effort': 'low'}`; sampling `{'temperature': 1.0, 'top_p': 1.0}`; no system prompt.
- **Items:** 480 (data/items/c-e7-pilot/C_E7_dev_s1.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 0, 'not_included': 0}.
- **Status:** complete; 960 responses, 0 failed calls, 0 from cache.
- **Spend:** $0.1865 API-reported over 1 invocation(s) (last cap $0.32; dry-run estimate $1.16, worst case $5.37).
- **Code:** git `f5fc5b732b8aaa34921c098cbf45b140458255d0`; scorer `scorer-1.14.0` at `f5fc5b732b8aaa34921c098cbf45b140458255d0`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | partial | Correct of ok |
|---|---|---|---|---|---|
| C | E7 | 960 | 959 | 1 | 652/959 (68%) |
| **All** | | **960** | **959** | **1** | **652/959 (68%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C | E7 | COL | 960 | 960 | 1,061 | 555 | 618 | 476 | 0 (0%) | 960 (100%) | 0.00019 |
| **All** | | | **960** | **960** | **1,061** | **555** | **618** | | **0** | **960** | **0.00019** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 0, max 0; 0 responses (0%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `order_differs_from_requested` | 2 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `C-E7-17cca6f8a5-BOTH-OPT_s6-ANS-DSATUR-FIRST` | partial | missing 1 vertex(s): v95 |

