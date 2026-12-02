# Run 2026-12-02-smoke-new-qwen3-32b-thinking-high

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `qwen/qwen3-32b`; returned –.
- **Provider:** routing `{'order': ['deepinfra/fp8/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['fp8']}`; served –.
- **Condition:** `thinking-high`; max_tokens 32768; reasoning `{'effort': 'high'}`; sampling `{'temperature': 0.6, 'top_p': 0.95, 'top_k': 20}`; no system prompt.
- **Items:** 909 (data/items/smoke/AH_E10_smoke_s1.jsonl.gz, data/items/smoke/AH_E3_smoke_s1.jsonl.gz, data/items/smoke/AH_E4_smoke_s1.jsonl.gz, data/items/smoke/AH_E6_smoke_s1.jsonl.gz, data/items/smoke/AH_E7_smoke_s1.jsonl.gz, data/items/smoke/AH_E9_smoke_s1.jsonl.gz, data/items/smoke/B1G_E1_smoke_s1.jsonl.gz, data/items/smoke/B1G_E2_smoke_s1.jsonl.gz, data/items/smoke/B1G_E3_smoke_s1.jsonl.gz, data/items/smoke/B1G_E4_smoke_s1.jsonl.gz, data/items/smoke/B1G_E5_smoke_s1.jsonl.gz, data/items/smoke/B1G_E6_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E3_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E4_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E5_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E6_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E7_smoke_s1.jsonl.gz, data/items/smoke/C_E4_smoke_s1.jsonl.gz, data/items/smoke/C_E6_smoke_s1.jsonl.gz, data/items/smoke/DF_E10_smoke_s1.jsonl.gz, data/items/smoke/DF_E11_smoke_s1.jsonl.gz, data/items/smoke/DF_E1_smoke_s1.jsonl.gz, data/items/smoke/DF_E2_smoke_s1.jsonl.gz, data/items/smoke/DF_E3_smoke_s1.jsonl.gz, data/items/smoke/DF_E4_smoke_s1.jsonl.gz, data/items/smoke/DF_E5_smoke_s1.jsonl.gz, data/items/smoke/DF_E6_smoke_s1.jsonl.gz, data/items/smoke/DF_E7_smoke_s1.jsonl.gz, data/items/smoke/DF_E8_smoke_s1.jsonl.gz, data/items/smoke/DF_E9_smoke_s1.jsonl.gz, data/items/smoke/E_E1_smoke_s1.jsonl.gz, data/items/smoke/E_E2_smoke_s1.jsonl.gz, data/items/smoke/E_E3_smoke_s1.jsonl.gz, data/items/smoke/E_E4_smoke_s1.jsonl.gz, data/items/smoke/E_E5_smoke_s1.jsonl.gz, data/items/smoke/E_E6_smoke_s1.jsonl.gz, data/items/smoke/I_E1_smoke_s1.jsonl.gz, data/items/smoke/I_E2_smoke_s1.jsonl.gz, data/items/smoke/I_E3_smoke_s1.jsonl.gz, data/items/smoke/I_E4_smoke_s1.jsonl.gz, data/items/smoke/I_E5_smoke_s1.jsonl.gz, data/items/smoke/I_E7_smoke_s1.jsonl.gz, data/items/smoke/I_E8_smoke_s1.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 88, 'not_included': 0}.
- **Status:** stopped (fatal API error: HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context Length removed deepinfra/fp8/flex, deepinfra/fp8, deepinfra/fp8/priority, tenstorrent/fp8; Filter by Fallback removed siliconflow/fp8.","code":404,"metadata":{"routing_funnel":[{"step":"Initial Endpoints","endpoint_count":5},{"step":"Filter by Context Length","endpoint_count":1},{"step":"Filter by Fallback","endpoint_count":0}],"failed_routing_step":"Filter by Fallba); 0 responses, 16 failed calls, 0 from cache.
- **Spend:** $0.0000 API-reported over 1 invocation(s) (last cap $2.40; dry-run estimate $2.12, worst case $6.74).
- **Code:** git `7ebd89b3ebb2155edd6de4b4313069b987ea68d2`; scorer `scorer-1.13.0` at `7ebd89b3ebb2155edd6de4b4313069b987ea68d2`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | api_error | Correct of ok |
|---|---|---|---|---|
| A/H | E10 | 16 | 16 | 0/0 (–) |
| **All** | | **16** | **16** | **0/0 (–)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A/H | E10 | COL | 8 | – | – | – | – | – | 0 (0%) | 0 (0%) | – |
| A/H | E10 | KNAP | 8 | – | – | – | – | – | 0 (0%) | 0 (0%) | – |
| **All** | | | **16** | **–** | **–** | **–** | **–** | | **0** | **0** | **–** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 0, max 0; 0 responses (0%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `AH-E10-130f9dbd42-COL-K33-COL_original_anonymous_random` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-130f9dbd42-COL-K33-COL_original_named_standard` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-130f9dbd42-COL-K33-COL_original_named_random` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-130f9dbd42-COL-K33-COL_original_anonymous_standard` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-130f9dbd42-COL-K33-COL_edited_named_standard` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-130f9dbd42-COL-K33-COL_edited_named_random` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-130f9dbd42-COL-K33-COL_edited_anonymous_standard` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-130f9dbd42-COL-K33-COL_edited_anonymous_random` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-630c9f140d-KNAP-CLRS-KNAP_original_anonymous_random` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-630c9f140d-KNAP-CLRS-KNAP_original_named_standard` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-630c9f140d-KNAP-CLRS-KNAP_original_named_random` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-630c9f140d-KNAP-CLRS-KNAP_original_anonymous_standard` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-630c9f140d-KNAP-CLRS-KNAP_edited_named_standard` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-630c9f140d-KNAP-CLRS-KNAP_edited_named_random` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-630c9f140d-KNAP-CLRS-KNAP_edited_anonymous_standard` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |
| `AH-E10-630c9f140d-KNAP-CLRS-KNAP_edited_anonymous_random` | api_error | HTTP 404: {"error":{"message":"No endpoints found for qwen/qwen3-32b. Every candidate endpoint was removed during routing: Filter by Context |

