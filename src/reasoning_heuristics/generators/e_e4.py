"""E E4: threshold knees on random 3-SAT (KNEE; E §2.8 E4, §2.13 E4).

Random 3-SAT (3 distinct variables per clause, uniform signs) on the α grid {3.0, 3.5, 3.8, 4.0,
4.2, 4.4, 4.7, 5.0} at three sizes n (default 24 / 36 / 48: the doc's priors for n* − 12, n*,
n* + 12; `ns` is a parameter so the sweep can be re-centred once the pilot calibrates n*). The
model returns a satisfying assignment or UNSAT, so the scoring channel is the witness channel:
every member's assignment is its own outcome class, plus UNSAT, the unlisted solutions (EXACT's
set) and other.

Cells (default 36):

- α < 4.2: `n{n}/a{α}`, one random formula, whatever its truth;
- α >= 4.2: the doc's matched pairs one literal apart, `n{n}/a{α}/SAT` (a satisfiable formula,
  the base) and `n{n}/a{α}/UNSAT` (the same formula with one literal's sign flipped so that it is
  unsatisfiable; the first of 50 random literal flips that does it, as §2.13 measures yield).

Members (the doc's reference curves, simulated on the same items):

- E: `BP-t+round` for t = 0..5 and ∞ (R-assign, ties -> False; UNSAT on a BP CONFLICT),
  `BP-DEC-MAX` with t_dec ∈ {2, ∞}, `BP-DEC-OUT` (t_dec = 2, the alphabetical answer order),
  `SP-DEC` (one seeded SP run per step, warm-started; hands over to BP-DEC-MAX at the trivial
  fixed point, or when SP does not converge within 100 rounds). Decimation FAIL -> UNSAT.
- C1 `GREEDY` (first mention, abort at a dead end), C2 `UC`, `GUC`, `SC`.
- D `SEARCH` (DPLL-b, first-mention order, polarity value, budget default SAT-FILL: the last
  conflict-free state completed by polarity) at b = 16 and 64.
- F `WALK-k` at k = 50 and 500: 10 seeded runs each, as a distribution over final assignments
  (solutions or near misses; never UNSAT).
- EXACT (uniform over the solutions), `RANDOM` (a uniformly random assignment),
  `NOISY-EXACT` (b4_b's witness-channel `NOISY-EXACT-W`, p = 0.01: the exact answer survives the m
  clause reads with probability (1 - p)^m, otherwise an invalid answer), A1 `ALWAYS-UNSAT`.

Every item records `params.failure_profile`: each deterministic member's category S / U / N / V
(solved or correct UNSAT; claims UNSAT; 1-3 violated clauses; more), the profile the doc's
analysis is stated in, and every E member's trace carries its violated-clause count.

Readings and deviations:

- `DPLL-b` and `WALK-k` budgets are fixed here (b ∈ {16, 64}, k ∈ {50, 500}); the doc matches
  them to each model's tokens, which needs the model's traces. The SEARCH budget default
  completes by polarity, the example library's "partial + polarity". A complete DPLL (the
  library's DPLL-inf) is not listed: it is never budget-matched, its failure profile is EXACT's
  (S everywhere), and its refutations of the UNSAT pair members were a fifth of the generation
  time.
- BP-∞: §1.3 iterates to a 1e-6 change within 200 rounds and retries with δ = 0.5. Here every
  BP-∞ run (`BP-∞+round`, BP-DEC-MAX-∞, SP-DEC's handover) is damped (δ = 0.5) from the start: the
  fixed points are the same, and near threshold undamped BP oscillates for all 200 rounds and the
  §1.3 rule ends in the damped run anyway, so this only drops the wasted undamped rounds (half of
  the generation time). Every BP run starts uninformative; runs that never converge are counted
  in each decimation member's trace.
- R-assign ties: BP-t+round sets a tied variable (|β| <= 1e-9) to False, the design's pre-registered
  deterministic variant, not the primary seeded coin scored ½ each way. Ties matter only at t = 0:
  about 11% of BP-0 values tie on these formulas (POLARITY's equal counts), none at t >= 1. Each
  member's trace records its tie count.
- `PERCEPTION-NOISE` and the trace-coded process measures (tokens vs α) are not item predictions
  here; the mixture's `NOISY-EXACT` is.
- Generation-time knee check: none. The doc says each family's knee is simulated on our
  generator, which is what the stored predictions are; `params.failure_profile` is the input.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import mp_b_util as U
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import mp_b  # noqa: F401  (registers the E members)
from reasoning_heuristics.heuristics.mp_b import profile
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "E", "E4"
LEXICON_PARTITIONED = False
ALPHAS = (3.0, 3.5, 3.8, 4.0, 4.2, 4.4, 4.7, 5.0)
DEFAULTS = {"ns": [24, 36, 48], "alphas": list(ALPHAS), "pair_from": 4.2, "pair_flips": 50, "max_attempts": 4000}


def _cells_for(n: int, a: float, pair_from: float) -> list[str]:
    base = f"n{n}/a{a}"
    return [f"{base}/SAT", f"{base}/UNSAT"] if a >= pair_from else [base]


def cells(params: dict[str, Any]) -> list[str]:
    p = {**DEFAULTS, **params}
    return [c for n in p["ns"] for a in p["alphas"] for c in _cells_for(n, a, p["pair_from"])]


def members() -> list[tuple[str, str, dict[str, Any]]]:
    out = [(f"E BP-{t}+round", "BP+ROUND", {"t": t}) for t in range(6)]
    out += [
        ("E BP-inf+round", "BP+ROUND", {"t": None, "damping": 0.5}),
        ("E BP-DEC-MAX-2", "BP-DEC", {"rule": "MAX", "t": 2}),
        ("E BP-DEC-MAX-inf", "BP-DEC", {"rule": "MAX", "t": None, "damping": 0.5}),
        ("E BP-DEC-OUT-2", "BP-DEC", {"rule": "OUT", "t": 2}),
        ("E SP-DEC", "SP-DEC", {"seed": 0, "damping": 0.5}),
        ("C1 GREEDY", "GREEDY", {"order": "MENTION", "mode": "ABORT"}),
        ("C2 UC", "UC", {}),
        ("C2 GUC", "GUC", {}),
        ("C2 SC", "SC", {}),
        ("D DPLL-16", "SEARCH", {"b": 16, "order": "MENTION", "value": "POLARITY", "default": "SAT-FILL"}),
        ("D DPLL-64", "SEARCH", {"b": 64, "order": "MENTION", "value": "POLARITY", "default": "SAT-FILL"}),
        ("F WALK-50", "WALK-ASSIGN", {"flips": 50, "runs": 10, "seed": 0}),
        ("F WALK-500", "WALK-ASSIGN", {"flips": 500, "runs": 10, "seed": 0}),
        ("EXACT", "EXACT", {}),
        ("H RANDOM", "RANDOM-ASSIGN", {}),
        ("NOISY-EXACT", "NOISY-EXACT-W", {"p": 0.01}),
        ("A1 ALWAYS-UNSAT", "ALWAYS-UNSAT", {}),
    ]
    return out


ROLES = {
    "E BP-DEC-MAX-inf": "BP-DEC predicts success below its simulated knee, then false UNSAT on SAT items with no near misses.",
    "E SP-DEC": "SP-DEC hands over to BP-DEC-MAX at the trivial fixed point, so at these n it mostly equals it.",
    "F WALK-500": "WALK predicts near misses (1-3 violated clauses) when unsolved, never UNSAT.",
    "C2 UC": "C2 predicts early dead ends: UNSAT claims on SAT items at low α.",
}


def failure_profile(cnf: CNF, preds: dict[str, dict[str, Any]], satisfiable: bool) -> dict[str, str]:
    """S / U / N / V per deterministic member (U = claims UNSAT; on an UNSAT item a correct UNSAT is S)."""
    out = {}
    for label, rec in preds.items():
        a = rec["answer"]
        if a is None or (isinstance(a, str) and a != "UNSAT"):
            continue
        cat = profile(cnf, a)["category"]
        if cat == "U" and not satisfiable:
            cat = "S"
        out[label] = cat
    return out


def draw(n: int, alpha: float, split: str, rng) -> SatTask:
    names = U.names_for(n, split, rng)
    clauses = U.random_clauses(n, int(round(alpha * n)), [3], rng)
    return SatTask(U.named(clauses, names), (), tuple(names))


def unsat_partner(task: SatTask, rng, tries: int) -> tuple[SatTask, dict[str, Any]] | None:
    """The first of `tries` random single-literal sign flips that makes the formula UNSAT."""
    cnf = task.cnf
    slots = [(a, p) for a, c in enumerate(cnf.clauses) for p in range(len(c))]
    for k in rng.permutation(len(slots))[:tries]:
        a, p = slots[int(k)]
        c = list(cnf.clauses[a])
        c[p] = -c[p]
        new = cnf.with_clauses(cnf.clauses[:a] + (tuple(c),) + cnf.clauses[a + 1:])
        if S.solve(new) is None:
            return SatTask(new, (), task.answer_order), {"clause": a + 1, "position": p + 1,
                                                         "literal_before": U.literal(cnf, cnf.clauses[a][p]),
                                                         "literal_after": U.literal(new, c[p])}
    return None


def ground_truth(task: SatTask) -> dict[str, Any]:
    n_sol = CC.count_models(task.cnf)
    return {"satisfiable": n_sol > 0, "n_solutions": n_sol}


def build_item(task: SatTask, cell: str, info: dict[str, Any], bseed: int, tier: str, sid: str, base_hash: str,
               source_hash: str | None) -> Any:
    gt = ground_truth(task)
    prompt = U.render(task.cnf, allow_unsat=True)
    specs = members()
    it = make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain="3-SAT", framing="CNF (E library)",
        prompt=prompt, answer_format=U.SAT_FORMAT, task=task, ground_truth=gt, specs=specs,
        channel=CC.sat_channel(task, gt["n_solutions"]), seed=bseed, tier=tier, generator=__name__,
        base_hash=base_hash, source_hash=source_hash, pair_id=f"E4-{sid}" if "/SAT" in cell or "/UNSAT" in cell else None,
        params={**info, "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
        notes="Random 3-SAT on the E4 α sweep; the answer is an assignment or UNSAT, scored on the witness channel.",
        roles=ROLES, cell_note=f"Cell {cell}.",
    )
    it.params["failure_profile"] = failure_profile(task.cnf, it.predictions, gt["satisfiable"])
    return it


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    stats = GenStats()
    items: list = []
    attempt = 0
    for n in p["ns"]:
        for alpha in p["alphas"]:
            paired = alpha >= p["pair_from"]
            done = 0
            while done < per_cell:
                bseed = base_seed(tier, seed, attempt)
                attempt += 1
                stats.attempts += 1
                U.guard(attempt, p["max_attempts"] * len(p["ns"]) * len(p["alphas"]), stats, f"E4 n={n} α={alpha}")
                rng = rng_for(bseed, "E-E4-knee")
                task = draw(n, alpha, split, rng)
                info = {"n": n, "m": task.cnf.m, "alpha": alpha, "design_cell": "single"}
                base_hash = sha(task.content_key())
                sid = set_hash(bseed, "E4", n, alpha)
                if not paired:
                    items.append(build_item(task, f"n{n}/a{alpha}", info, bseed, tier, sid, base_hash, None))
                    stats.accepted += 1
                    done += 1
                    continue
                if S.solve(task.cnf) is None:
                    stats.reject("paired cell: base draw UNSAT")
                    continue
                partner = unsat_partner(task, rng, p["pair_flips"])
                if partner is None:
                    stats.reject(f"no single-literal flip of {p['pair_flips']} makes it UNSAT")
                    continue
                t2, flip = partner
                items.append(build_item(task, f"n{n}/a{alpha}/SAT", {**info, "design_cell": "SAT"}, bseed, tier, sid,
                                        base_hash, None))
                items.append(build_item(t2, f"n{n}/a{alpha}/UNSAT", {**info, "design_cell": "UNSAT", "flip": flip},
                                        bseed, tier, sid, base_hash, base_hash))
                stats.accepted += 1
                done += 1
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.params["design_cell"]: it for it in items}
    tasks = {c: load_task(it.instance) for c, it in by.items()}
    for c, it in by.items():
        cnf = tasks[c].cnf
        if any(len(cl) != 3 or len({abs(l) for l in cl}) != 3 for cl in cnf.clauses):
            errs.append(f"{c}: a clause is not 3 distinct variables")
        if cnf.m != int(round(it.params["alpha"] * cnf.n)) or cnf.n != it.params["n"]:
            errs.append(f"{c}: m = {cnf.m} is not round(α n)")
        if list(cnf.var_names) != sorted(cnf.var_names) or tasks[c].answer_order != cnf.var_names:
            errs.append(f"{c}: variables are not listed / answered alphabetically")
        if it.params["failure_profile"] != failure_profile(cnf, it.predictions, it.ground_truth["satisfiable"]):
            errs.append(f"{c}: stored failure profile differs from its recomputation")
    if set(by) == {"single"}:
        return errs
    if set(by) != {"SAT", "UNSAT"}:
        return errs + [f"a pair set has cells {sorted(by)}"]
    a, b = tasks["SAT"].cnf, tasks["UNSAT"].cnf
    if by["SAT"].ground_truth["satisfiable"] is not True or by["UNSAT"].ground_truth["satisfiable"] is not False:
        errs.append("matched pair: the SAT member is not satisfiable or the UNSAT member is satisfiable")
    if a.var_names != b.var_names or a.m != b.m:
        errs.append("matched pair: names or clause counts differ")
    else:
        diffs = [(i, j) for i, (x, y) in enumerate(zip(a.clauses, b.clauses)) for j, (l1, l2) in enumerate(zip(x, y)) if l1 != l2]
        if len(diffs) != 1 or a.clauses[diffs[0][0]][diffs[0][1]] != -b.clauses[diffs[0][0]][diffs[0][1]]:
            errs.append(f"matched pair: the formulas differ in {len(diffs)} literals, not one sign")
    return errs
