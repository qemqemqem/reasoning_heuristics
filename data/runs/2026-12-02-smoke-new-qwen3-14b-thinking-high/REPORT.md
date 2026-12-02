# Run 2026-12-02-smoke-new-qwen3-14b-thinking-high

Descriptive summary, written by `python -m reasoning_heuristics.evals.score`. No mixture fits and no claims about which heuristic a model uses.

- **Model:** requested `qwen/qwen3-14b`; returned `qwen/qwen3-14b`.
- **Provider:** routing `{'order': ['deepinfra/fp8/flex'], 'allow_fallbacks': False, 'require_parameters': True, 'quantizations': ['fp8']}`; served {'DeepInfra': 909}.
- **Condition:** `thinking-high`; max_tokens 32768; reasoning `{'effort': 'high'}`; sampling `{'temperature': 0.6, 'top_p': 0.95, 'top_k': 20}`; no system prompt.
- **Items:** 909 (data/items/smoke/AH_E10_smoke_s1.jsonl.gz, data/items/smoke/AH_E3_smoke_s1.jsonl.gz, data/items/smoke/AH_E4_smoke_s1.jsonl.gz, data/items/smoke/AH_E6_smoke_s1.jsonl.gz, data/items/smoke/AH_E7_smoke_s1.jsonl.gz, data/items/smoke/AH_E9_smoke_s1.jsonl.gz, data/items/smoke/B1G_E1_smoke_s1.jsonl.gz, data/items/smoke/B1G_E2_smoke_s1.jsonl.gz, data/items/smoke/B1G_E3_smoke_s1.jsonl.gz, data/items/smoke/B1G_E4_smoke_s1.jsonl.gz, data/items/smoke/B1G_E5_smoke_s1.jsonl.gz, data/items/smoke/B1G_E6_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E3_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E4_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E5_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E6_smoke_s1.jsonl.gz, data/items/smoke/B4C4_E7_smoke_s1.jsonl.gz, data/items/smoke/C_E4_smoke_s1.jsonl.gz, data/items/smoke/C_E6_smoke_s1.jsonl.gz, data/items/smoke/DF_E10_smoke_s1.jsonl.gz, data/items/smoke/DF_E11_smoke_s1.jsonl.gz, data/items/smoke/DF_E1_smoke_s1.jsonl.gz, data/items/smoke/DF_E2_smoke_s1.jsonl.gz, data/items/smoke/DF_E3_smoke_s1.jsonl.gz, data/items/smoke/DF_E4_smoke_s1.jsonl.gz, data/items/smoke/DF_E5_smoke_s1.jsonl.gz, data/items/smoke/DF_E6_smoke_s1.jsonl.gz, data/items/smoke/DF_E7_smoke_s1.jsonl.gz, data/items/smoke/DF_E8_smoke_s1.jsonl.gz, data/items/smoke/DF_E9_smoke_s1.jsonl.gz, data/items/smoke/E_E1_smoke_s1.jsonl.gz, data/items/smoke/E_E2_smoke_s1.jsonl.gz, data/items/smoke/E_E3_smoke_s1.jsonl.gz, data/items/smoke/E_E4_smoke_s1.jsonl.gz, data/items/smoke/E_E5_smoke_s1.jsonl.gz, data/items/smoke/E_E6_smoke_s1.jsonl.gz, data/items/smoke/I_E1_smoke_s1.jsonl.gz, data/items/smoke/I_E2_smoke_s1.jsonl.gz, data/items/smoke/I_E3_smoke_s1.jsonl.gz, data/items/smoke/I_E4_smoke_s1.jsonl.gz, data/items/smoke/I_E5_smoke_s1.jsonl.gz, data/items/smoke/I_E7_smoke_s1.jsonl.gz, data/items/smoke/I_E8_smoke_s1.jsonl.gz); skipped {'excluded_eval': 0, 'unsupported': 88, 'not_included': 0}.
- **Status:** complete; 909 responses, 0 failed calls, 0 from cache.
- **Spend:** $2.1095 API-reported over 3 invocation(s) (last cap $2.40; dry-run estimate $1.86, worst case $5.82).
- **Code:** git `7ebd89b3ebb2155edd6de4b4313069b987ea68d2`; scorer `scorer-1.14.0` at `d6596e4f70b339d7bc8cc4eaf640385aa5ceb43a`.

## Response categories

Correct is among `ok` responses only; the other categories are never counted as right or wrong (DESIGN §5 rule 5).

| Vertical | Eval | Responses | ok | parse_fail | truncated | Correct of ok |
|---|---|---|---|---|---|---|
| A/H | E10 | 16 | 16 | 0 | 0 | 16/16 (100%) |
| A/H | E3 | 90 | 83 | 0 | 7 | 62/83 (75%) |
| A/H | E4 | 22 | 22 | 0 | 0 | 22/22 (100%) |
| A/H | E6 | 14 | 14 | 0 | 0 | 13/14 (93%) |
| A/H | E7 | 15 | 15 | 0 | 0 | 15/15 (100%) |
| A/H | E9 | 12 | 12 | 0 | 0 | 6/12 (50%) |
| B1/G | E1 | 46 | 46 | 0 | 0 | 32/46 (70%) |
| B1/G | E2 | 28 | 28 | 0 | 0 | 27/28 (96%) |
| B1/G | E3 | 18 | 18 | 0 | 0 | 17/18 (94%) |
| B1/G | E4 | 23 | 23 | 0 | 0 | 17/23 (74%) |
| B1/G | E5 | 23 | 23 | 0 | 0 | 21/23 (91%) |
| B1/G | E6 | 4 | 4 | 0 | 0 | 2/4 (50%) |
| B4/C4 | E3 | 60 | 60 | 0 | 0 | 60/60 (100%) |
| B4/C4 | E4 | 12 | 12 | 0 | 0 | 12/12 (100%) |
| B4/C4 | E5 | 36 | 36 | 0 | 0 | 36/36 (100%) |
| B4/C4 | E6 | 14 | 14 | 0 | 0 | 13/14 (93%) |
| C | E4 | 56 | 47 | 0 | 9 | 7/47 (15%) |
| D/F | E1 | 33 | 27 | 0 | 6 | 13/27 (48%) |
| D/F | E10 | 12 | 11 | 0 | 1 | 9/11 (82%) |
| D/F | E11 | 27 | 26 | 0 | 1 | 20/26 (77%) |
| D/F | E2 | 8 | 7 | 0 | 1 | 2/7 (29%) |
| D/F | E3 | 10 | 6 | 0 | 4 | 0/6 (0%) |
| D/F | E4 | 8 | 8 | 0 | 0 | 5/8 (62%) |
| D/F | E5 | 4 | 4 | 0 | 0 | 2/4 (50%) |
| D/F | E6 | 11 | 11 | 0 | 0 | 9/11 (82%) |
| D/F | E7 | 14 | 14 | 0 | 0 | 1/14 (7%) |
| D/F | E8 | 1 | 1 | 0 | 0 | 0/1 (0%) |
| D/F | E9 | 9 | 9 | 0 | 0 | 1/9 (11%) |
| E | E1 | 96 | 78 | 0 | 18 | 65/78 (83%) |
| E | E2 | 24 | 21 | 0 | 3 | 10/21 (48%) |
| E | E3 | 56 | 46 | 0 | 10 | 43/46 (93%) |
| E | E4 | 36 | 22 | 0 | 14 | 6/22 (27%) |
| E | E5 | 4 | 2 | 0 | 2 | 2/2 (100%) |
| E | E6 | 1 | 1 | 0 | 0 | 1/1 (100%) |
| I | E1 | 4 | 4 | 0 | 0 | 3/4 (75%) |
| I | E2 | 3 | 2 | 0 | 1 | 2/2 (100%) |
| I | E3 | 5 | 4 | 1 | 0 | 3/4 (75%) |
| I | E4 | 20 | 20 | 0 | 0 | 13/20 (65%) |
| I | E5 | 16 | 16 | 0 | 0 | 14/16 (88%) |
| I | E7 | 6 | 6 | 0 | 0 | 5/6 (83%) |
| I | E8 | 12 | 12 | 0 | 0 | 12/12 (100%) |
| **All** | | **909** | **831** | **1** | **77** | **619/831 (74%)** |

## Tokens per response

API-reported. Completion tokens include reasoning tokens. Truncated responses count at the tokens they used.

| Vertical | Eval | Kind | n | Completion median | Completion mean | Reasoning median | Reasoning mean | Prompt mean | Truncated | Reasoning text returned | API $/item |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A/H | E10 | COL | 8 | 1,664 | 1,640 | 1,284 | 1,161 | 201 | 0 (0%) | 8 (100%) | 0.00033 |
| A/H | E10 | KNAP | 8 | 888 | 849 | 618 | 608 | 150 | 0 (0%) | 8 (100%) | 0.00018 |
| A/H | E3 | COL | 45 | 11,077 | 10,676 | 9,051 | 8,739 | 373 | 1 (2%) | 45 (100%) | 0.00209 |
| A/H | E3 | SAT | 45 | 21,592 | 21,234 | 14,017 | 13,152 | 2,344 | 6 (13%) | 45 (100%) | 0.00430 |
| A/H | E4 | ENT | 22 | 1,755 | 1,640 | 1,692 | 1,588 | 156 | 0 (0%) | 22 (100%) | 0.00033 |
| A/H | E6 | ENT | 10 | 1,920 | 2,085 | 1,704 | 1,883 | 184 | 0 (0%) | 10 (100%) | 0.00042 |
| A/H | E6 | SAT | 4 | 14,327 | 15,142 | 8,791 | 9,200 | 1,864 | 0 (0%) | 4 (100%) | 0.00309 |
| A/H | E7 | COL | 5 | 14,366 | 14,139 | 11,873 | 11,403 | 367 | 0 (0%) | 5 (100%) | 0.00275 |
| A/H | E7 | ENT | 5 | 4,673 | 4,573 | 4,509 | 4,365 | 226 | 0 (0%) | 5 (100%) | 0.00090 |
| A/H | E7 | SAT | 5 | 22,320 | 23,233 | 14,403 | 14,429 | 1,885 | 0 (0%) | 5 (100%) | 0.00464 |
| A/H | E9 | SAT | 12 | 4,886 | 10,005 | 3,976 | 6,642 | 6,742 | 0 (0%) | 12 (100%) | 0.00257 |
| B1/G | E1 | ENT | 46 | 2,783 | 3,611 | 2,834 | 3,616 | 2,389 | 0 (0%) | 46 (100%) | 0.00092 |
| B1/G | E2 | ENT | 28 | 604 | 1,773 | 622 | 1,706 | 381 | 0 (0%) | 28 (100%) | 0.00038 |
| B1/G | E3 | ENT | 18 | 1,655 | 2,984 | 1,549 | 2,968 | 1,864 | 0 (0%) | 18 (100%) | 0.00075 |
| B1/G | E4 | COL | 12 | 14,030 | 12,006 | 11,147 | 9,698 | 264 | 0 (0%) | 12 (100%) | 0.00233 |
| B1/G | E4 | SAT | 11 | 12,838 | 12,453 | 7,706 | 7,711 | 700 | 0 (0%) | 11 (100%) | 0.00246 |
| B1/G | E5 | COL | 12 | 6,972 | 8,386 | 5,782 | 6,915 | 355 | 0 (0%) | 12 (100%) | 0.00164 |
| B1/G | E5 | ENT | 5 | 1,626 | 2,859 | 1,673 | 2,866 | 1,867 | 0 (0%) | 5 (100%) | 0.00073 |
| B1/G | E5 | SAT | 6 | 11,906 | 13,251 | 7,806 | 8,298 | 1,756 | 0 (0%) | 6 (100%) | 0.00271 |
| B1/G | E6 | KNAP | 4 | 20,375 | 20,600 | 11,197 | 11,838 | 343 | 0 (0%) | 4 (100%) | 0.00399 |
| B4/C4 | E3 | ENT | 60 | 1,084 | 1,260 | 940 | 1,000 | 324 | 0 (0%) | 60 (100%) | 0.00027 |
| B4/C4 | E4 | ENT | 12 | 372 | 380 | 388 | 398 | 102 | 0 (0%) | 12 (100%) | 0.00008 |
| B4/C4 | E5 | ENT | 36 | 622 | 636 | 635 | 670 | 120 | 0 (0%) | 36 (100%) | 0.00013 |
| B4/C4 | E6 | COL | 10 | 4,956 | 5,731 | 4,674 | 5,304 | 269 | 0 (0%) | 10 (100%) | 0.00113 |
| B4/C4 | E6 | SAT | 4 | 4,091 | 4,120 | 3,632 | 3,630 | 322 | 0 (0%) | 4 (100%) | 0.00082 |
| C | E4 | COL | 24 | 13,672 | 13,541 | 8,634 | 8,466 | 1,225 | 0 (0%) | 24 (100%) | 0.00272 |
| C | E4 | SAT | 32 | 27,295 | 24,972 | 16,502 | 15,910 | 2,048 | 9 (28%) | 32 (100%) | 0.00499 |
| D/F | E1 | SAT | 33 | 25,919 | 24,540 | 16,553 | 15,823 | 2,394 | 6 (18%) | 33 (100%) | 0.00494 |
| D/F | E10 | SAT | 12 | 16,203 | 15,378 | 10,608 | 9,970 | 826 | 1 (8%) | 12 (100%) | 0.00303 |
| D/F | E11 | COL | 18 | 1,155 | 5,821 | 1,092 | 4,839 | 217 | 0 (0%) | 18 (100%) | 0.00114 |
| D/F | E11 | SAT | 9 | 22,556 | 22,044 | 14,035 | 14,112 | 2,184 | 1 (11%) | 9 (100%) | 0.00444 |
| D/F | E2 | SAT | 8 | 24,078 | 24,737 | 14,898 | 14,957 | 1,521 | 1 (12%) | 8 (100%) | 0.00490 |
| D/F | E3 | SAT | 10 | 27,990 | 27,322 | 17,608 | 17,557 | 2,543 | 4 (40%) | 10 (100%) | 0.00549 |
| D/F | E4 | SAT | 8 | 14,682 | 15,221 | 9,839 | 9,631 | 1,301 | 0 (0%) | 8 (100%) | 0.00305 |
| D/F | E5 | SAT | 4 | 16,718 | 16,890 | 11,874 | 11,498 | 1,500 | 0 (0%) | 4 (100%) | 0.00339 |
| D/F | E6 | COL | 4 | 8,892 | 9,386 | 5,555 | 5,727 | 596 | 0 (0%) | 4 (100%) | 0.00186 |
| D/F | E6 | SAT | 7 | 3,516 | 3,866 | 1,872 | 2,010 | 1,175 | 0 (0%) | 7 (100%) | 0.00086 |
| D/F | E7 | COL | 4 | 13,167 | 12,041 | 8,513 | 7,835 | 648 | 0 (0%) | 4 (100%) | 0.00237 |
| D/F | E7 | SAT | 6 | 21,636 | 21,700 | 11,587 | 12,082 | 1,746 | 0 (0%) | 6 (100%) | 0.00433 |
| D/F | E7 | TSP | 4 | 11,696 | 12,070 | 6,662 | 6,808 | 603 | 0 (0%) | 4 (100%) | 0.00238 |
| D/F | E8 | SAT | 1 | 15,544 | 15,544 | 10,102 | 10,102 | 1,185 | 0 (0%) | 1 (100%) | 0.00310 |
| D/F | E9 | KNAP | 9 | 21,840 | 21,541 | 12,523 | 12,233 | 289 | 0 (0%) | 9 (100%) | 0.00416 |
| E | E1 | SAT | 96 | 15,296 | 16,464 | 13,581 | 14,661 | 1,260 | 18 (19%) | 96 (100%) | 0.00328 |
| E | E2 | SAT | 24 | 16,162 | 19,491 | 14,800 | 17,323 | 2,364 | 3 (12%) | 24 (100%) | 0.00397 |
| E | E3 | COL | 28 | 6,403 | 7,165 | 5,114 | 5,603 | 378 | 1 (4%) | 28 (100%) | 0.00141 |
| E | E3 | SAT | 28 | 15,256 | 17,757 | 14,088 | 15,947 | 904 | 9 (32%) | 28 (100%) | 0.00350 |
| E | E4 | SAT | 36 | 24,638 | 25,676 | 22,820 | 22,862 | 2,093 | 14 (39%) | 36 (100%) | 0.00513 |
| E | E5 | SAT | 4 | 20,710 | 19,382 | 18,274 | 17,483 | 680 | 2 (50%) | 4 (100%) | 0.00379 |
| E | E6 | SAT | 1 | 4,292 | 4,292 | 3,936 | 3,936 | 309 | 0 (0%) | 1 (100%) | 0.00085 |
| I | E1 | COL | 4 | 7,484 | 7,250 | 5,567 | 5,667 | 1,174 | 0 (0%) | 4 (100%) | 0.00150 |
| I | E2 | COL | 3 | 9,419 | 16,262 | 6,598 | 11,012 | 1,450 | 1 (33%) | 3 (100%) | 0.00326 |
| I | E3 | COL | 5 | 9,563 | 13,936 | 6,394 | 9,959 | 1,928 | 0 (0%) | 5 (100%) | 0.00286 |
| I | E4 | COL | 20 | 8,452 | 10,285 | 6,842 | 8,038 | 1,351 | 0 (0%) | 20 (100%) | 0.00210 |
| I | E5 | COL | 16 | 7,380 | 7,680 | 5,746 | 5,686 | 965 | 0 (0%) | 16 (100%) | 0.00157 |
| I | E7 | SAT | 6 | 9,302 | 10,867 | 6,024 | 7,017 | 1,190 | 0 (0%) | 6 (100%) | 0.00220 |
| I | E8 | ENT | 12 | 838 | 872 | 752 | 831 | 115 | 0 (0%) | 12 (100%) | 0.00018 |
| **All** | | | **909** | **9,615** | **11,875** | **7,385** | **8,963** | | **77** | **909** | **0.00240** |

## Visible text before the answer

`pre_answer_tokens` (proxy tokens of visible content before the final answer block): median 0, mean 84, max 1,814; 126 responses (14%) have more than 20. In the direct condition these are responses that worked in the visible output and may need flagging or exclusion.

## Parse flags

| Flag | Responses |
|---|---|
| `no_answer_marker` | 42 |
| `latex_unwrapped` | 33 |
| `assignment_as_object` | 25 |
| `assignment_as_pairs` | 25 |
| `witness_missing` | 18 |
| `witness_key_colouring` | 11 |
| `witness_key_assignment` | 7 |
| `witness_malformed` | 4 |
| `no_answer_label` | 3 |
| `answer_after_lead_in` | 3 |
| `witness_partial` | 2 |
| `answer_repeated` | 2 |
| `angle_brackets` | 2 |
| `positional_values` | 1 |
| `label_variant` | 1 |
| `trailing_remark` | 1 |
| `fenced_answer_no_marker` | 1 |

## Responses that are not ok (first 25, for checking the scorer)

| Item | Category | Detail |
|---|---|---|
| `I-E3-22cfbdd6a7-C-HINT` | parse_fail | no atoms: '1 5 9 11 13 17 20 24 25 29 31 36' |

## Truncation by cell (censored, SCOPE §6 rule 2)

| Eval | Cell | Truncated |
|---|---|---|
| E1 | C/d=1/hub→v/neutral | 1 |
| E1 | C/d=1/v→hub/toward | 1 |
| E1 | S/hard/d=3/late/effective | 1 |
| E1 | S/hard/d=3/late/null | 1 |
| E1 | S/hard/d=4/late/effective | 1 |
| E1 | S/hard/d=4/late/null | 1 |
| E1 | S/hard/d=6/late/null | 1 |
| E1 | S/soft/d=1/late/effective | 1 |
| E1 | S/soft/d=2/early/base+growth | 1 |
| E1 | S/soft/d=2/early/effective | 1 |
| E1 | S/soft/d=2/early/effective+growth | 1 |
| E1 | S/soft/d=2/early/null+growth | 1 |
| E1 | S/soft/d=2/late/effective | 1 |
| E1 | S/soft/d=3/late/base | 1 |
| E1 | S/soft/d=3/late/null | 1 |
| E1 | S/soft/d=4/early/base | 1 |
| E1 | S/soft/d=6/early/effective | 1 |
| E1 | S/soft/d=6/late/base | 1 |
| E1 | density/α=3.5 | 1 |
| E1 | size/n=36/SAT | 1 |
| E1 | size/n=42/UNSAT | 1 |
| E1 | size/n=50/UNSAT | 1 |
| E1 | size/n=60/UNSAT | 1 |
| E1 | size/n=72/SAT | 1 |
| E10 | j=6/UNSAT | 1 |
| E11 | SAT-CTRL/CNF/k=5 | 1 |
| E2 | A=2+2-/B=pro-F/D=F/O=v-first | 1 |
| E2 | A=2+2-/B=pro-F/D=T/O=sat-first | 1 |
| E2 | A=2+2-/B=pro-T/D=F/O=sat-first | 1 |
| E2 | C-DIMACS | 1 |
| E2 | n=22/W-low/F-high | 1 |
| E3 | COL/m=13/unanch/S | 1 |
| E3 | COL/n=40/d=4.3 | 1 |
| E3 | SAT/m=11/unanch/S | 1 |
| E3 | SAT/m=13/unanch/S | 1 |
| E3 | SAT/m=15/anch/S | 1 |
| E3 | SAT/m=15/unanch/S | 1 |
| E3 | SAT/m=15/unanch/U | 1 |
| E3 | SAT/m=3/anch/S | 1 |
| E3 | SAT/m=5/unanch/S | 1 |
| E3 | SAT/m=7/unanch/S | 1 |
| E3 | SAT/m=9/anch/S | 1 |
| E3 | SAT/n=15/a=5.2 | 1 |
| E3 | SAT/n=30/a=5.2 | 1 |
| E3 | SAT/n=30/a=6.0 | 1 |
| E3 | SAT/n=40/a=3.0 | 1 |
| E3 | SAT/n=40/a=3.4 | 1 |
| E3 | SAT/n=40/a=3.8 | 1 |
| E3 | n=36/k*=2/low | 1 |
| E3 | n=36/k*=3/high | 1 |
| E3 | n=36/k*=3/low | 1 |
| E3 | n=36/k*=4/high | 1 |
| E4 | SAT/n40/a2.0/UC-FAILS | 1 |
| E4 | SAT/n40/a2.0/UC-OK | 1 |
| E4 | SAT/n40/a2.8/UC-FAILS | 1 |
| E4 | SAT/n40/a3.1/UC-OK | 1 |
| E4 | SAT/n40/a3.4/UC-FAILS | 1 |
| E4 | SAT/n40/a3.4/UC-OK | 1 |
| E4 | SAT/n40/a3.7/UC-OK | 1 |
| E4 | SAT/n40/a4.0/UC-FAILS | 1 |
| E4 | SAT/n40/a4.0/UC-OK | 1 |
| E4 | n36/a3.5 | 1 |
| E4 | n36/a4.4/SAT | 1 |
| E4 | n36/a4.7/SAT | 1 |
| E4 | n36/a5.0/SAT | 1 |
| E4 | n36/a5.0/UNSAT | 1 |
| E4 | n48/a3.0 | 1 |
| E4 | n48/a3.5 | 1 |
| E4 | n48/a3.8 | 1 |
| E4 | n48/a4.2/SAT | 1 |
| E4 | n48/a4.2/UNSAT | 1 |
| E4 | n48/a4.4/SAT | 1 |
| E4 | n48/a4.4/UNSAT | 1 |
| E4 | n48/a4.7/SAT | 1 |
| E4 | n48/a5.0/SAT | 1 |
| E5 | LIFT/F+G | 1 |
| E5 | LIFT/F~ | 1 |

