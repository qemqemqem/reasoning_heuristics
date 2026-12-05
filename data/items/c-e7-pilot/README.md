# C E7 pilot set (dev split)

The item set for the first model runs on C E7, solver-order answer lines ([docs/verticals/C_constructive.md](../../../docs/verticals/C_constructive.md), E7; generator `src/reasoning_heuristics/generators/c_e7.py`). It uses the committed dev set's split and seed (tier dev, seed 1), with 40 bases per stratum instead of 5:

```
python -m reasoning_heuristics.generate --vertical C --eval E7 --tier dev --seed 1 --per-cell 40 --out-dir DIR
```

- **Size.** 80 base graphs, 40 GAP and 40 BOTH-OPT, in six copies each: 480 items. The first five bases of each stratum are the committed dev set's ten (`data/items/dev/C_E7_dev_s1.jsonl.gz`).
- **Checks.** Every item passes the validators (the report's `validation`). `python -m reasoning_heuristics.validate.solution_sets` agrees on every solution set.
- **Files.** Compressed with `schema.item.compress`, as `review` does. The report's `path` field was set to the repo path.
- **Status.** Answered on 2026-12-03 by gpt-oss-20b and gpt-oss-120b at low effort and Qwen3-14B with thinking, two samples each (`data/runs/2026-12-03-c-e7-pilot-*`; analysis in `analysis/out/solver_order.md`). They are dev items, for exploration; nothing about C E7 is pre-registered.
- **Yield.** 80 bases accepted in 199 attempts. Rejected: 73 because two of the five first fits coincided, 25 with fewer than 50 optimal partitions, 20 BOTH-OPT bases after that stratum was full, and 1 on the Grundy filter. Every base has chi = 4. On the GAP bases first fit in the listing uses 5 colours (38) or 6 (2).
- **Analysis.** `python analysis/solver_order.py` finds the runs `data/runs/*-c-e7-pilot-<model>-<condition>`.

## Cost and runs

Dry runs (no network; `env -u OPENROUTER_API_KEY`, `--dry-run`), two samples per item, so 960 responses per setting. Output tokens are the matching pilot run's measured C E1 colouring means: C E7 has no run of its own, and the dry run borrows them (`evals/cost.py`, `MEASURED_PROXY`).

| Setting | Endpoint and price ($/M in / out) | `--tokens-from` | Estimate | Worst case |
|---|---|---|---|---|
| gpt-oss-20b, effort low | `deepinfra/bf16/flex`, 0.024 / 0.112 | `2026-11-18-pc20-gpt-oss-20b-thinking-low` (1,422 tokens per response) | $0.165 | $3.54 |
| gpt-oss-120b, effort low | `deepinfra/bf16`, 0.037 / 0.17 | `2026-11-18-pc20-gpt-oss-120b-thinking-low` (1,176) | $0.211 | $5.37 |
| Qwen3-14B, thinking | the configured pin, `deepinfra/fp8/flex`, 0.096 / 0.192 | `2026-11-18-pc20-qwen3-14b-thinking-high` (9,375) | $1.778 | $6.09 |
| **Total** | | | **$2.15** | |

The live runs, each capped at 1.5 times its estimate (the key comes from `keys.env`, never the command line):

```
set -a; . ./keys.env; set +a
I=data/items/c-e7-pilot/C_E7_dev_s1.jsonl.gz
python -m reasoning_heuristics.evals.run --items $I --model openai/gpt-oss-20b --effort low \
    --provider deepinfra/bf16/flex --quantization bf16 --price 0.024 0.112 --samples 2 --cap-usd 0.25 \
    --budget-tag c-e7-pilot --budget-usd 3.25 --out data/runs/$(date +%F)-c-e7-pilot-gpt-oss-20b-thinking-low
python -m reasoning_heuristics.evals.run --items $I --model openai/gpt-oss-120b --effort low \
    --provider deepinfra/bf16 --quantization bf16 --price 0.037 0.17 --samples 2 --cap-usd 0.32 \
    --budget-tag c-e7-pilot --budget-usd 3.25 --out data/runs/$(date +%F)-c-e7-pilot-gpt-oss-120b-thinking-low
python -m reasoning_heuristics.evals.run --items $I --model qwen/qwen3-14b --samples 2 --cap-usd 2.67 \
    --budget-tag c-e7-pilot --budget-usd 3.25 --out data/runs/$(date +%F)-c-e7-pilot-qwen3-14b-thinking-high
python analysis/solver_order.py      # analysis/out/solver_order.{md,json}
```
