# Run 2026-12-03-prereg-plumbing-qwen3-14b-thinking-high

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `qwen/qwen3-14b`; returned `qwen/qwen3-14b`.
- **Provider:** routing `{'order': ['deepinfra/fp8/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['fp8']}`; served {'DeepInfra': 5}.
- **Condition:** `thinking-high`; max_tokens 32768; reasoning `{'effort': 'high'}`; sampling `{'temperature': 0.6, 'top_p': 0.95, 'top_k': 20}`; no system prompt.
- **Items:** 5 (data/items/smoke/I_E6_smoke_s1.jsonl.gz, data/items/prereg-2026-12-02/plumbing/C_E5-FEWEST-plumbing_smoke_s20261202.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 0, 'not_included': 0}.
- **Status:** complete; 5 responses, 0 failed calls, 0 from cache.
- **Spend:** $0.0113 API-reported over 1 invocation(s) (last cap $0.30; dry-run estimate $0.01, worst case $0.03).
- **Code:** git `4db57fcec0123b2ca772189f8b144084b959d0d6`; scorer `scorer-1.14.0` at `4db57fcec0123b2ca772189f8b144084b959d0d6`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | Correct of ok |
|---|---|---|---|---|
| C | E5 | 2 | 2 | 1/2 (50%) |
| I | E6 | 3 | 3 | 2/3 (67%) |
| **All** | | **5** | **5** | **3/5 (60%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C | E5 | COL | 2 | 11,275 | 11,275 | 6,338 | 6,338 | 622 | 0 (0%) | 2 (100%) | 0.00222 |
| I | E6 | COL | 3 | 9,998 | 10,807 | 7,772 | 8,032 | 2,228 | 0 (0%) | 3 (100%) | 0.00229 |
| **All** | | | **5** | **9,998** | **10,994** | **7,228** | **7,355** | | **0** | **5** | **0.00226** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 0, max 0; 0 responses (0%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

