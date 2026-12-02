# Run 2026-12-02-smoke-new-gpt-oss-20b-thinking-low-deepinfra

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `openai/gpt-oss-20b`; returned `openai/gpt-oss-20b`.
- **Provider:** routing `{'order': ['deepinfra/bf16/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['bf16']}`; served {'DeepInfra': 909}.
- **Condition:** `thinking-low`; max_tokens 32768; reasoning `{'effort': 'low'}`; sampling `{'temperature': 1.0, 'top_p': 1.0}`; no system prompt.
- **Items:** 909 (data/items/smoke/AH_E10_smoke_s1.jsonl.gz, data/items/smoke/AH_E3_smoke_s1.jsonl.gz, data/items/smoke/AH_E4_smoke_s1.jsonl.gz, data/items/smoke/AH_E6_smoke_s1.jsonl.gz, data/items/smoke/AH_E7_smoke_s1.jsonl.gz, data/items/smoke/AH_E9_smoke_s1.jsonl.gz, data/items/smoke/B1G_E1_smoke_s1.jsonl.gz, data/items/smoke/B1G_E2_smoke_s1.jsonl.gz, data/items/smoke/B1G_E3_smoke_s1.jsonl.gz, data/items/smoke/B1G_E4_smoke_s1.jsonl.gz, data/items/smoke/B1G_E5_smoke_s1.jsonl.gz, data/items/smoke/B1G_E6_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E3_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E4_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E5_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E6_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E7_smoke_s1.jsonl.gz, data/items/smoke/C_E4_smoke_s1.jsonl.gz, data/items/smoke/C_E6_smoke_s1.jsonl.gz, data/items/smoke/DF_E10_smoke_s1.jsonl.gz, data/items/smoke/DF_E11_smoke_s1.jsonl.gz, data/items/smoke/DF_E1_smoke_s1.jsonl.gz, data/items/smoke/DF_E2_smoke_s1.jsonl.gz, data/items/smoke/DF_E3_smoke_s1.jsonl.gz, data/items/smoke/DF_E4_smoke_s1.jsonl.gz, data/items/smoke/DF_E5_smoke_s1.jsonl.gz, data/items/smoke/DF_E6_smoke_s1.jsonl.gz, data/items/smoke/DF_E7_smoke_s1.jsonl.gz, data/items/smoke/DF_E8_smoke_s1.jsonl.gz, data/items/smoke/DF_E9_smoke_s1.jsonl.gz, data/items/smoke/E_E1_smoke_s1.jsonl.gz, data/items/smoke/E_E2_smoke_s1.jsonl.gz, data/items/smoke/E_E3_smoke_s1.jsonl.gz, data/items/smoke/E_E4_smoke_s1.jsonl.gz, data/items/smoke/E_E5_smoke_s1.jsonl.gz, data/items/smoke/E_E6_smoke_s1.jsonl.gz, data/items/smoke/I_E1_smoke_s1.jsonl.gz, data/items/smoke/I_E2_smoke_s1.jsonl.gz, data/items/smoke/I_E3_smoke_s1.jsonl.gz, data/items/smoke/I_E4_smoke_s1.jsonl.gz, data/items/smoke/I_E5_smoke_s1.jsonl.gz, data/items/smoke/I_E7_smoke_s1.jsonl.gz, data/items/smoke/I_E8_smoke_s1.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 88, 'not_included': 0}.
- **Status:** complete; 909 responses, 0 failed calls, 0 from cache.
- **Spend:** $0.1230 API-reported over 1 invocation(s) (last cap $0.90; dry-run estimate $1.05, worst case $3.36).
- **Code:** git `7ebd89b3ebb2155edd6de4b4313069b987ea68d2`; scorer `scorer-1.14.0` at `d6596e4f70b339d7bc8cc4eaf640385aa5ceb43a`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | declared_impossible | partial | Correct of ok |
|---|---|---|---|---|---|---|
| A/H | E10 | 16 | 16 | 0 | 0 | 14/16 (88%) |
| A/H | E3 | 90 | 90 | 0 | 0 | 48/90 (53%) |
| A/H | E4 | 22 | 22 | 0 | 0 | 22/22 (100%) |
| A/H | E6 | 14 | 14 | 0 | 0 | 10/14 (71%) |
| A/H | E7 | 15 | 15 | 0 | 0 | 13/15 (87%) |
| A/H | E9 | 12 | 12 | 0 | 0 | 6/12 (50%) |
| B1/G | E1 | 46 | 46 | 0 | 0 | 34/46 (74%) |
| B1/G | E2 | 28 | 28 | 0 | 0 | 24/28 (86%) |
| B1/G | E3 | 18 | 18 | 0 | 0 | 14/18 (78%) |
| B1/G | E4 | 23 | 23 | 0 | 0 | 15/23 (65%) |
| B1/G | E5 | 23 | 23 | 0 | 0 | 15/23 (65%) |
| B1/G | E6 | 4 | 4 | 0 | 0 | 1/4 (25%) |
| B4/C4 | E3 | 60 | 58 | 2 | 0 | 58/58 (100%) |
| B4/C4 | E4 | 12 | 12 | 0 | 0 | 12/12 (100%) |
| B4/C4 | E5 | 36 | 36 | 0 | 0 | 36/36 (100%) |
| B4/C4 | E6 | 14 | 14 | 0 | 0 | 10/14 (71%) |
| C | E4 | 56 | 56 | 0 | 0 | 0/56 (0%) |
| D/F | E1 | 33 | 24 | 9 | 0 | 6/24 (25%) |
| D/F | E10 | 12 | 11 | 1 | 0 | 4/11 (36%) |
| D/F | E11 | 27 | 26 | 1 | 0 | 20/26 (77%) |
| D/F | E2 | 8 | 4 | 4 | 0 | 0/4 (0%) |
| D/F | E3 | 10 | 5 | 5 | 0 | 0/5 (0%) |
| D/F | E4 | 8 | 7 | 1 | 0 | 1/7 (14%) |
| D/F | E5 | 4 | 3 | 1 | 0 | 1/3 (33%) |
| D/F | E6 | 11 | 11 | 0 | 0 | 9/11 (82%) |
| D/F | E7 | 14 | 12 | 2 | 0 | 0/12 (0%) |
| D/F | E8 | 1 | 1 | 0 | 0 | 0/1 (0%) |
| D/F | E9 | 9 | 9 | 0 | 0 | 0/9 (0%) |
| E | E1 | 96 | 96 | 0 | 0 | 69/96 (72%) |
| E | E2 | 24 | 24 | 0 | 0 | 11/24 (46%) |
| E | E3 | 56 | 56 | 0 | 0 | 38/56 (68%) |
| E | E4 | 36 | 36 | 0 | 0 | 10/36 (28%) |
| E | E5 | 4 | 4 | 0 | 0 | 1/4 (25%) |
| E | E6 | 1 | 1 | 0 | 0 | 1/1 (100%) |
| I | E1 | 4 | 4 | 0 | 0 | 0/4 (0%) |
| I | E2 | 3 | 3 | 0 | 0 | 0/3 (0%) |
| I | E3 | 5 | 5 | 0 | 0 | 1/5 (20%) |
| I | E4 | 20 | 19 | 0 | 1 | 6/19 (32%) |
| I | E5 | 16 | 16 | 0 | 0 | 12/16 (75%) |
| I | E7 | 6 | 6 | 0 | 0 | 4/6 (67%) |
| I | E8 | 12 | 12 | 0 | 0 | 12/12 (100%) |
| **All** | | **909** | **882** | **26** | **1** | **538/882 (61%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A/H | E10 | COL | 8 | 256 | 276 | 136 | 158 | 233 | 0 (0%) | 8 (100%) | 0.00004 |
| A/H | E10 | KNAP | 8 | 128 | 123 | 75 | 74 | 183 | 0 (0%) | 8 (100%) | 0.00002 |
| A/H | E3 | COL | 45 | 92 | 406 | 82 | 350 | 407 | 0 (0%) | 45 (100%) | 0.00005 |
| A/H | E3 | SAT | 45 | 464 | 1,521 | 366 | 959 | 2,001 | 0 (0%) | 45 (100%) | 0.00022 |
| A/H | E4 | ENT | 22 | 408 | 388 | 338 | 327 | 201 | 0 (0%) | 22 (100%) | 0.00005 |
| A/H | E6 | ENT | 10 | 650 | 650 | 496 | 525 | 229 | 0 (0%) | 10 (100%) | 0.00008 |
| A/H | E6 | SAT | 4 | 90 | 695 | 82 | 486 | 1,645 | 0 (0%) | 4 (100%) | 0.00012 |
| A/H | E7 | COL | 5 | 310 | 488 | 277 | 411 | 396 | 0 (0%) | 5 (100%) | 0.00006 |
| A/H | E7 | ENT | 5 | 1,073 | 1,044 | 893 | 895 | 271 | 0 (0%) | 5 (100%) | 0.00012 |
| A/H | E7 | SAT | 5 | 501 | 1,589 | 397 | 1,023 | 1,666 | 0 (0%) | 5 (100%) | 0.00022 |
| A/H | E9 | SAT | 12 | 108 | 855 | 96 | 572 | 5,773 | 0 (0%) | 12 (100%) | 0.00022 |
| B1/G | E1 | ENT | 46 | 702 | 698 | 662 | 689 | 2,276 | 0 (0%) | 46 (100%) | 0.00013 |
| B1/G | E2 | ENT | 28 | 236 | 293 | 136 | 206 | 419 | 0 (0%) | 28 (100%) | 0.00004 |
| B1/G | E3 | ENT | 18 | 444 | 559 | 422 | 516 | 1,819 | 0 (0%) | 18 (100%) | 0.00010 |
| B1/G | E4 | COL | 12 | 388 | 424 | 356 | 358 | 293 | 0 (0%) | 12 (100%) | 0.00005 |
| B1/G | E4 | SAT | 11 | 1,445 | 2,729 | 1,133 | 1,928 | 651 | 0 (0%) | 11 (100%) | 0.00032 |
| B1/G | E5 | COL | 12 | 606 | 842 | 454 | 690 | 379 | 0 (0%) | 12 (100%) | 0.00010 |
| B1/G | E5 | ENT | 5 | 420 | 792 | 246 | 776 | 1,822 | 0 (0%) | 5 (100%) | 0.00013 |
| B1/G | E5 | SAT | 6 | 2,423 | 2,515 | 1,654 | 1,710 | 1,544 | 0 (0%) | 6 (100%) | 0.00031 |
| B1/G | E6 | KNAP | 4 | 854 | 843 | 522 | 519 | 344 | 0 (0%) | 4 (100%) | 0.00010 |
| B4/C4 | E3 | ENT | 60 | 367 | 377 | 202 | 238 | 359 | 0 (0%) | 60 (100%) | 0.00005 |
| B4/C4 | E4 | ENT | 12 | 88 | 98 | 82 | 95 | 142 | 0 (0%) | 12 (100%) | 0.00001 |
| B4/C4 | E5 | ENT | 36 | 106 | 123 | 80 | 99 | 163 | 0 (0%) | 36 (100%) | 0.00002 |
| B4/C4 | E6 | COL | 10 | 862 | 917 | 714 | 756 | 314 | 0 (0%) | 10 (100%) | 0.00011 |
| B4/C4 | E6 | SAT | 4 | 860 | 810 | 639 | 608 | 364 | 0 (0%) | 4 (100%) | 0.00010 |
| C | E4 | COL | 24 | 348 | 593 | 254 | 398 | 984 | 0 (0%) | 24 (100%) | 0.00009 |
| C | E4 | SAT | 32 | 802 | 1,497 | 582 | 1,025 | 1,635 | 0 (0%) | 32 (100%) | 0.00021 |
| D/F | E1 | SAT | 33 | 479 | 1,253 | 355 | 813 | 2,022 | 0 (0%) | 33 (100%) | 0.00019 |
| D/F | E10 | SAT | 12 | 1,783 | 1,797 | 1,072 | 1,031 | 813 | 0 (0%) | 12 (100%) | 0.00022 |
| D/F | E11 | COL | 18 | 88 | 309 | 69 | 254 | 258 | 0 (0%) | 18 (100%) | 0.00004 |
| D/F | E11 | SAT | 9 | 1,704 | 2,665 | 1,093 | 1,836 | 1,849 | 0 (0%) | 9 (100%) | 0.00034 |
| D/F | E2 | SAT | 8 | 2,591 | 2,485 | 1,580 | 1,692 | 1,375 | 0 (0%) | 8 (100%) | 0.00031 |
| D/F | E3 | SAT | 10 | 160 | 2,070 | 161 | 1,473 | 2,147 | 0 (0%) | 10 (100%) | 0.00028 |
| D/F | E4 | SAT | 8 | 2,114 | 2,481 | 1,308 | 1,590 | 1,177 | 0 (0%) | 8 (100%) | 0.00030 |
| D/F | E5 | SAT | 4 | 1,184 | 1,415 | 804 | 979 | 1,340 | 0 (0%) | 4 (100%) | 0.00019 |
| D/F | E6 | COL | 4 | 1,532 | 1,784 | 716 | 885 | 560 | 0 (0%) | 4 (100%) | 0.00021 |
| D/F | E6 | SAT | 7 | 1,572 | 1,590 | 987 | 895 | 1,102 | 0 (0%) | 7 (100%) | 0.00020 |
| D/F | E7 | COL | 4 | 1,494 | 1,290 | 888 | 807 | 609 | 0 (0%) | 4 (100%) | 0.00015 |
| D/F | E7 | SAT | 6 | 1,824 | 2,803 | 1,107 | 1,823 | 1,561 | 0 (0%) | 6 (100%) | 0.00035 |
| D/F | E7 | TSP | 4 | 1,082 | 1,505 | 476 | 629 | 564 | 0 (0%) | 4 (100%) | 0.00018 |
| D/F | E8 | SAT | 1 | 5,442 | 5,442 | 3,505 | 3,505 | 1,115 | 0 (0%) | 1 (100%) | 0.00064 |
| D/F | E9 | KNAP | 9 | 1,032 | 1,248 | 666 | 805 | 293 | 0 (0%) | 9 (100%) | 0.00015 |
| E | E1 | SAT | 96 | 1,094 | 1,233 | 1,092 | 1,223 | 1,182 | 0 (0%) | 96 (100%) | 0.00016 |
| E | E2 | SAT | 24 | 1,342 | 1,691 | 1,320 | 1,555 | 2,115 | 0 (0%) | 24 (100%) | 0.00023 |
| E | E3 | COL | 28 | 349 | 734 | 256 | 573 | 381 | 0 (0%) | 28 (100%) | 0.00009 |
| E | E3 | SAT | 28 | 363 | 1,028 | 341 | 1,016 | 878 | 0 (0%) | 28 (100%) | 0.00013 |
| E | E4 | SAT | 36 | 90 | 885 | 78 | 833 | 1,926 | 0 (0%) | 36 (100%) | 0.00014 |
| E | E5 | SAT | 4 | 1,925 | 1,896 | 1,760 | 1,746 | 681 | 0 (0%) | 4 (100%) | 0.00023 |
| E | E6 | SAT | 1 | 1,234 | 1,234 | 1,089 | 1,089 | 351 | 0 (0%) | 1 (100%) | 0.00015 |
| I | E1 | COL | 4 | 952 | 836 | 683 | 648 | 1,127 | 0 (0%) | 4 (100%) | 0.00012 |
| I | E2 | COL | 3 | 1,396 | 1,431 | 724 | 937 | 1,359 | 0 (0%) | 3 (100%) | 0.00019 |
| I | E3 | COL | 5 | 2,065 | 2,311 | 1,991 | 2,018 | 1,834 | 0 (0%) | 5 (100%) | 0.00030 |
| I | E4 | COL | 20 | 1,130 | 1,362 | 924 | 1,093 | 1,290 | 0 (0%) | 20 (100%) | 0.00018 |
| I | E5 | COL | 16 | 1,211 | 1,328 | 1,019 | 1,106 | 939 | 0 (0%) | 16 (100%) | 0.00017 |
| I | E7 | SAT | 6 | 822 | 821 | 514 | 529 | 960 | 0 (0%) | 6 (100%) | 0.00011 |
| I | E8 | ENT | 12 | 178 | 200 | 133 | 154 | 158 | 0 (0%) | 12 (100%) | 0.00003 |
| **All** | | | **909** | **467** | **990** | **366** | **772** | | **0** | **909** | **0.00014** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 9, max 390; 88 responses (10%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `witness_missing` | 28 |
| `assignment_as_pairs` | 21 |
| `assignment_as_object` | 18 |
| `witness_key_colouring` | 13 |
| `witness_key_assignment` | 7 |
| `latex_unwrapped` | 6 |
| `witness_partial` | 1 |
| `witness_malformed` | 1 |
| `terse_fact` | 1 |
| `witness_clash` | 1 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `B4C4-E3-589b1360d4-m8-m8·incl·early·far` | declared_impossible | CONTRADICTORY |
| `B4C4-E3-0cbedaf8fa-m16-m16·incl·late·near` | declared_impossible | CONTRADICTORY |
| `DF-E10-847cafef45-j=4_LEARN` | declared_impossible | unknown |
| `DF-E11-51374502cc-SAT-CTRL_CNF_k=7` | declared_impossible | unknown |
| `DF-E1-614fd9e646-size_n=26_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-5afb615b65-size_n=30_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-c50af32d35-size_n=36_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-c50af32d35-size_n=36_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-cfdd9c98e6-size_n=50_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-015ef7c07f-size_n=60_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-015ef7c07f-size_n=60_SAT` | declared_impossible | UNKNOWN |
| `DF-E1-dc225a1f9a-size_n=72_UNSAT` | declared_impossible | UNKNOWN |
| `DF-E1-4124493e02-density_α=5.2` | declared_impossible | UNKNOWN |
| `DF-E2-a96cbecd0f-n=15_W-high_F-low` | declared_impossible | UNKNOWN |
| `DF-E2-6fafca3f1b-n=15_W-high_F-high` | declared_impossible | UNKNOWN |
| `DF-E2-4bdd6bc8c4-n=22_W-low_F-low` | declared_impossible | UNKNOWN |
| `DF-E2-89a41bb8d6-n=22_W-high_F-low` | declared_impossible | UNKNOWN |
| `DF-E3-f45ccc9cba-n=24_k*=2_high` | declared_impossible | UNKNOWN |
| `DF-E3-d5b3b80a82-n=36_k*=2_high` | declared_impossible | UNKNOWN |
| `DF-E3-d5b3b80a82-n=36_k*=2_low` | declared_impossible | UNKNOWN |
| `DF-E3-ec54deeba5-n=36_k*=3_high` | declared_impossible | UNKNOWN |
| `DF-E3-60733ef1d5-n=36_k*=4_low` | declared_impossible | UNKNOWN |
| `DF-E4-017a06662d-SAT_d4_t2_CONTROL` | declared_impossible | unknown |
| `DF-E5-4ef168bb14-L-easy_SAT` | declared_impossible | unknown |
| `DF-E7-b0562a1265-SAT_S0` | declared_impossible | unknown |

