# Stage 1 item sets: summary

Built by `python -m reasoning_heuristics.review` (user seed 1). Smoke = 1 item per design cell;
dev = 5 per cell unless stated. Smoke, dev and test bases come from disjoint seed ranges
(smoke [0, 1e5), dev [1e5, 1e6), test [1e6, 2e6)). A one-item-per-cell test batch is generated
only to check dev-vs-test leakage; it is not committed.

| Eval | Smoke items | Dev items | Dev bases (attempts) | Cells covered (dev) | Items per cell (dev) | Smoke pass | Dev pass | Leakage |
|---|---|---|---|---|---|---|---|---|
| A/H E1 | 14 | 70 | 35 (35) | 14/14 | 5–5 | 100% | 100% | none |
| A/H E2 | 24 | 120 | 25 (37) | 24/24 | 5–5 | 100% | 100% | none |
| A/H E3 | 90 | 450 | 450 (450) | 90/90 | 5–5 | 100% | 100% | none |
| A/H E4 | 22 | 110 | 15 (1591) | 22/22 | 5–5 | 100% | 100% | none |
| A/H E5 | 17 | 85 | 20 (20) | 17/17 | 5–5 | 100% | 100% | none |
| A/H E6 | 14 | 70 | 35 (192) | 14/14 | 5–5 | 100% | 100% | none |
| A/H E7 | 15 | 75 | 30 (30) | 15/15 | 5–5 | 100% | 100% | none |
| A/H E8 | 12 | 60 | 5 (9) | 12/12 | 5–5 | 100% | 100% | none |
| A/H E9 | 12 | 60 | 10 (15) | 12/12 | 5–5 | 100% | 100% | none |
| A/H E10 | 16 | 80 | 10 (10) | 16/16 | 5–5 | 100% | 100% | none |
| C E1 | 12 | 60 | 10 (2451) | 12/12 | 5–5 | 100% | 100% | none |
| C E2 | 40 | 200 | 40 (1283) | 40/40 | 5–5 | 100% | 100% | none |
| C E3 | 54 | 270 | 30 (79) | 54/54 | 5–5 | 100% | 100% | none |
| C E4 | 56 | 280 | 140 (140) | 56/56 | 5–5 | 100% | 100% | none |
| C E5 | 17 | 85 | 25 (141) | 17/17 | 5–5 | 100% | 100% | none |
| C E6 | 45 | 225 | 45 (45) | 45/45 | 5–5 | 100% | 100% | none |
| C E7 | 12 | 60 | 10 (31) | 12/12 | 5–5 | 100% | 100% | none |
| B4/C4 E1 | 28 | 140 | 5 (6) | 28/28 | 5–5 | 100% | 100% | none |
| B4/C4 E2 | 48 | 240 | 5 (5) | 48/48 | 5–5 | 100% | 100% | none |
| B4/C4 E3 | 60 | 300 | 5 (5) | 60/60 | 5–5 | 100% | 100% | none |
| B4/C4 E4 | 12 | 60 | 5 (5) | 12/12 | 5–5 | 100% | 100% | none |
| B4/C4 E5 | 36 | 180 | 5 (5) | 36/36 | 5–5 | 100% | 100% | none |
| B4/C4 E6 | 14 | 70 | 15 (61) | 14/14 | 5–5 | 100% | 100% | none |
| B4/C4 E7 | 11 | 55 | 10 (10) | 11/11 | 5–5 | 100% | 100% | none |
| B1/G E1 | 46 | 230 | 115 (115) | 46/46 | 5–5 | 100% | 100% | none |
| B1/G E2 | 28 | 140 | 65 (65) | 28/28 | 5–5 | 100% | 100% | none |
| B1/G E3 | 18 | 90 | 20 (20) | 18/18 | 5–5 | 100% | 100% | none |
| B1/G E4 | 23 | 115 | 20 (23) | 23/23 | 5–5 | 100% | 100% | none |
| B1/G E5 | 23 | 115 | 20 (21) | 23/23 | 5–5 | 100% | 100% | none |
| B1/G E6 | 4 | 20 | 10 (83) | 4/4 | 5–5 | 100% | 100% | none |
| D/F E1 | 33 | 165 | 100 (105) | 33/33 | 5–5 | 100% | 100% | none |
| D/F E2 | 8 | 40 | 40 (276) | 8/8 | 5–5 | 100% | 100% | none |
| D/F E3 | 10 | 50 | 25 (150) | 10/10 | 5–5 | 100% | 100% | none |
| D/F E4 | 8 | 40 | 20 (117) | 8/8 | 5–5 | 100% | 100% | none |
| D/F E5 | 4 | 20 | 10 (17) | 4/4 | 5–5 | 100% | 100% | none |
| D/F E6 | 11 | 55 | 25 (55) | 11/11 | 5–5 | 100% | 100% | none |
| D/F E7 | 14 | 70 | 15 (281) | 14/14 | 5–5 | 100% | 100% | none |
| D/F E8 | 31 | 155 | 5 (25) | 31/31 | 5–5 | 100% | 100% | none |
| D/F E9 | 9 | 45 | 15 (2887) | 9/9 | 5–5 | 100% | 100% | none |
| D/F E10 | 12 | 60 | 5 (6) | 12/12 | 5–5 | 100% | 100% | none |
| D/F E11 | 27 | 135 | 30 (64) | 27/27 | 5–5 | 100% | 100% | none |
| E E1 | 96 | 480 | 120 (378) | 96/96 | 5–5 | 100% | 100% | none |
| E E2 | 24 | 120 | 5 (51) | 24/24 | 5–5 | 100% | 100% | none |
| E E3 | 56 | 280 | 140 (140) | 56/56 | 5–5 | 100% | 100% | none |
| E E4 | 36 | 180 | 120 (383) | 36/36 | 5–5 | 100% | 100% | none |
| E E5 | 4 | 20 | 15 (434) | 4/4 | 5–5 | 100% | 100% | none |
| E E6 | 3 | 15 | 5 (15) | 3/3 | 5–5 | 100% | 100% | none |
| I E1 | 4 | 20 | 5 (258) | 4/4 | 5–5 | 100% | 100% | none |
| I E2 | 3 | 15 | 5 (258) | 3/3 | 5–5 | 100% | 100% | none |
| I E3 | 5 | 25 | 5 (258) | 5/5 | 5–5 | 100% | 100% | none |
| I E4 | 20 | 100 | 20 (305) | 20/20 | 5–5 | 100% | 100% | none |
| I E5 | 16 | 80 | 15 (23) | 16/16 | 5–5 | 100% | 100% | none |
| I E6 | 3 | 15 | 5 (258) | 3/3 | 5–5 | 100% | 100% | none |
| I E7 | 6 | 30 | 10 (395) | 6/6 | 5–5 | 100% | 100% | none |
| I E8 | 12 | 60 | 5 (5) | 12/12 | 5–5 | 100% | 100% | none |

**Totals:** 1278 smoke items and 6390 dev items across 55 evals.

## Items that failed validation

None. Every smoke and dev item passed every validator, and no dev instance leaks into the test batch.

## Known lineage gaps (reported, not failed)

The lineage check (`validate/checks.py`) enforces: **source-resolves**: a variant's source_hash is the content hash of an item in the same collection; **root-is-base**: an item with no source is its own base: content_hash == base_hash; **source-same-base**: a variant shares the base_hash of the item it was made from; **base-provenance**: every item of one base carries the base's seed, split and tier.
The (generator, rule) pairs below are listed in `KNOWN_LINEAGE_GAPS`: they are reported here instead of
failing validation until their generators are fixed. Any other lineage violation fails.

None.

## Hash collisions across sets

None: no 16-hex content or presentation hash is shared by two different contents or prompts across every smoke, dev and test set built here.

## Validators

Item checks: schema, hashes, the seed's tier range, ground truth and the readouts behind the likelihood
tables (solution, completion and optimal-partition counts, optimal sets, the C E3 asked answer)
recomputed by `validate/independent.py` (its own instance reading and stated-rule transforms,
CaDiCaL instead of the generators' MiniSat), consistent premises, every prediction recomputed from
(instance, member, params), and discrimination (two or more members differ on the item's scoring
channel, and its likelihood table is non-degenerate). Set checks: hash
collisions, lineage, and each generator's designed invariants (see the review packets). Leakage: every
test instance against every dev instance, by base hash and by isomorphism of the stated problem
(graphs, canonical CNF, premise structure, knapsack item multisets, TSP distance matrices), or by
lexicon partition for B4/C4.
