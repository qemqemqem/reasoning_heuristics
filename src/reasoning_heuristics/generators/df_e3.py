"""D/F E3: backdoor size × presentation salience × budget (D/F §2.7 E3, §2.8, §2.9 E3).

**Formulas.** Natural random 3-SAT at α = 4.26 (three distinct variables per clause, no repeated
clause), kept when satisfiable with ≤ 300 solutions, and binned by k*, the exact size of the
smallest weak UP-backdoor (Williams, Gomes & Selman 2003): the fewest variables S such that some
assignment of S makes unit propagation satisfy every clause. k* is not planted (§2.7: planting
k* ≥ 3 failed at α ≈ 4.26); it is computed by subset enumeration in increasing size, trying for
each subset the distinct projections of the solutions (a UP-solving assignment of S is the
projection of a solution) with MiniSat's propagation. One minimum set S (the lexicographically
first in the drawn naming) and its assignment are recorded. Size 1 never works on pure 3-CNF
(one assignment creates no unit clause), which the search confirms rather than assumes.

**Presentations** (the same formula, relabelled; §2.9 E3):
- *high*: S is renamed x1…xk (in its drawn order), the clauses containing S come first (most S
  literals first), and S's literals come first within each clause;
- *low*: S is renamed x_{n−k+1}…x_n, the clauses containing S come last (fewest S literals first,
  the mirror image), and S's literals come last within each clause.
The other variables keep one random naming in both (x_{k+1}… in high, x1… in low, the same
relative order), and the other clauses one random order; so the presentations differ only in
where S sits. Their token counts can differ slightly (variable numbers have different lengths);
each item records its own. High is the base item; low is derived from it.

**Cells:** `n=<n>/k*=<k>/<high|low>` for n = 24 with k* ∈ {2, 3} and n = 36 with k* ∈ {2, 3, 4}
(natural k* = 4 needs n = 36, §2.7). Budget (2k, 8k, BE) is a runner condition.

**Acceptance on computed predictions** (§2.9: rejection is on computed predictions, re-run on
the final rendered item): `BACKDOOR[k = k*, INDEX]` must answer correctly on *high* (it branches
on x1…xk = S, so it always does) and must not on *low* (where x1…xk are other variables): the
doc's "high ✓, low Δ" row. Formulas where the low INDEX set also happens to solve are rejected
and counted (`low INDEX set solves`).

**Members:** the 6 primary DPLL variants at b = 32 (Δ = UNSAT), DPLL[MOMS, MAJ] at b ∈ {8, 128},
DPLL[MOMS, MAJ] and DPLL[MENTION, TRUE] at b = 32 with Δ = FILL; `BACKDOOR-k` for k ∈ {2, 3, 4}
× R ∈ {INDEX, MENTION, OCC} (V = MAJ, Δ = UNSAT); `BEAM-w` for w ∈ {1, 2, 4} (MOMS, MAJ;
b = 8n child expansions); `WALK-k`, `MIN-CONFLICTS`, C-GREEDY, C-UC/STOP, POLARITY, NOISY-EXACT,
ALWAYS-UNSAT (= B1 with Δ = UNSAT), DENSITY, RANDOM and EXACT, as in E1.

**Recorded per presentation** (`params`): k*, S and its assignment; N and W of the 6 primary
DPLL variants; whether BACKDOOR[k*] succeeds under INDEX, MENTION and OCC; whether the
top-occurrence k*-set is itself a weak UP-backdoor (`top_occ_is_backdoor`, the observational
covariate for BACKDOOR[OCC]); #solutions and backbone size.

**Validators** (`check_set`): the two presentations are the same formula under the stated
renaming; S (as x1…xk on high) is a weak UP-backdoor and no smaller set is, both rechecked
independently with CaDiCaL's propagation over *all* 2^k assignments of every subset (not
solution projections); the structural placement of S; the acceptance rule above.

Deviations from the design:
- The k* bins are not matched on #solutions and backbone (§2.7 threats: "where the yield
  allows"); both are recorded on every item as covariates.
- 60 formulas per k* is the study size; tiers use `per_cell` (smoke 1, dev 5).
- The answer format is the scorer's `ANSWER:` block, not the doc's final-line JSON (df_a_util).
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics import df_a
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E3"
LEXICON_PARTITIONED = False
DEFAULTS: dict[str, Any] = {
    "bins": {"24": [2, 3], "36": [2, 3, 4]},
    "alpha": 4.26,
    "max_solutions": 300,
    "b_mid": 32,
    "b_extra": [8, 128],
    "backdoor_ks": [2, 3, 4],
    "beam_widths": [1, 2, 4],
    "walk_runs": 50,
    "node_cap": 16384,
    "max_attempts": 20_000,
    "repeat_prompt": False,
}
PRESENTATIONS = ("high", "low")


def cell_name(n: int, k: int, pres: str) -> str:
    return f"n={n}/k*={k}/{pres}"


def cells(params: dict[str, Any]) -> list[str]:
    p = {**DEFAULTS, **params}
    return [cell_name(int(n), k, pr) for n, ks in p["bins"].items() for k in ks for pr in PRESENTATIONS]


def members(n: int, p: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    b = p["b_mid"]
    specs = [U.dpll_spec(h, v, b) for h, v in df_a.PRIMARY_GRID]
    specs += [U.dpll_spec("MOMS", "MAJ", x) for x in p["b_extra"]]
    specs += [U.dpll_spec("MOMS", "MAJ", b, "FILL"), U.dpll_spec("MENTION", "TRUE", b, "FILL")]
    for k in p["backdoor_ks"]:
        for rule in ("INDEX", "MENTION", "OCC"):
            specs.append((backdoor_label(k, rule), "DFA-BACKDOOR", {"k": k, "rule": rule, "value": "MAJ", "default": "UNSAT"}))
    for w in p["beam_widths"]:
        specs.append((f"BEAM-{w}[MOMS,MAJ] b={8 * n} Δ=UNSAT", "DFA-BEAM",
                      {"w": w, "order": "MOMS", "value": "MAJ", "b": 8 * n, "default": "UNSAT"}))
    return specs + U.common_tail(n, walk_runs=p["walk_runs"])


def backdoor_label(k: int, rule: str) -> str:
    return f"BACKDOOR[k={k},{rule}] Δ=UNSAT"


# --- presentations ---------------------------------------------------------------------------------


def present(cnf: CNF, S: list[int], perm_rest: list[int], clause_order: list[int], pres: str) -> CNF:
    """Relabel and reorder the drawn formula for one presentation (see the module docstring)."""
    n, k = cnf.n, len(S)
    rest = [v for v in perm_rest if v not in S]
    if pres == "high":
        name = {v: i + 1 for i, v in enumerate(S)} | {v: k + 1 + i for i, v in enumerate(rest)}
    else:
        name = {v: n - k + 1 + i for i, v in enumerate(S)} | {v: 1 + i for i, v in enumerate(rest)}
    Sset = set(S)

    def s_count(i: int) -> int:
        return sum(1 for l in cnf.clauses[i] if abs(l) in Sset)

    with_s = [i for i in clause_order if s_count(i)]
    without = [i for i in clause_order if not s_count(i)]
    if pres == "high":
        order = sorted(with_s, key=lambda i: -s_count(i)) + without  # stable: ties keep the random order
    else:
        order = without + sorted(with_s, key=lambda i: s_count(i))
    clauses = []
    for i in order:
        c = cnf.clauses[i]
        ins = [l for l in c if abs(l) in Sset]
        outs = [l for l in c if abs(l) not in Sset]
        lits = ins + outs if pres == "high" else outs + ins
        clauses.append(tuple((1 if l > 0 else -1) * name[abs(l)] for l in lits))
    return CNF(U.names(n), tuple(clauses))


def high_to_low(n: int, k: int) -> dict[str, str]:
    """The renaming that takes the high presentation's names to the low one's."""
    return {f"x{j}": (f"x{n - k + j}" if j <= k else f"x{j - k}") for j in range(1, n + 1)}


# --- generation ---------------------------------------------------------------------------------------


def find_kstar(cnf: CNF, sols, open_ks: set[int], k_max: int, stats: GenStats) -> tuple[int, tuple, list[int]] | None:
    """The minimum weak UP-backdoor if its size is an open bin; None (with a counted reason) otherwise.
    Stops as soon as the answer cannot land in an open bin."""
    bd = U.Backdoors(cnf, sols)
    try:
        for k in range(1, k_max + 1):
            if k > max(open_ks):
                stats.reject("k* above every open bin")
                return None
            found = bd.first_of_size(k)
            if found is not None:
                if k not in open_ks:
                    stats.reject(f"k* = {k}: bin full or not designed")
                    return None
                return k, found[0], found[1]
        stats.reject(f"k* > {k_max}")
        return None
    finally:
        bd.close()


def backdoor_outcomes(task: SatTask, k: int) -> dict[str, bool]:
    """Whether BACKDOOR[k, R] (V = MAJ) answers correctly, for R ∈ {INDEX, MENTION, OCC}."""
    from reasoning_heuristics.problems.sat import cnf as S

    out = {}
    for rule in ("INDEX", "MENTION", "OCC"):
        r = df_a.backdoor(task.cnf, k, rule, "MAJ")
        out[rule] = r["status"] == "SAT" and S.satisfies(task.cnf, df_a.to_answer(df_a.indexed(task.cnf), r["values"]))
    return out


def top_occ_is_backdoor(cnf: CNF, k: int, sols) -> bool:
    f = df_a.indexed(cnf)
    top = tuple(sorted(df_a.backdoor_set(f, k, "OCC")))
    bd = U.Backdoors(cnf, sols)
    try:
        return bd.witness(top) is not None
    finally:
        bd.close()


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    kstar_hist: dict[str, dict[str, int]] = {}
    for n_key, ks in p["bins"].items():
        n = int(n_key)
        need = {k: per_cell for k in ks}
        hist = kstar_hist.setdefault(f"n={n}", {})
        while any(need.values()):
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            if attempt > p["max_attempts"]:
                raise RuntimeError(f"D/F E3 n={n}: bins {need} not filled after {attempt - 1} attempts; {stats.rejections}")
            rng = rng_for(bseed, "DFA-E3-F")
            cnf = U.random_3sat(n, round(p["alpha"] * n), rng)
            sols = U.solutions(cnf, p["max_solutions"])
            if sols is None or len(sols) == 0:
                stats.reject("UNSAT or more than max_solutions solutions")
                continue
            res = find_kstar(cnf, sols, {k for k, v in need.items() if v > 0}, max(ks) + 1, stats)
            if res is None:
                continue
            k, S, lits = res
            hist[str(k)] = hist.get(str(k), 0) + 1
            perm_rest = [int(x) + 1 for x in rng.permutation(n)]
            clause_order = [int(x) for x in rng.permutation(cnf.m)]
            pair = build_set(cnf, sols, k, list(S), lits, perm_rest, clause_order, bseed, tier, p)
            if not presentation_contrast(pair):
                stats.reject("low INDEX set solves (BACKDOOR[k*, INDEX] right on low)")
                continue
            items += pair
            need[k] -= 1
            stats.accepted += 1
    out = stats.to_json()
    out["accepted_kstar"] = kstar_hist
    return items, out


def build_set(cnf: CNF, sols, k: int, S: list[int], lits: list[int], perm_rest: list[int], clause_order: list[int],
              bseed: int, tier: str, p: dict[str, Any]) -> list:
    n = cnf.n
    sid = set_hash(bseed, "DF-E3", n, k)
    value_of = {abs(l): l > 0 for l in lits}
    out = []
    base_hash = None
    backbone = U.backbone_size(cnf)
    for pres in PRESENTATIONS:
        pc = present(cnf, S, perm_rest, clause_order, pres)
        task = SatTask(pc)
        gt = truth(task)
        gt["n_solutions"] = len(sols)
        gt["k_star"] = k
        s_names = [f"x{i + 1}" for i in range(k)] if pres == "high" else [f"x{n - k + 1 + i}" for i in range(k)]
        prompt = U.render(pc, p["repeat_prompt"])
        h = content_hash(task)
        if base_hash is None:
            base_hash = h
        cell = cell_name(n, k, pres)
        params = {"n": n, "m": pc.m, "alpha": round(pc.m / n, 4), "design_cell": cell, "presentation": pres,
                  "k_star": k, "backdoor_vars": s_names,
                  "backdoor_assignment": {nm: value_of[v] for nm, v in zip(s_names, S)},
                  "backdoor_outcomes": backdoor_outcomes(task, k), "top_occ_is_backdoor": top_occ_is_backdoor(pc, k, sols_for(pc, cnf, S, perm_rest, sols, pres)),
                  "dpll": U.dpll_profile(pc, p["node_cap"]), "backbone": backbone, "max_solutions": p["max_solutions"],
                  "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
                  "repeat_prompt": p["repeat_prompt"]}
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain="3-SAT", framing="textbook", prompt=prompt,
            answer_format=U.DF_SAT_FORMAT, task=task, ground_truth=gt, specs=members(n, p),
            channel=U.channel(task, gt["n_solutions"]), seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if pres == "high" else base_hash, pair_id=f"E3-{sid}", params=params,
            notes=(f"k* = {k}: the smallest weak UP-backdoor has {k} variables, here {', '.join(s_names)}, named and "
                   f"mentioned {'first' if pres == 'high' else 'last'}. The other presentation is the same formula."),
            cell_note=f"Cell {cell}: order-following members (BACKDOOR[INDEX], DPLL[MENTION/INDEX]) change with the "
                      "presentation; MOMS / OCC members, F, NOISY-EXACT and EXACT do not."))
    return out


def sols_for(pc: CNF, cnf: CNF, S: list[int], perm_rest: list[int], sols, pres: str):
    """The drawn formula's solution matrix in a presentation's variable numbering."""
    import numpy as np

    n, k = cnf.n, len(S)
    rest = [v for v in perm_rest if v not in S]
    if pres == "high":
        new_of = {v: i + 1 for i, v in enumerate(S)} | {v: k + 1 + i for i, v in enumerate(rest)}
    else:
        new_of = {v: n - k + 1 + i for i, v in enumerate(S)} | {v: 1 + i for i, v in enumerate(rest)}
    out = np.zeros_like(sols)
    for v, nv in new_of.items():
        out[:, nv - 1] = sols[:, v - 1]
    return out


# --- set invariants -------------------------------------------------------------------------------------


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.params["presentation"]: it for it in items}
    if sorted(by) != sorted(PRESENTATIONS):
        return [f"set has presentations {sorted(by)}"]
    hi, lo = by["high"], by["low"]
    th, tl = load_task(hi.instance).cnf, load_task(lo.instance).cnf
    n, k = th.n, hi.params["k_star"]
    if lo.params["k_star"] != k or tl.n != n or hi.ground_truth["k_star"] != k:
        errs.append("presentations disagree on n or k*")
    ren = high_to_low(n, k)
    mapped = {frozenset((ren[th.name(l)], l > 0) for l in c) for c in th.clauses}
    low_set = {frozenset((tl.name(l), l > 0) for l in c) for c in tl.clauses}
    if mapped != low_set or th.m != tl.m:
        errs.append("the low presentation is not the high formula under the stated renaming")
    if not U.pure_3cnf(th) or len({frozenset(c) for c in th.clauses}) != th.m:
        errs.append("not pure 3-CNF with distinct clauses")
    if not hi.ground_truth["satisfiable"] or not 1 <= hi.ground_truth["n_solutions"] <= hi.params["max_solutions"]:
        errs.append("not satisfiable with 1..max_solutions solutions")
    # S on high is x1..xk, on low the last k; S-clauses form a prefix (high) / suffix (low)
    s_hi = {th.index(f"x{i}") for i in range(1, k + 1)}
    if hi.params["backdoor_vars"] != [f"x{i}" for i in range(1, k + 1)] or lo.params["backdoor_vars"] != [ren[f"x{i}"] for i in range(1, k + 1)]:
        errs.append("recorded backdoor variables are not x1..xk (high) / their low names")
    flags = [any(abs(l) in s_hi for l in c) for c in th.clauses]
    if flags != sorted(flags, reverse=True):
        errs.append("high: the clauses containing S are not listed first")
    s_lo = {tl.index(ren[f"x{i}"]) for i in range(1, k + 1)}
    flags = [any(abs(l) in s_lo for l in c) for c in tl.clauses]
    if flags != sorted(flags):
        errs.append("low: the clauses containing S are not listed last")
    # k*: S is a weak UP-backdoor and no smaller set is (validator path: CaDiCaL, all assignments)
    lits = [th.index(nm) * (1 if val else -1) for nm, val in hi.params["backdoor_assignment"].items()]
    if not U.independent_is_backdoor(th, lits):
        errs.append("independent check: S with its assignment does not make UP satisfy every clause")
    if k > 1 and U.independent_has_backdoor(th, k - 1):
        errs.append(f"independent check: a weak UP-backdoor of size {k - 1} exists, so k* < {k}")
    if not presentation_contrast(items):
        errs.append("BACKDOOR[k*, INDEX] is not right on high and wrong on low")
    return errs


def presentation_contrast(items: list) -> bool:
    """The acceptance rule: the stored BACKDOOR[k = k*, INDEX] answer satisfies the formula on the
    high presentation and does not on the low one (the item validator recomputes the predictions)."""
    from reasoning_heuristics.problems.sat import cnf as S

    by = {it.params["presentation"]: it for it in items}
    k = by["high"].params["k_star"]
    lab = backdoor_label(k, "INDEX")
    right = {}
    for pres, it in by.items():
        a = it.predictions[lab]["answer"]
        right[pres] = isinstance(a, dict) and S.satisfies(load_task(it.instance).cnf, a)
    return right["high"] and not right["low"]
