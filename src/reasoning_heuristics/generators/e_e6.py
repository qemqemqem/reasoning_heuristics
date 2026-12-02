"""E E6: decimation, does an early commitment shape later ones as BP-DEC predicts? (DEC; E §2.8
E6, §2.13 E6).

A satisfiable factor-graph tree (clause lengths uniform over {2, 3}; n = 20 by default, the full
study's 30 by parameter) whose answer lists the variables alphabetically, so the first emitted
value is the alphabetically first variable x1. Names are assigned so that x1 has degree >= 3, is
free (both values extend to solutions), and flipping it in the stand-in free run (BP-DEC-OUT-∞'s
answer, the library's stand-in) leaves that assignment valid, the doc's rule that keeps every
teacher-forced prefix consistent. A set is kept only when each Δ class (distance 1, distance >= 2
open, distance >= 2 blocked) holds at least `min_per_class` (2) later variables.

Cells (one set per tree):

- `FREE`: the free run, a plain prompt (the base item).
- `ASW` and `FLIP` (E6a): the same prompt with the assistant's answer forced to start with x1's
  value as the stand-in wrote it / flipped (`params.forced_prefix`, appended after the prompt by a
  runner that can prefill). Each member's prediction is its continuation: decimation (BP-DEC-OUT-t,
  t ∈ {1, 2, ∞}) and greedy (C1, answer order) commit x1 and continue from it; one-pass BP-t+round
  ignores its own output and keeps its picks; DPLL (D, answer order) propagates from it; EXACT is
  uniform over the completions (the exact conditional sampler). `params.thinking_prefix` holds the
  E6b form of the same commitment ("<think>\\nI need a satisfying assignment. Let me start with x1:
  I'll set x1 = True.") for a trace-prefill runner.

`FLIP.params.teacher_forced` is the doc's E6a readout for the stand-in free run: for every later
variable j, its distance from x1, its path status (open: every intermediate on the tree path is
emitted after j; blocked: some intermediate is emitted before j and held at its free-run value),
and each theory's predicted shift Δ_j = P(j = True | x1 flipped, prefix) − P(j = True | x1 as
written, prefix) for BP-DEC-OUT-t (BP-t marginals), the exact conditional, myopic GREEDY (its 0/1
choice) and one-pass BP+round (0). `teacher_forced_deltas` recomputes it for a model's own free
run. `class_means` summarises it by (distance 1, distance >= 2 open, distance >= 2 blocked).

Readings and deviations:

- **α.** §2.13 asks for a tree with α ≈ 2.5; a factor-graph tree with clause lengths {2, 3} has
  α ≈ 0.7 (n − 1 = Σ(|a| − 1)), as the library's example (n = 10, m = 7) has. The tree is built.
- **Forced-prefix items are specs.** The repo's runner sends plain prompts, so `ASW` and `FLIP` use
  the answer format `sat_json (forced prefix: params.forced_prefix)`, which the scorer reports as
  unsupported (as it does A/H E8's forced specs) until a prefill runner exists. `FREE` runs now.
- **E6b on loopy formulas** (n = 30, α = 3.3, a model's own base trace) is not built: its prefix is
  cut from the model's base trace. The synthetic prefix here is the library's stand-in.
"""

from __future__ import annotations

from collections import deque
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators import mp_b_util as U
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import mp_b as M
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.sat import greedy_run
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.coloring.graph import label_key
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for

VERTICAL, EVAL_ID = "E", "E6"
LEXICON_PARTITIONED = False
CELLS = ("FREE", "ASW", "FLIP")
DEFAULTS = {"n": 20, "lengths": [2, 3], "min_degree": 3, "min_per_class": 2, "max_attempts": 20_000}
FORCED_FORMAT = "sat_json (forced prefix: params.forced_prefix)"
TS = (1, 2, None)


def cells(params: dict[str, Any]) -> list[str]:
    return list(CELLS)


def members() -> list[tuple[str, str, dict[str, Any]]]:
    return [
        ("E BP-DEC-OUT-1", "BP-DEC", {"rule": "OUT", "t": 1}),
        ("E BP-DEC-OUT-2", "BP-DEC", {"rule": "OUT", "t": 2}),
        ("E BP-DEC-OUT-inf", "BP-DEC", {"rule": "OUT", "t": None}),
        ("E BP-DEC-MAX-inf", "BP-DEC", {"rule": "MAX", "t": None}),
        ("E BP-1+round (one pass)", "BP+ROUND", {"t": 1, "condition": False}),
        ("E BP-inf+round (one pass)", "BP+ROUND", {"t": None, "condition": False}),
        ("C1 GREEDY-OUT", "GREEDY", {"order": "OUT", "mode": "ABORT"}),
        ("D DPLL-OUT", "SEARCH", {"b": None, "order": "INDEX", "value": "TRUE"}),
        ("EXACT", "EXACT", {}),
        ("H RANDOM", "RANDOM-ASSIGN", {}),
    ]


# --- the tree's geometry --------------------------------------------------------------------------


def interaction_paths(cnf: CNF, src: str) -> dict[str, list[str]]:
    """Shortest interaction-graph path from src to every variable (unique on a tree factor graph)."""
    nb: dict[str, set[str]] = {v: set() for v in cnf.var_names}
    for c in cnf.clauses:
        vs = [cnf.name(l) for l in c]
        for a in vs:
            nb[a].update(x for x in vs if x != a)
    prev = {src: None}
    q = deque([src])
    while q:
        x = q.popleft()
        for y in sorted(nb[x], key=label_key):
            if y not in prev:
                prev[y] = x
                q.append(y)
    out = {}
    for v in prev:
        path = [v]
        while prev[path[-1]] is not None:
            path.append(prev[path[-1]])
        out[v] = path[::-1]
    return out


def _bp_p(cnf: CNF, t: int | None, fixed: dict[str, bool], v: str) -> float:
    r = M.bp(M.factor_graph(cnf), t, {cnf.index(k): b for k, b in fixed.items()})
    return float(r["p_true"][cnf.index(v) - 1])


def _exact_p(cnf: CNF, fixed: dict[str, bool], v: str, counter=None) -> float:
    count = counter or CC.count_models
    total = count(cnf, fixed)
    return count(cnf, {**fixed, v: True}) / total


def _greedy_choice(cnf: CNF, fixed: dict[str, bool], v: str) -> int:
    start = {cnf.index(k): b for k, b in fixed.items()}
    values, _ = greedy_run(cnf, [cnf.index(v)], start, "CONTINUE")
    return int(values[cnf.index(v)])


def teacher_forced_deltas(cnf: CNF, x1: str, asw: bool, free_run: dict[str, bool], counter=None) -> list[dict[str, Any]]:
    """The E6a readout (E §2.8): for each later variable j in the answer order, with every variable
    emitted between x1 and j held at its free-run value, each theory's P(j = True) with x1 flipped
    minus with x1 as written."""
    order = sorted(cnf.var_names, key=label_key)
    if order[0] != x1:
        raise ValueError("x1 must be first in the answer order")
    paths = interaction_paths(cnf, x1)
    pos = {v: i for i, v in enumerate(order)}
    rows = []
    for j in order[1:]:
        prefix = {v: free_run[v] for v in order[1:pos[j]]}
        fa, ff = {x1: asw, **prefix}, {x1: not asw, **prefix}
        path = paths[j]
        inter = path[1:-1]
        status = "blocked" if any(pos[w] < pos[j] for w in inter) else "open"
        delta = {f"BP-DEC-OUT-{'inf' if t is None else t}": U.r6(_bp_p(cnf, t, ff, j) - _bp_p(cnf, t, fa, j)) for t in TS}
        delta["exact-conditional"] = U.r6(_exact_p(cnf, ff, j, counter) - _exact_p(cnf, fa, j, counter))
        delta["GREEDY (myopic)"] = _greedy_choice(cnf, ff, j) - _greedy_choice(cnf, fa, j)
        delta["BP+round (one pass)"] = 0.0
        rows.append({"variable": j, "dist": len(path) - 1, "path": status, "delta": delta})
    return rows


def class_means(rows: list[dict[str, Any]]) -> dict[str, dict[str, float | None]]:
    """Mean |Δ| per theory in the classes dist 1, dist >= 2 open, dist >= 2 blocked."""
    classes = {"dist 1": [r for r in rows if r["dist"] == 1],
               "dist >= 2 open": [r for r in rows if r["dist"] >= 2 and r["path"] == "open"],
               "dist >= 2 blocked": [r for r in rows if r["dist"] >= 2 and r["path"] == "blocked"]}
    theories = list(rows[0]["delta"]) if rows else []
    out: dict[str, dict[str, float | None]] = {}
    for th in theories:
        out[th] = {}
        for c, rs in classes.items():
            acc = 0.0
            for r in rs:
                acc = acc + abs(r["delta"][th])
            out[th][c] = U.r6(acc / len(rs)) if rs else None
    out["_counts"] = {c: len(rs) for c, rs in classes.items()}
    return out


# --- building --------------------------------------------------------------------------------------


def forced_prefix(x1: str, value: bool) -> str:
    return '{"satisfiable": true, "assignment": {"' + x1 + '": ' + ("true" if value else "false") + ', "'


def thinking_prefix(x1: str, value: bool) -> str:
    return f"<think>\nI need a satisfying assignment. Let me start with {x1}: I'll set {x1} = {'True' if value else 'False'}."


def draw(p: dict[str, Any], split: str, rng, stats: GenStats) -> tuple[SatTask, str, bool, dict[str, bool]] | None:
    """A tree with names assigned so that x1 (alphabetically first) meets E6's rules, the stand-in
    free run and x1's written value; None if no candidate qualifies."""
    n = p["n"]
    raw = U.tree_clauses(n, rng, tuple(p["lengths"]))
    tmp = CNF(tuple(f"v{i}" for i in range(n)), tuple(raw))
    if CC.count_models(tmp) == 0:
        stats.reject("tree UNSAT")
        return None
    fg = M.factor_graph(tmp)
    cands = [v for v in range(n) if fg.deg[v] >= p["min_degree"]]
    if not cands:
        stats.reject(f"no variable of degree >= {p['min_degree']}")
        return None
    names = U.names_for(n, split, rng)
    for x in rng.permutation(cands):
        x = int(x)
        others = [v for v in range(n) if v != x]
        perm = np.empty(n, int)
        perm[x] = 0
        perm[others] = 1 + rng.permutation(n - 1)
        cnf = U.named(raw, names, perm)
        x1 = names[0]
        marg = U.exact_marginals(cnf)[1][x1]
        if not 0.0 < marg < 1.0:
            stats.reject("x1 not free (backbone)")
            continue
        task = SatTask(cnf, (), tuple(names))
        free_run = run("sat", "BP-DEC", task, {"rule": "OUT", "t": None}).answer
        if isinstance(free_run, str):
            stats.reject("stand-in free run failed")
            continue
        if not S.satisfies(cnf, {**free_run, x1: not free_run[x1]}):
            stats.reject("flipping x1 in the stand-in breaks it")
            continue
        return task, x1, free_run[x1], free_run
    return None


def ground_truth(task: SatTask) -> dict[str, Any]:
    gt: dict[str, Any] = {"satisfiable": True}
    n = CC.count_models(task.cnf, task.fixed_dict())
    gt["n_completions" if task.fixed else "n_solutions"] = n
    if not task.fixed:
        gt["exact_marginals"] = {v: U.r6(x) for v, x in U.exact_marginals(task.cnf)[1].items()}
    return gt


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    stats = GenStats()
    items: list = []
    attempt = 0
    while stats.accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        U.guard(attempt, p["max_attempts"], stats, "E6")
        rng = rng_for(bseed, "E-E6-decim")
        drawn = draw(p, split, rng, stats)
        if drawn is None:
            continue
        task, x1, asw, free_run = drawn
        rows = teacher_forced_deltas(task.cnf, x1, asw, free_run)
        counts = class_means(rows)["_counts"]
        if min(counts.values()) < p["min_per_class"]:
            stats.reject(f"fewer than {p['min_per_class']} later variables in a class (dist 1 / open / blocked)")
            continue
        sid = set_hash(bseed, "E6")
        base_hash = sha(task.content_key())
        info = {"n": task.cnf.n, "m": task.cnf.m, "x1": x1, "x1_degree": int(M.factor_graph(task.cnf).deg[0]),
                "stand_in_free_run": free_run, "as_written": asw}
        prompt = U.render(task.cnf, allow_unsat=False)
        for cell, t, fmt, extra in (
            ("FREE", task, U.SAT_FORMAT, {}),
            ("ASW", SatTask(task.cnf, ((x1, asw),), task.answer_order), FORCED_FORMAT,
             {"forced_prefix": forced_prefix(x1, asw), "thinking_prefix": thinking_prefix(x1, asw)}),
            ("FLIP", SatTask(task.cnf, ((x1, not asw),), task.answer_order), FORCED_FORMAT,
             {"forced_prefix": forced_prefix(x1, not asw), "thinking_prefix": thinking_prefix(x1, not asw),
              "teacher_forced": rows, "class_means": class_means(rows)}),
        ):
            gt = ground_truth(t)
            n_sol = gt.get("n_completions", gt.get("n_solutions"))
            items.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain="SAT (2/3-CNF, tree)",
                framing="CNF (E library)" + ("" if cell == "FREE" else "; forced answer prefix"), prompt=prompt,
                answer_format=fmt, task=t, ground_truth=gt, specs=members(), channel=CC.sat_channel(t, n_sol),
                seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
                source_hash=None if cell == "FREE" else base_hash, pair_id=f"E6-{sid}",
                params={**info, "design_cell": cell, **extra, "prompt_tokens": tokens.count(prompt),
                        "tokenizer_proxy": tokens.PROXY_NAME},
                notes="E6: the answer's first value is x1; ASW / FLIP force it (as written / flipped) and read the "
                      "continuation. The instance's fixed value is that committed first value.",
                roles={"E BP-DEC-OUT-inf": "Decimation in the answer order: later values follow the committed x1 "
                                           "through uncommitted neighbours.",
                       "E BP-inf+round (one pass)": "One-pass BP ignores its own output: later values do not move.",
                       "C1 GREEDY-OUT": "Greedy reacts to x1 only through clauses it shares with x1."},
                cell_note=f"Cell {cell}; x1 = {x1}.",
            ))
        stats.accepted += 1
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.params["design_cell"]: it for it in items}
    if sorted(by) != sorted(CELLS):
        return [f"set has cells {sorted(by)}"]
    tasks = {c: load_task(it.instance) for c, it in by.items()}
    cnf = tasks["FREE"].cnf
    if any(t.cnf != cnf for t in tasks.values()):
        errs.append("the three items do not share one formula")
    if not (U.is_forest(cnf) and U.connected(cnf)):
        errs.append("the factor graph is not a tree")
    free = by["FREE"]
    x1, asw = free.params["x1"], free.params["as_written"]
    order = sorted(cnf.var_names, key=label_key)
    if order[0] != x1 or list(tasks["FREE"].answer_order) != order:
        errs.append("x1 is not first in the alphabetical answer order")
    if M.factor_graph(cnf).deg[cnf.index(x1) - 1] < 3:
        errs.append("x1 has degree < 3")
    if tasks["ASW"].fixed != ((x1, asw),) or tasks["FLIP"].fixed != ((x1, not asw),):
        errs.append("ASW / FLIP do not commit x1 as written / flipped")
    total, marg = U.brute_marginals(cnf)
    if total != free.ground_truth["n_solutions"] or not U.close(marg, free.ground_truth["exact_marginals"], 2e-6):
        errs.append("exact marginals differ from the independent enumeration")
    if not 0.0 < marg[x1] < 1.0:
        errs.append("x1 is not free")
    stand_in = free.predictions["E BP-DEC-OUT-inf"]["answer"]
    if stand_in != free.params["stand_in_free_run"] or stand_in[x1] != asw:
        errs.append("the stand-in free run is not BP-DEC-OUT-inf's answer")
    elif not S.satisfies(cnf, {**stand_in, x1: not asw}):
        errs.append("flipping x1 in the stand-in breaks it")
    flip = by["FLIP"]
    if flip.params["forced_prefix"] != forced_prefix(x1, not asw) or by["ASW"].params["forced_prefix"] != forced_prefix(x1, asw):
        errs.append("forced prefixes do not match the committed values")

    rows = teacher_forced_deltas(cnf, x1, asw, stand_in, counter=U.SolutionTable(cnf).count)
    if rows != flip.params["teacher_forced"] or class_means(rows) != flip.params["class_means"]:
        errs.append("the teacher-forced table differs from its recomputation (exact part by enumeration)")
    if min(class_means(rows)["_counts"].values()) < 2:
        errs.append("a Δ class has fewer than 2 later variables")
    for r in rows:
        if r["path"] == "blocked" and abs(r["delta"]["exact-conditional"]) > 1e-9:
            errs.append(f"{r['variable']}: blocked on a tree but the exact conditional shift is not 0")
            break
    return errs
