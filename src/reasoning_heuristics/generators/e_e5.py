"""E E5: per-variable preference calibration, BP vs exact marginals (CALIB; E §2.8 E5, §2.13 E5).

When a model picks values for unforced variables in the solutions it finds, do the picks follow
BP-t marginals (t >= 1), its own polarity (t = 0), the exact solution marginals, or a solver's
bias? Items are satisfiable formulas; the model returns one satisfying assignment (the study
samples 8 per formula), scored on the witness channel. The per-variable readout is stored with
every item: `ground_truth.exact_marginals` and `params.scores` (every candidate score of the doc:
BP-t for t = 0..6 and ∞, WP-∞, SP-∞, POLARITY, JW, MOMS, and WALK's frequencies among its valid
runs), so the doc's per-variable regression runs on the stored items.

Cells (4; the doc's dev batch is 5 tree, 5 loopy and 5 lift pairs):

- `TREE`: a factor-graph tree (clause lengths uniform over {2, 3}), accepted when >= 2 variables
  have POLARITY's sign opposite to the exact marginal's (§2.13). Sizes cycle over `tree_ns`.
- `LOOPY`: clause lengths cycling (2, 3, 3), n over `loopy_ns`, α over `loopy_alphas`; accepted
  when satisfiable and >= 3 variables have |BP-∞ − exact| > 0.12, one of them with opposite signs.
- `LIFT/F+G` and `LIFT/F~` (E5b): F (n_F variables, α_F, lengths (2, 3, 3)) joined to a disjoint
  filler G of the same size, clause lengths and negation count, vs F~, a random connected 2-lift
  of F over the same names (copy 0 of each F variable keeps its name, copy 1 takes a G name). BP
  is identical on v, v_0 and v_1 at every t (fact 2, asserted; pairs where BP-∞ does not converge are
  rejected, since the fact holds for fixed points and rounding drives non-converging iterates apart on
  the two formulas' different clause orders); the pair is accepted when >= 2
  variables' exact marginals move by >= 0.15 between F u G and F~ (§2.13), and records up to 4
  such targets. F u G is the base; F~ is derived from it.

Members on the witness channel: EXACT (uniform over the solutions: the H sampler), E `BP-∞+round`,
`BP-DEC-MAX-∞`, `BP-DEC-OUT-∞`, `E-in-D` (DPLL with BP-2 values, variables by |β|), C0
`POLARITY`, C1 `GREEDY`, D `DPLL-POL`, `DPLL-TRUE`, `DPLL-FIRST` (first-mention value), F
`WALK-200` (20 runs, the distribution of final assignments), H `RANDOM`.

Deviations and readings:

- **Sizes.** Defaults are below the doc's full study (E5a n ∈ {24, 30}; E5b n_F = 20): trees
  n ∈ {20, 24}, loopy n = 20, lift n_F = 10 (F~ and F u G have 20 variables). The parameters
  take the full sizes; generation then slows with exact marginal counting.
- **Tree-like means a tree.** §2.8 asks for α ∈ {2.5, 3.0, 3.5} and "girth >= 8 around >= 80% of
  variables"; a factor-graph tree has α ≈ 0.7 with these clause lengths, and girth 8 is out of
  reach at α >= 2.5 and n <= 30. §2.13's generator (grow a tree) is what is built; the α grid
  applies to the loopy formulas.
- **BP-t as a sampler** (probability matching) is a per-variable score, not an item member: its
  distribution over whole assignments has no closed form to store. Its scores are in
  `params.scores`; the members are the procedures that return one assignment.
- **SP-∞ score.** One seeded SP run (random initial surveys, seed 0, at most 100 rounds), read as
  0.5 + (W+ − W−)/2; §1.3's SP-t member takes a majority over 16 seeds with a ±0.1 threshold. At these
  sizes and densities SP almost always reaches the trivial fixed point, where every reading is 0.5.
- **The direct arm** (single-token preference queries, 8 variables per formula) needs a
  per-variable question the SAT task cannot carry yet; `params.query_variables` records the 8
  free variables where the exact, BP-0 and BP-1 scores spread most, for that arm.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import mp_b_util as U
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import mp_b as M
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.coloring.graph import label_key
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "E", "E5"
LEXICON_PARTITIONED = False
CELLS = ("TREE", "LOOPY", "LIFT/F+G", "LIFT/F~")
DEFAULTS = {"tree_ns": [20, 24], "loopy_ns": [20], "loopy_alphas": [2.5, 3.0, 3.5], "loopy_lengths": [2, 3, 3],
            "lift_n": 10, "lift_alpha": 3.0, "lift_lengths": [2, 3, 3], "max_attempts": 20_000}
BP_TS = (0, 1, 2, 3, 4, 5, 6, None)


def cells(params: dict[str, Any]) -> list[str]:
    return list(CELLS)


def members() -> list[tuple[str, str, dict[str, Any]]]:
    return [
        ("EXACT", "EXACT", {}),
        ("E BP-inf+round", "BP+ROUND", {"t": None}),
        ("E BP-DEC-MAX-inf", "BP-DEC", {"rule": "MAX", "t": None}),
        ("E BP-DEC-OUT-inf", "BP-DEC", {"rule": "OUT", "t": None}),
        ("E E-in-D", "DPLL-VALUE", {"value": "BP", "t": 2}),
        ("C0 POLARITY", "POLARITY", {}),
        ("C1 GREEDY", "GREEDY", {"order": "MENTION", "mode": "ABORT"}),
        ("D DPLL-POL", "SEARCH", {"b": None, "order": "MENTION", "value": "POLARITY"}),
        ("D DPLL-TRUE", "SEARCH", {"b": None, "order": "MENTION", "value": "TRUE"}),
        ("D DPLL-FIRST", "DPLL-VALUE", {"value": "FIRST"}),
        ("F WALK-200", "WALK-ASSIGN", {"flips": 200, "runs": 20, "seed": 0}),
        ("H RANDOM", "RANDOM-ASSIGN", {}),
    ]


# --- scores -----------------------------------------------------------------------------------------


def _tname(t: int | None) -> str:
    return "inf" if t is None else str(t)


def scores(cnf: CNF, walk: dict[str, float] | None = None) -> dict[str, dict[str, float]]:
    """Every candidate per-variable score of E §2.8 E5, as P(True)-like numbers in [0, 1]."""
    fg = M.factor_graph(cnf)
    out: dict[str, dict[str, float]] = {}
    for t in BP_TS:
        r = M.bp(fg, t)
        out[f"BP-{_tname(t)}"] = {v: U.r6(r["p_true"][i]) for i, v in enumerate(cnf.var_names)}
    w = M.wp(fg)
    out["WP-inf"] = {v: (0.5 if w["contradiction"][i] or w["H"][i] == 0 else (1.0 if w["H"][i] > 0 else 0.0))
                     for i, v in enumerate(cnf.var_names)}
    s = M.sp(fg, np.random.default_rng(0))
    out["SP-inf"] = {v: U.r6(0.5 + (s["W+"][i] - s["W-"][i]) / 2) for i, v in enumerate(cnf.var_names)}
    for name, weight, shortest in (("POLARITY", lambda c: 1.0, False), ("JW", lambda c: 2.0 ** -len(c), False),
                                   ("MOMS", lambda c: 1.0, True)):
        w_min = min(len(c) for c in cnf.clauses)
        pos, neg = Counter(), Counter()
        for c in cnf.clauses:
            if shortest and len(c) != w_min:
                continue
            for l in c:
                (pos if l > 0 else neg)[abs(l)] += weight(c)
        out[name] = {v: U.r6(pos[i] / (pos[i] + neg[i])) if pos[i] + neg[i] else 0.5
                     for i, v in enumerate(cnf.var_names, 1)}
    if walk is not None:
        out["WALK-200 (valid runs)"] = walk
    return out


def walk_frequencies(cnf: CNF, dist: dict[str, float]) -> dict[str, float] | None:
    """P(v = True) among WALK's runs that ended in a solution (None if none did)."""
    valid = {}
    for key, p in dist.items():
        a = {kv.split("=")[0]: kv.endswith("=T") for kv in key.split(",")}
        if S.satisfies(cnf, a):
            valid[key] = (a, p)
    total = sum(p for _, p in valid.values())
    if not valid:
        return None
    return {v: U.r6(sum(p for a, p in valid.values() if a[v]) / total) for v in cnf.var_names}


def query_variables(cnf: CNF, exact: dict[str, float], sc: dict[str, dict[str, float]], k: int = 8) -> list[str]:
    free = [v for v in cnf.var_names if 0.0 < exact[v] < 1.0]
    spread = {v: max(abs(exact[v] - sc["BP-0"][v]), abs(exact[v] - sc["BP-1"][v]), abs(sc["BP-0"][v] - sc["BP-1"][v]))
              for v in free}
    return sorted(sorted(free, key=lambda v: (-spread[v], label_key(v)))[:k], key=label_key)


# --- builders ---------------------------------------------------------------------------------------


def _sign(x: float) -> int:
    return 0 if abs(x - 0.5) < 1e-9 else (1 if x > 0.5 else -1)


def accept_tree(cnf: CNF, exact: dict[str, float], sc: dict[str, dict[str, float]]) -> list[str]:
    """Variables whose POLARITY sign is opposite to the exact marginal's sign."""
    return [v for v in cnf.var_names if _sign(sc["POLARITY"][v]) * _sign(exact[v]) == -1]


def accept_loopy(cnf: CNF, exact: dict[str, float], sc: dict[str, dict[str, float]]) -> tuple[list[str], list[str]]:
    gap = [v for v in cnf.var_names if abs(sc["BP-inf"][v] - exact[v]) > 0.12]
    flip = [v for v in gap if _sign(sc["BP-inf"][v]) * _sign(exact[v]) == -1]
    return gap, flip


def draw_tree(n: int, split: str, rng) -> SatTask:
    names = U.names_for(n, split, rng)
    cnf = U.named(U.tree_clauses(n, rng), names, rng.permutation(n))
    return SatTask(cnf, (), tuple(names))


def draw_loopy(n: int, alpha: float, lengths: list[int], split: str, rng) -> SatTask:
    names = U.names_for(n, split, rng)
    cnf = U.named(U.random_clauses(n, int(round(alpha * n)), lengths, rng), names)
    return SatTask(cnf, (), tuple(names))


def draw_lift(p: dict[str, Any], split: str, rng) -> tuple[SatTask, SatTask, dict[str, Any]] | None:
    """(F u G, F~, info) over one set of 2 n_F names, or None if F is UNSAT / disconnected or the
    lift is disconnected."""
    nf = p["lift_n"]
    mf = int(round(p["lift_alpha"] * nf))
    f = U.random_clauses(nf, mf, p["lift_lengths"], rng)
    if CC.count_models(CNF(tuple(f"v{i}" for i in range(nf)), tuple(f))) == 0:
        return None
    if not U.connected(CNF(tuple(f"v{i}" for i in range(nf)), tuple(f))):
        return None
    signs = [int(np.sign(l)) for c in f for l in c]
    g_raw = U.random_clauses(nf, mf, p["lift_lengths"], rng)
    perm_signs = [signs[i] for i in rng.permutation(len(signs))]
    k = 0
    g = []
    for c in g_raw:
        g.append(tuple(abs(l) * perm_signs[k + j] for j, l in enumerate(c)))
        k += len(c)
    lifted, bits = U.two_lift(f, nf, rng)
    names = U.names_for(2 * nf, split, rng)
    slots = list(rng.permutation(2 * nf))  # variable k (1..2nf) of both formulas -> names[slots[k-1]]
    fg_clauses = f + [tuple(int(np.sign(l)) * (abs(l) + nf) for l in c) for c in g]
    order = rng.permutation(2 * mf)  # one clause order for each formula (presentation)
    fug = U.named([fg_clauses[i] for i in order], names, np.array(slots))
    ftl = U.named([lifted[i] for i in order], names, np.array(slots))
    if not U.connected(ftl):
        return None
    info = {"n_F": nf, "m_F": mf, "F_names": [names[slots[i]] for i in range(nf)],
            "copy_names": {names[slots[i]]: names[slots[i + nf]] for i in range(nf)},
            "lift_bits": [[int(b) for b in bb] for bb in bits]}
    return SatTask(fug, (), tuple(names)), SatTask(ftl, (), tuple(names)), info


def ground_truth(task: SatTask) -> dict[str, Any]:
    total, marg = U.exact_marginals(task.cnf)
    return {"satisfiable": total > 0, "n_solutions": total, "exact_marginals": {v: U.r6(x) for v, x in marg.items()}}


def item_scores(task: SatTask, gt: dict[str, Any]) -> tuple[dict[str, dict[str, float]], list[str]]:
    walk = run("sat", "WALK-ASSIGN", task, next(dict(p) for lbl, _, p in members() if lbl == "F WALK-200"))
    sc = scores(task.cnf, walk_frequencies(task.cnf, walk.distribution))
    return sc, query_variables(task.cnf, gt["exact_marginals"], sc)


def build_item(task: SatTask, cell: str, gt: dict[str, Any], info: dict[str, Any], bseed: int, tier: str, sid: str,
               base_hash: str, source_hash: str | None, pair_id: str | None = None) -> Any:
    prompt = U.render(task.cnf, allow_unsat=False)
    sc, qv = item_scores(task, gt)
    return make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain="SAT (2/3-CNF)", framing="CNF (E library)",
        prompt=prompt, answer_format=U.SAT_FORMAT, task=task, ground_truth=gt, specs=members(),
        channel=CC.sat_channel(task, gt["n_solutions"]), seed=bseed, tier=tier, generator=__name__,
        base_hash=base_hash, source_hash=source_hash, pair_id=pair_id,
        params={**info, "design_cell": cell, "scores": sc, "query_variables": qv, "forest": U.is_forest(task.cnf),
                "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
        notes="Satisfiable formula; the study samples several solutions and regresses each variable's value "
              "frequency on the stored scores (params.scores, ground_truth.exact_marginals).",
        roles={"EXACT": "The H sampler: every solution equally likely, so value frequencies follow the exact marginals.",
               "E BP-DEC-MAX-inf": "Decimation returns one solution; its values follow BP's biases."},
        cell_note=f"Cell {cell}.",
    )


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    stats = GenStats()
    items: list = []
    attempt = 0
    for kind in ("TREE", "LOOPY", "LIFT"):
        done = 0
        while done < per_cell:
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            U.guard(attempt, p["max_attempts"], stats, f"E5 {kind}")
            rng = rng_for(bseed, "E-E5-calib")
            sid = set_hash(bseed, "E5", kind)
            if kind == "TREE":
                n = p["tree_ns"][done % len(p["tree_ns"])]
                task = draw_tree(n, split, rng)
                pre = M.bp(M.factor_graph(task.cnf), None)  # exact on a tree: a cheap screen before counting
                pol = scores(task.cnf)["POLARITY"]
                screen = [v for i, v in enumerate(task.cnf.var_names) if _sign(pol[v]) * _sign(pre["p_true"][i]) == -1]
                if len(screen) < 2:
                    stats.reject("tree: fewer than 2 POLARITY sign errors")
                    continue
                gt = ground_truth(task)
                bad = accept_tree(task.cnf, gt["exact_marginals"], scores(task.cnf))
                if len(bad) < 2:
                    stats.reject("tree: fewer than 2 POLARITY sign errors")
                    continue
                info = {"n": n, "m": task.cnf.m, "polarity_sign_errors": bad}
                items.append(build_item(task, "TREE", gt, info, bseed, tier, sid, sha(task.content_key()), None))
            elif kind == "LOOPY":
                n = p["loopy_ns"][done % len(p["loopy_ns"])]
                alpha = p["loopy_alphas"][done % len(p["loopy_alphas"])]
                task = draw_loopy(n, alpha, p["loopy_lengths"], split, rng)
                gt = ground_truth(task)
                if not gt["satisfiable"]:
                    stats.reject("loopy: UNSAT")
                    continue
                gap, flip = accept_loopy(task.cnf, gt["exact_marginals"], scores(task.cnf))
                if len(gap) < 3 or not flip:
                    stats.reject("loopy: BP-inf within 0.12 of exact on all but 2 variables, or no sign flip")
                    continue
                info = {"n": n, "m": task.cnf.m, "alpha": alpha, "bp_gap_variables": gap, "bp_sign_flips": flip}
                items.append(build_item(task, "LOOPY", gt, info, bseed, tier, sid, sha(task.content_key()), None))
            else:
                drawn = draw_lift(p, split, rng)
                if drawn is None:
                    stats.reject("lift: F UNSAT or disconnected, or the 2-lift disconnected")
                    continue
                fug, ftl, info = drawn
                if not all(M.bp(M.factor_graph(t.cnf), None)["converged"] for t in (fug, ftl)):
                    stats.reject("lift: BP-inf does not converge (fact 2 holds for the fixed point)")
                    continue
                g1, g2 = ground_truth(fug), ground_truth(ftl)
                if not g1["satisfiable"]:
                    stats.reject("lift: filler G UNSAT")
                    continue
                gaps = {v: abs(g1["exact_marginals"][v] - g2["exact_marginals"][v]) for v in info["F_names"]}
                targets = sorted((v for v, gap in gaps.items() if gap >= 0.15), key=lambda v: (-gaps[v], label_key(v)))
                if len(targets) < 2:
                    stats.reject("lift: fewer than 2 marginal shifts >= 0.15")
                    continue
                info = {**info, "targets": targets[:4], "target_shifts": {v: U.r6(gaps[v]) for v in targets[:4]}}
                h1 = sha(fug.content_key())
                pid = f"E5-lift-{sid}"
                items.append(build_item(fug, "LIFT/F+G", g1, {**info, "n": fug.cnf.n, "m": fug.cnf.m}, bseed, tier,
                                        sid, h1, None, pid))
                items.append(build_item(ftl, "LIFT/F~", g2, {**info, "n": ftl.cnf.n, "m": ftl.cnf.m}, bseed, tier,
                                        sid, h1, h1, pid))
            stats.accepted += 1
            done += 1
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.params["design_cell"]: it for it in items}
    tasks = {c: load_task(it.instance) for c, it in by.items()}
    for c, it in by.items():
        cnf = tasks[c].cnf
        total, marg = U.brute_marginals(cnf)
        if total != it.ground_truth["n_solutions"] or not U.close(marg, it.ground_truth["exact_marginals"], 2e-6):
            errs.append(f"{c}: exact marginals differ from the independent enumeration")
        sc, qv = item_scores(tasks[c], it.ground_truth)
        if sc != it.params["scores"] or qv != it.params["query_variables"]:
            errs.append(f"{c}: stored scores differ from their recomputation")
        if list(cnf.var_names) != sorted(cnf.var_names, key=label_key):
            errs.append(f"{c}: variables not in alphabetical order")
    if set(by) == {"TREE"}:
        it = by["TREE"]
        if not U.is_forest(tasks["TREE"].cnf):
            errs.append("TREE: the factor graph has a cycle")
        if len(accept_tree(tasks["TREE"].cnf, it.ground_truth["exact_marginals"], it.params["scores"])) < 2:
            errs.append("TREE: fewer than 2 POLARITY sign errors")
        bp_inf = it.params["scores"]["BP-inf"]
        if any(abs(bp_inf[v] - it.ground_truth["exact_marginals"][v]) > 2e-6 for v in bp_inf):
            errs.append("TREE: BP-inf is not exact on the tree")
        return errs
    if set(by) == {"LOOPY"}:
        gap, flip = accept_loopy(tasks["LOOPY"].cnf, by["LOOPY"].ground_truth["exact_marginals"], by["LOOPY"].params["scores"])
        if len(gap) < 3 or not flip:
            errs.append("LOOPY: acceptance rule fails")
        return errs
    if set(by) != {"LIFT/F+G", "LIFT/F~"}:
        return errs + [f"set has cells {sorted(by)}"]
    a, b = by["LIFT/F+G"], by["LIFT/F~"]
    ta, tb = tasks["LIFT/F+G"].cnf, tasks["LIFT/F~"].cnf
    if ta.var_names != tb.var_names or ta.m != tb.m:
        errs.append("lift pair: names or clause counts differ")
    na, nb = tokens.count(a.prompt), tokens.count(b.prompt)
    if abs(na - nb) > 0.02 * max(na, nb):
        errs.append(f"lift pair: token counts {na} vs {nb} differ by more than 2%")
    if not U.connected(tb):
        errs.append("lift pair: F~ is disconnected")
    copies = a.params["copy_names"]
    for t in BP_TS:
        s1, s2 = a.params["scores"][f"BP-{_tname(t)}"], b.params["scores"][f"BP-{_tname(t)}"]
        for v, v1 in copies.items():
            if abs(s1[v] - s2[v]) > 1e-6 or abs(s1[v] - s2[v1]) > 1e-6:
                errs.append(f"lift pair: BP-{_tname(t)} differs on {v} / its copies (fact 2)")
                break
    for v in a.params["targets"]:
        if abs(a.ground_truth["exact_marginals"][v] - b.ground_truth["exact_marginals"][v]) < 0.15:
            errs.append(f"lift pair: target {v} moves by less than 0.15")
    if len(a.params["targets"]) < 2:
        errs.append("lift pair: fewer than 2 targets")
    return errs
