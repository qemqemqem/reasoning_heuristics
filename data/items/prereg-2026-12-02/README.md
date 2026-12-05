# Fresh item sets of the 2026-12-02 pre-registered rerun

The items the rerun in [docs/preregistration/2026-12-02-rerun.md](../../../docs/preregistration/2026-12-02-rerun.md) runs. Until the rerun, no model had answered any of them. The rerun answered them on 2026-12-03: gpt-oss-20b and gpt-oss-120b at low effort (the confirmatory runs) and Qwen3-14B with thinking (the replication), two samples each (`data/runs/2026-12-03-prereg-*`; results in `analysis/out/prereg_2026_12_02/confirmatory.md` and `replication.md`). They are frozen: `MANIFEST.json` records every file's SHA-256, each source set's generation command and the SHA-256 of the generator's whole output, and the freshness check; `ITEMS.tsv` lists every item id with its cell, content hash, prompt hash, base hash and base seed.

- **Built by** `python scripts/prereg/build_items.py build --scratch DIR` (on compy), at tier dev with seed 20261202. No committed set or model run had used that seed: every earlier set is seed 1. The test split (seeds from 10⁶) stays reserved for the main study (SCOPE §2, §5; the pc20 and pc40 READMEs).
- **Each file is a subset** of one generator run: the design cells the pre-registration names, in generator order. The full sets passed every validator; the subsets are not re-validated as collections, because a subset can leave out a lineage's root (C E1's c1, A/H E5's T framing).
- **Fresh:** the build checked every item against every committed set (smoke, dev, pc20, pc40: shared base hash, or the stated problem identical or isomorphic, by the validators' leakage check) and against every content hash and prompt hash in every committed run's `raw.jsonl.gz`. Nothing matched.
- **Check:** `python scripts/prereg/build_items.py verify` (also `tests/test_prereg_items.py`) recomputes the hashes against the manifest; `python scripts/prereg/build_items.py check --scratch DIR` regenerates everything and compares.

| File | Eval and cells | Items | Runs |
|---|---|---|---|
| `C_E2-COL_dev_s20261202.jsonl.gz` | C E2 colouring, all 15 cells, 20 per cell | 300 | all four |
| `C_E2-KNAP_dev_s20261202.jsonl.gz` | C E2 knapsack, all 15 cells, 40 per cell | 600 | gpt-oss only |
| `C_E1-COL_dev_s20261202.jsonl.gz` | C E1 colouring, copies c2, c3, c4 of 80 bases | 240 | all four |
| `I_E6-L_dev_s20261202.jsonl.gz` | I E6, L-XORD and L-XORD-OUT of 80 bases | 160 | all four |
| `AH_E5-ENT_dev_s20261202.jsonl.gz` | A/H E5 entailment, framings I and I+R of 80 bases | 160 | all four |
| `C_E5-COL_dev_s20261202.jsonl.gz` | C E5 3-colouring, STUCK/vA/eA and CONTROL/vA/eA of 80 sets, and their fewest-colours twins | 320 | all four |
| `plumbing/C_E5-FEWEST-plumbing_smoke_s20261202.jsonl.gz` | two fewest-colours twins at tier smoke, for the plumbing pass | 2 | plumbing pass |

The plumbing pass also runs I E6's committed smoke set, `data/items/smoke/I_E6_smoke_s1.jsonl.gz` (3 items).

**How CI treats these files.** CI regenerates only the committed smoke and dev sets of seed 1 (`reproduce-items`) and rebuilds the review summary from them (`reproduce-summary`); both jobs fail on a changed or new file under `data/items` that `review` writes, and `review` never writes here, so these files neither change nor fail those jobs. `pytest` runs `tests/test_prereg_items.py`, which fails if any file here stops matching `MANIFEST.json`, and `analysis/member_class_check.py` reads them with every other committed set (they list no member without a row in `docs/heuristic_member_classes.csv`). The runner reads them as it reads any item file: `python -m reasoning_heuristics.evals.run --items <files>` (`evals/manifest.py`, `item_files`), and each run's manifest records their SHA-256.
