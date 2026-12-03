# Run 2026-12-03-prereg-plumbing-gpt-oss-20b-thinking-low

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `openai/gpt-oss-20b`; returned `openai/gpt-oss-20b`.
- **Provider:** routing `{'order': ['deepinfra/bf16/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['bf16']}`; served {'DeepInfra': 5}.
- **Condition:** `thinking-low`; max_tokens 32768; reasoning `{'effort': 'low'}`; sampling `{'temperature': 1.0, 'top_p': 1.0}`; no system prompt.
- **Items:** 5 (data/items/smoke/I_E6_smoke_s1.jsonl.gz, data/items/prereg-2026-12-02/plumbing/C_E5-FEWEST-plumbing_smoke_s20261202.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 0, 'not_included': 0}.
- **Status:** complete; 5 responses, 0 failed calls, 0 from cache.
- **Spend:** $0.0008 API-reported over 1 invocation(s) (last cap $0.30; dry-run estimate $0.01, worst case $0.02).
- **Code:** git `4db57fcec0123b2ca772189f8b144084b959d0d6`; scorer `scorer-1.14.0` at `4db57fcec0123b2ca772189f8b144084b959d0d6`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | Correct of ok |
|---|---|---|---|---|
| C | E5 | 2 | 2 | 0/2 (0%) |
| I | E6 | 3 | 3 | 0/3 (0%) |
| **All** | | **5** | **5** | **0/5 (0%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C | E5 | COL | 2 | 760 | 760 | 408 | 408 | 516 | 0 (0%) | 2 (100%) | 0.00010 |
| I | E6 | COL | 3 | 444 | 1,450 | 460 | 1,121 | 2,129 | 0 (0%) | 3 (100%) | 0.00021 |
| **All** | | | **5** | **444** | **1,174** | **460** | **836** | | **0** | **5** | **0.00017** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 0, max 0; 0 responses (0%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

