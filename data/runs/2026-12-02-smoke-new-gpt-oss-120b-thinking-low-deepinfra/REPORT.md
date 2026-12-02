# Run 2026-12-02-smoke-new-gpt-oss-120b-thinking-low-deepinfra

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `openai/gpt-oss-120b`; returned `openai/gpt-oss-120b`.
- **Provider:** routing `{'order': ['deepinfra/bf16'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['bf16']}`; served {'DeepInfra': 909}.
- **Condition:** `thinking-low`; max_tokens 32768; reasoning `{'effort': 'low'}`; sampling `{'temperature': 1.0, 'top_p': 1.0}`; no system prompt.
- **Items:** 909 (data/items/smoke/AH_E10_smoke_s1.jsonl.gz, data/items/smoke/AH_E3_smoke_s1.jsonl.gz, data/items/smoke/AH_E4_smoke_s1.jsonl.gz, data/items/smoke/AH_E6_smoke_s1.jsonl.gz, data/items/smoke/AH_E7_smoke_s1.jsonl.gz, data/items/smoke/AH_E9_smoke_s1.jsonl.gz, data/items/smoke/B1G_E1_smoke_s1.jsonl.gz, data/items/smoke/B1G_E2_smoke_s1.jsonl.gz, data/items/smoke/B1G_E3_smoke_s1.jsonl.gz, data/items/smoke/B1G_E4_smoke_s1.jsonl.gz, data/items/smoke/B1G_E5_smoke_s1.jsonl.gz, data/items/smoke/B1G_E6_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E3_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E4_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E5_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E6_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E7_smoke_s1.jsonl.gz, data/items/smoke/C_E4_smoke_s1.jsonl.gz, data/items/smoke/C_E6_smoke_s1.jsonl.gz, data/items/smoke/DF_E10_smoke_s1.jsonl.gz, data/items/smoke/DF_E11_smoke_s1.jsonl.gz, data/items/smoke/DF_E1_smoke_s1.jsonl.gz, data/items/smoke/DF_E2_smoke_s1.jsonl.gz, data/items/smoke/DF_E3_smoke_s1.jsonl.gz, data/items/smoke/DF_E4_smoke_s1.jsonl.gz, data/items/smoke/DF_E5_smoke_s1.jsonl.gz, data/items/smoke/DF_E6_smoke_s1.jsonl.gz, data/items/smoke/DF_E7_smoke_s1.jsonl.gz, data/items/smoke/DF_E8_smoke_s1.jsonl.gz, data/items/smoke/DF_E9_smoke_s1.jsonl.gz, data/items/smoke/E_E1_smoke_s1.jsonl.gz, data/items/smoke/E_E2_smoke_s1.jsonl.gz, data/items/smoke/E_E3_smoke_s1.jsonl.gz, data/items/smoke/E_E4_smoke_s1.jsonl.gz, data/items/smoke/E_E5_smoke_s1.jsonl.gz, data/items/smoke/E_E6_smoke_s1.jsonl.gz, data/items/smoke/I_E1_smoke_s1.jsonl.gz, data/items/smoke/I_E2_smoke_s1.jsonl.gz, data/items/smoke/I_E3_smoke_s1.jsonl.gz, data/items/smoke/I_E4_smoke_s1.jsonl.gz, data/items/smoke/I_E5_smoke_s1.jsonl.gz, data/items/smoke/I_E7_smoke_s1.jsonl.gz, data/items/smoke/I_E8_smoke_s1.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 88, 'not_included': 0}.
- **Status:** complete; 909 responses, 0 failed calls, 0 from cache.
- **Spend:** $0.1899 API-reported over 1 invocation(s) (last cap $1.10; dry-run estimate $1.59, worst case $5.10).
- **Code:** git `7ebd89b3ebb2155edd6de4b4313069b987ea68d2`; scorer `scorer-1.14.0` at `d6596e4f70b339d7bc8cc4eaf640385aa5ceb43a`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | declared_impossible | Correct of ok |
|---|---|---|---|---|---|
| A/H | E10 | 16 | 16 | 0 | 16/16 (100%) |
| A/H | E3 | 90 | 90 | 0 | 51/90 (57%) |
| A/H | E4 | 22 | 22 | 0 | 22/22 (100%) |
| A/H | E6 | 14 | 14 | 0 | 11/14 (79%) |
| A/H | E7 | 15 | 15 | 0 | 13/15 (87%) |
| A/H | E9 | 12 | 12 | 0 | 6/12 (50%) |
| B1/G | E1 | 46 | 46 | 0 | 35/46 (76%) |
| B1/G | E2 | 28 | 28 | 0 | 25/28 (89%) |
| B1/G | E3 | 18 | 18 | 0 | 17/18 (94%) |
| B1/G | E4 | 23 | 23 | 0 | 17/23 (74%) |
| B1/G | E5 | 23 | 23 | 0 | 17/23 (74%) |
| B1/G | E6 | 4 | 4 | 0 | 0/4 (0%) |
| B4/C4 | E3 | 60 | 60 | 0 | 60/60 (100%) |
| B4/C4 | E4 | 12 | 12 | 0 | 12/12 (100%) |
| B4/C4 | E5 | 36 | 36 | 0 | 36/36 (100%) |
| B4/C4 | E6 | 14 | 14 | 0 | 9/14 (64%) |
| C | E4 | 56 | 56 | 0 | 5/56 (9%) |
| D/F | E1 | 33 | 14 | 19 | 3/14 (21%) |
| D/F | E10 | 12 | 10 | 2 | 2/10 (20%) |
| D/F | E11 | 27 | 24 | 3 | 18/24 (75%) |
| D/F | E2 | 8 | 5 | 3 | 1/5 (20%) |
| D/F | E3 | 10 | 3 | 7 | 0/3 (0%) |
| D/F | E4 | 8 | 6 | 2 | 1/6 (17%) |
| D/F | E5 | 4 | 3 | 1 | 0/3 (0%) |
| D/F | E6 | 11 | 11 | 0 | 9/11 (82%) |
| D/F | E7 | 14 | 11 | 3 | 2/11 (18%) |
| D/F | E8 | 1 | 1 | 0 | 0/1 (0%) |
| D/F | E9 | 9 | 9 | 0 | 1/9 (11%) |
| E | E1 | 96 | 96 | 0 | 70/96 (73%) |
| E | E2 | 24 | 24 | 0 | 9/24 (38%) |
| E | E3 | 56 | 56 | 0 | 34/56 (61%) |
| E | E4 | 36 | 36 | 0 | 9/36 (25%) |
| E | E5 | 4 | 4 | 0 | 2/4 (50%) |
| E | E6 | 1 | 1 | 0 | 1/1 (100%) |
| I | E1 | 4 | 4 | 0 | 3/4 (75%) |
| I | E2 | 3 | 3 | 0 | 1/3 (33%) |
| I | E3 | 5 | 5 | 0 | 2/5 (40%) |
| I | E4 | 20 | 20 | 0 | 10/20 (50%) |
| I | E5 | 16 | 16 | 0 | 11/16 (69%) |
| I | E7 | 6 | 6 | 0 | 5/6 (83%) |
| I | E8 | 12 | 12 | 0 | 12/12 (100%) |
| **All** | | **909** | **869** | **40** | **558/869 (64%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A/H | E10 | COL | 8 | 260 | 242 | 107 | 115 | 233 | 0 (0%) | 8 (100%) | 0.00005 |
| A/H | E10 | KNAP | 8 | 128 | 128 | 62 | 62 | 183 | 0 (0%) | 8 (100%) | 0.00003 |
| A/H | E3 | COL | 45 | 97 | 263 | 87 | 209 | 407 | 0 (0%) | 45 (100%) | 0.00006 |
| A/H | E3 | SAT | 45 | 1,381 | 1,885 | 815 | 1,197 | 2,001 | 0 (0%) | 45 (100%) | 0.00039 |
| A/H | E4 | ENT | 22 | 354 | 355 | 309 | 301 | 201 | 0 (0%) | 22 (100%) | 0.00007 |
| A/H | E6 | ENT | 10 | 504 | 508 | 412 | 396 | 229 | 0 (0%) | 10 (100%) | 0.00009 |
| A/H | E6 | SAT | 4 | 2,080 | 2,271 | 1,274 | 1,470 | 1,645 | 0 (0%) | 4 (100%) | 0.00044 |
| A/H | E7 | COL | 5 | 147 | 177 | 123 | 112 | 396 | 0 (0%) | 5 (100%) | 0.00004 |
| A/H | E7 | ENT | 5 | 1,196 | 1,205 | 996 | 971 | 271 | 0 (0%) | 5 (100%) | 0.00021 |
| A/H | E7 | SAT | 5 | 3,051 | 2,782 | 1,897 | 1,643 | 1,666 | 0 (0%) | 5 (100%) | 0.00053 |
| A/H | E9 | SAT | 12 | 408 | 1,384 | 380 | 875 | 5,773 | 0 (0%) | 12 (100%) | 0.00043 |
| B1/G | E1 | ENT | 46 | 626 | 704 | 548 | 653 | 2,276 | 0 (0%) | 46 (100%) | 0.00020 |
| B1/G | E2 | ENT | 28 | 240 | 334 | 130 | 214 | 419 | 0 (0%) | 28 (100%) | 0.00007 |
| B1/G | E3 | ENT | 18 | 440 | 482 | 335 | 365 | 1,819 | 0 (0%) | 18 (100%) | 0.00014 |
| B1/G | E4 | COL | 12 | 1,045 | 1,027 | 852 | 850 | 293 | 0 (0%) | 12 (100%) | 0.00018 |
| B1/G | E4 | SAT | 11 | 1,986 | 1,873 | 1,457 | 1,335 | 651 | 0 (0%) | 11 (100%) | 0.00034 |
| B1/G | E5 | COL | 12 | 804 | 923 | 657 | 689 | 379 | 0 (0%) | 12 (100%) | 0.00017 |
| B1/G | E5 | ENT | 5 | 523 | 766 | 362 | 645 | 1,822 | 0 (0%) | 5 (100%) | 0.00020 |
| B1/G | E5 | SAT | 6 | 2,822 | 2,723 | 2,066 | 2,014 | 1,544 | 0 (0%) | 6 (100%) | 0.00051 |
| B1/G | E6 | KNAP | 4 | 1,197 | 1,186 | 794 | 815 | 344 | 0 (0%) | 4 (100%) | 0.00021 |
| B4/C4 | E3 | ENT | 60 | 341 | 363 | 186 | 211 | 359 | 0 (0%) | 60 (100%) | 0.00007 |
| B4/C4 | E4 | ENT | 12 | 132 | 130 | 74 | 76 | 142 | 0 (0%) | 12 (100%) | 0.00003 |
| B4/C4 | E5 | ENT | 36 | 157 | 187 | 75 | 88 | 163 | 0 (0%) | 36 (100%) | 0.00004 |
| B4/C4 | E6 | COL | 10 | 936 | 896 | 767 | 750 | 314 | 0 (0%) | 10 (100%) | 0.00016 |
| B4/C4 | E6 | SAT | 4 | 726 | 748 | 634 | 641 | 364 | 0 (0%) | 4 (100%) | 0.00014 |
| C | E4 | COL | 24 | 2,110 | 1,951 | 1,412 | 1,334 | 984 | 0 (0%) | 24 (100%) | 0.00037 |
| C | E4 | SAT | 32 | 1,972 | 1,790 | 1,246 | 1,221 | 1,635 | 0 (0%) | 32 (100%) | 0.00036 |
| D/F | E1 | SAT | 33 | 1,114 | 1,879 | 775 | 1,232 | 2,022 | 0 (0%) | 33 (100%) | 0.00039 |
| D/F | E10 | SAT | 12 | 2,206 | 2,387 | 1,366 | 1,442 | 813 | 0 (0%) | 12 (100%) | 0.00043 |
| D/F | E11 | COL | 18 | 86 | 370 | 66 | 296 | 258 | 0 (0%) | 18 (100%) | 0.00007 |
| D/F | E11 | SAT | 9 | 3,440 | 3,450 | 2,379 | 2,276 | 1,849 | 0 (0%) | 9 (100%) | 0.00065 |
| D/F | E2 | SAT | 8 | 2,325 | 2,724 | 1,428 | 1,740 | 1,375 | 0 (0%) | 8 (100%) | 0.00051 |
| D/F | E3 | SAT | 10 | 41 | 1,496 | 33 | 1,045 | 2,147 | 0 (0%) | 10 (100%) | 0.00033 |
| D/F | E4 | SAT | 8 | 1,821 | 1,782 | 1,233 | 1,192 | 1,177 | 0 (0%) | 8 (100%) | 0.00034 |
| D/F | E5 | SAT | 4 | 1,044 | 1,129 | 642 | 737 | 1,340 | 0 (0%) | 4 (100%) | 0.00023 |
| D/F | E6 | COL | 4 | 478 | 775 | 80 | 280 | 560 | 0 (0%) | 4 (100%) | 0.00015 |
| D/F | E6 | SAT | 7 | 1,664 | 1,648 | 938 | 942 | 1,102 | 0 (0%) | 7 (100%) | 0.00031 |
| D/F | E7 | COL | 4 | 1,599 | 1,947 | 1,050 | 1,150 | 609 | 0 (0%) | 4 (100%) | 0.00035 |
| D/F | E7 | SAT | 6 | 1,858 | 1,738 | 1,060 | 1,105 | 1,561 | 0 (0%) | 6 (100%) | 0.00034 |
| D/F | E7 | TSP | 4 | 1,790 | 1,841 | 836 | 808 | 564 | 0 (0%) | 4 (100%) | 0.00033 |
| D/F | E8 | SAT | 1 | 1,579 | 1,579 | 1,052 | 1,052 | 1,115 | 0 (0%) | 1 (100%) | 0.00031 |
| D/F | E9 | KNAP | 9 | 1,338 | 1,270 | 841 | 870 | 293 | 0 (0%) | 9 (100%) | 0.00023 |
| E | E1 | SAT | 96 | 540 | 748 | 506 | 702 | 1,182 | 0 (0%) | 96 (100%) | 0.00017 |
| E | E2 | SAT | 24 | 1,258 | 1,411 | 1,207 | 1,307 | 2,115 | 0 (0%) | 24 (100%) | 0.00030 |
| E | E3 | COL | 28 | 74 | 139 | 62 | 117 | 381 | 0 (0%) | 28 (100%) | 0.00004 |
| E | E3 | SAT | 28 | 402 | 800 | 369 | 802 | 878 | 0 (0%) | 28 (100%) | 0.00017 |
| E | E4 | SAT | 36 | 270 | 1,228 | 267 | 1,140 | 1,926 | 0 (0%) | 36 (100%) | 0.00027 |
| E | E5 | SAT | 4 | 1,658 | 2,037 | 1,512 | 1,925 | 681 | 0 (0%) | 4 (100%) | 0.00037 |
| E | E6 | SAT | 1 | 1,007 | 1,007 | 913 | 913 | 351 | 0 (0%) | 1 (100%) | 0.00018 |
| I | E1 | COL | 4 | 962 | 1,142 | 700 | 964 | 1,127 | 0 (0%) | 4 (100%) | 0.00023 |
| I | E2 | COL | 3 | 1,735 | 1,777 | 981 | 1,214 | 1,359 | 0 (0%) | 3 (100%) | 0.00035 |
| I | E3 | COL | 5 | 1,290 | 1,261 | 1,098 | 1,196 | 1,834 | 0 (0%) | 5 (100%) | 0.00028 |
| I | E4 | COL | 20 | 1,353 | 1,493 | 1,047 | 1,305 | 1,290 | 0 (0%) | 20 (100%) | 0.00030 |
| I | E5 | COL | 16 | 675 | 929 | 601 | 740 | 939 | 0 (0%) | 16 (100%) | 0.00019 |
| I | E7 | SAT | 6 | 739 | 891 | 484 | 607 | 960 | 0 (0%) | 6 (100%) | 0.00019 |
| I | E8 | ENT | 12 | 224 | 227 | 126 | 127 | 158 | 0 (0%) | 12 (100%) | 0.00004 |
| **All** | | | **909** | **484** | **1,008** | **379** | **748** | | **0** | **909** | **0.00021** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 24, max 1,029; 188 responses (21%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `witness_missing` | 50 |
| `assignment_as_pairs` | 25 |
| `assignment_as_object` | 20 |
| `witness_key_colouring` | 11 |
| `latex_unwrapped` | 11 |
| `answer_before_marker` | 10 |
| `verdict_beside_answer` | 10 |
| `witness_key_assignment` | 7 |
| `witness_partial` | 3 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `DF-E10-847cafef45-j=0_LEARN` | declared_impossible | unknown |
| `DF-E10-847cafef45-j=4_LEARN` | declared_impossible | unknown |
| `DF-E11-abc87df8a3-PHP_CNF_k=5` | declared_impossible | unknown |
| `DF-E11-11259b3548-PHP_CNF_k=6` | declared_impossible | unknown |
| `DF-E11-51374502cc-PHP_CNF_k=7` | declared_impossible | unknown |
| `DF-E1-462705a0f9-size_n=10_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-27bf03c2df-size_n=12_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-f2dbff604f-size_n=15_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-1c3a32fc10-size_n=22_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-5afb615b65-size_n=30_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-c50af32d35-size_n=36_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-c50af32d35-size_n=36_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-d69287c7c1-size_n=42_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-d69287c7c1-size_n=42_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-cfdd9c98e6-size_n=50_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-cfdd9c98e6-size_n=50_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-015ef7c07f-size_n=60_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-015ef7c07f-size_n=60_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-dc225a1f9a-size_n=72_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-dc225a1f9a-size_n=72_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-596146185a-density_α=3.5` | declared_impossible | UNKNOWN |
| `DF-E1-5af4f477db-density_α=4.26` | declared_impossible | UNKNOWN |
| `DF-E1-4124493e02-density_α=5.2` | declared_impossible | UNKNOWN |
| `DF-E1-fc82f6e7c9-density_α=6` | declared_impossible | UNKNOWN |
| `DF-E2-a96cbecd0f-n=15_W-high_F-low` | declared_impossible | UNKNOWN |

