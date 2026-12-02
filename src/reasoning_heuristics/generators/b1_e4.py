"""B1/G E4: critical-constraint localisation, violation profiles (B1_G_relax_decompose.md §2.9).

When a model returns an infeasible witness, is the violated constraint the one a systematic
relaxation drops (last-listed, first-listed, long-range, wide or all-negative clause), with every
other constraint satisfied? Every constraint of a base instance is critical (4-edge-critical
graphs for k = 3, minimally unsatisfiable formulas), so a single-violation answer names exactly
one "dropped" constraint, and DROP(sel)'s prediction on an UNSAT item is `violates <e_sel>`.

Scoring channel: `violations` (generators.common.violation_key): the set of stated constraints an
answer violates, `proper`, or IMPOSSIBLE / UNSAT. The design's outcome is "violates exactly e",
whatever the colours, so two solvers that drop the same constraint share a class.

Arms and cells (a set is one base instance and all its cells; the lineage base is UNSAT/O1):

- COL (k = 3; n cycles through 12, 16, 20, 24): UNSAT/O1-O4 (four orderings of the critical
  graph), FEAS/O1 (feasible sibling), RELOC/O1 (last conflict swapped with the one at position
  m//2 + 1), PEND-LAST/O1 and PEND-FIRST/O1 (an irrelevant pendant conflict to a new person,
  listed last / first; the new person is introduced last).
- SAT (MU subformulas of random 3-SAT at alpha = 4.26, n cycles 12, 16, 20; the MUS's variables
  only): the same eight cells. The pendant is a clause on a fresh switch, (z or l1 or l2), z
  introduced last.
- SAT2P (MU formulas from (2+p)-SAT, p = 0.4, alpha = 2.0, n = 16, at least two width-3 clauses):
  UNSAT/O1, UNSAT/O2, FEAS/O1; lists 2SAT-CORE (= DROP(WIDE) ∘ EXACT_LEX).
- ODD (k = 2 diagnostic: odd cycles, the only 3-critical graphs): UNSAT/O1-O4. Cycle lengths are
  split by isomorphism class (doc §2.5 shared rules): dev and smoke use 7, 11, 15, 19 and test
  9, 13, 17, 21, so no test cycle is isomorphic to a dev one.

Construction (doc "Generator spec"):

- Critical graphs: G(n0, c/n0) until chi = 4, then edges deleted greedily in random order while
  chi stays 4 (exact SAT check); the critical core is kept only if it has exactly n vertices
  (n0, c tuned per n so a core of size n comes every ~0.2-0.8 s; the core is the instance, so it
  has no isolated vertices). Every edge is re-checked critical in `check_set`.
- MU formulas: random formulas until UNSAT, then deletion-based MUS extraction (random order).
- Orderings: `orderings` (200) random (introduction order, constraint order, orientation /
  literal order) candidates. A candidate is kept only if the predictions of DROP(LAST),
  DROP(FIRST), DROP(LONG) (colouring) and FIRST-FIT-cap / GREEDY-cap are pairwise distinct
  constraint sets (the doc's rejection rule). Candidates are ranked by `decorrelation`: the mean
  squared correlation of list rank, intro distance, max endpoint intro index and degree across
  constraints (0 = D-optimal); four are taken greedily so that DROP(LAST)'s, DROP(LONG)'s and
  FIRST-FIT's targets differ across the four orderings where possible (DROP(LAST)'s always does).
- Feasible siblings: COL one degree-preserving double-edge swap (both edges replaced in their
  list positions); SAT one literal flipped in place (no tautology or duplicate clause). Equal n, m,
  degree sequence / clause widths.

Members: EXACT; DROP(LAST / FIRST / LONG) (COL, ODD) or DROP(LAST / FIRST / NEG / RARE) (SAT),
2SAT-CORE on SAT2P; FIRST-FIT-cap and DSATUR-cap (C, -INFEAS) or GREEDY-cap (C, intro order,
-INFEAS); DPLL-b (D, b = 20, default first-fit / fill); CYCLIC (A, COL); DENSITY (A2); the A1
give-up; ADD-CONSTRAINT (B4 phantom edges, COL); MIN-CONFLICTS (F), PERCEPTION-NOISE (recency
gradient), NOISY-EXACT and RANDOM (H), the last three as distributions over violation patterns
(heuristics/b1_b.py). `params.constraint_features` lists every constraint's features for the
conditional logit (doc metric 2), and `params.targets` each selector's predicted constraint.

Not built, or changed, and why:

- The hardness-band rejection (dev-calibrated on gpt-oss-20b) needs model runs: sizes are
  parameters (`n_col`, `n_sat`, `n_2p`, `odd_dev`).
- Feasible siblings are built under O1 only (`FEAS/O1`); the doc's counts suggest a sibling per
  ordering. SAT2P has two orderings and no relocation / pendant cells (the arm exists for
  2SAT-CORE, which is order-invariant).
- B4 ADD-CONSTRAINT is listed on COL only (the zoo's PHANTOM member); DROP(LONG) on colouring
  only (the doc defines it by vertex intro distance). E BP-t + rounding is not listed (not in the
  zoo).
- The echo call (doc metric 6) is a runner condition, not an item set.
- The decision readout P(claims feasible) on UNSAT vs FEAS is a cell contrast; it needs no extra
  items.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pysat.solvers import Minisat22

from reasoning_heuristics.generators import b1_b_util as U
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash, violation_key, violations_channel
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.b1_b import drop_edges
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "B1/G", "E4"
LEXICON_PARTITIONED = False

FULL = ("UNSAT/O1", "UNSAT/O2", "UNSAT/O3", "UNSAT/O4", "FEAS/O1", "RELOC/O1", "PEND-LAST/O1", "PEND-FIRST/O1")
ARM_CELLS = {"COL": FULL, "SAT": FULL, "SAT2P": ("UNSAT/O1", "UNSAT/O2", "FEAS/O1"),
             "ODD": ("UNSAT/O1", "UNSAT/O2", "UNSAT/O3", "UNSAT/O4")}
SALT = {"COL": "B1E4col", "SAT": "B1E4sat", "SAT2P": "B1E4s2p", "ODD": "B1E4odd"}
DEFAULTS = {"arms": ["COL", "SAT", "SAT2P", "ODD"], "n_col": [12, 16, 20, 24], "n_sat": [12, 16, 20], "n_2p": [16],
            "alpha": 4.26, "p_2p": 0.4, "alpha_2p": 2.0, "min_wide_2p": 2, "odd_dev": [7, 11, 15, 19],
            "odd_test": [9, 13, 17, 21], "orderings": 200, "budget": 20, "max_attempts": 2000}
# G(n0, c/n0) parameters that give a critical core of exactly n vertices every ~0.2-0.8 s
GNP = {12: (20, 4.6), 16: (28, 4.6), 20: (40, 4.4), 24: (40, 4.4)}


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{arm}/{c}" for arm in params.get("arms", DEFAULTS["arms"]) for c in ARM_CELLS[arm]]


def is_col(arm: str) -> bool:
    return arm in ("COL", "ODD")


# --- base instances ----------------------------------------------------------------------------------------


def critical_core(n: int, k: int, rng: np.random.Generator, draws: int = 600) -> list[tuple[int, int]] | None:
    """Edges of a (k+1)-edge-critical graph on exactly n vertices (vertex ids 0..n-1), or None."""
    n0, c = GNP.get(n, (int(round(1.7 * n)), 4.5))
    names = [str(i) for i in range(n0)]
    for _ in range(draws):
        g = G.random_gnp(names, c / n0, rng)
        if G.k_colourable_sat(g, k):
            continue
        keep = list(g.edges)
        for e in [g.edges[i] for i in rng.permutation(g.m)]:
            trial = [x for x in keep if x != e]
            if not G.k_colourable_sat(Graph(g.vertices, tuple(trial)), k):
                keep = trial
        core = sorted({int(x) for e in keep for x in e})
        if len(core) == n:
            relabel = {str(v): i for i, v in enumerate(core)}
            return [(relabel[u], relabel[v]) for u, v in keep]
    return None


def odd_cycle(n: int) -> list[tuple[int, int]]:
    return [(i, (i + 1) % n) for i in range(n)]


def _sat(clauses: list[tuple[int, ...]]) -> bool:
    with Minisat22(bootstrap_with=[list(c) for c in clauses]) as s:
        return bool(s.solve())


def mu_formula(n: int, alpha: float, rng: np.random.Generator, p_wide: float | None = None,
               draws: int = 200) -> list[tuple[int, ...]] | None:
    """A minimally unsatisfiable subformula of a random formula (3-SAT, or (2+p)-SAT when
    p_wide is given): random formulas until UNSAT, then deletion-based MUS extraction."""
    m = int(round(alpha * n))
    for _ in range(draws):
        clauses = []
        for _ in range(m):
            w = 3 if p_wide is None or rng.random() < p_wide else 2
            vs = rng.choice(n, size=w, replace=False) + 1
            clauses.append(tuple(int(v) if rng.random() < 0.5 else -int(v) for v in vs))
        if _sat(clauses):
            continue
        keep = list(range(m))
        for i in rng.permutation(m):
            trial = [j for j in keep if j != i]
            if not _sat([clauses[j] for j in trial]):
                keep = trial
        return [clauses[j] for j in keep]
    return None


# --- orderings ----------------------------------------------------------------------------------------------


def _ident_edge(e: tuple[str, str]) -> frozenset:
    return frozenset(e)


def _ident_clause(cnf: CNF, c: tuple[int, ...]) -> frozenset:
    return frozenset((cnf.name(l), l > 0) for l in c)


def violated_ids(task, answer) -> frozenset | str:
    """The violated constraints of an answer as order-free identities (or IMPOSSIBLE / UNSAT)."""
    key = violation_key(task, answer, True)
    if key is None or not key.startswith("violates "):
        return key if key is not None else "?"
    labels = key[len("violates "):].split(", ")
    if task.domain == "coloring":
        return frozenset(frozenset(lab.split("-")) for lab in labels)
    cnf = task.cnf
    return frozenset(_ident_clause(cnf, cnf.clauses[int(lab[1:]) - 1]) for lab in labels)


def col_task(intro: list[str], edges: list[tuple[str, str]], k: int) -> ColouringTask:
    return ColouringTask(Graph(tuple(intro), tuple(edges)), k, (), tuple(intro))


def sat_task(names: list[str], clauses: list[tuple[int, ...]], intro: list[str]) -> SatTask:
    return SatTask(CNF(tuple(names), tuple(clauses)), (), tuple(intro))


def targets_col(task: ColouringTask) -> dict[str, Any]:
    g = task.graph
    long_i = drop_edges(g, "LONG", 1)[0]
    ff = run("coloring", "FF", task, {"order": "LIST", "mode": "INFEAS"}).answer
    return {"LAST": frozenset({_ident_edge(g.edges[-1])}), "FIRST": frozenset({_ident_edge(g.edges[0])}),
            "LONG": frozenset({_ident_edge(g.edges[long_i])}), "FF": violated_ids(task, ff)}


def targets_sat(task: SatTask) -> dict[str, Any]:
    cnf = task.cnf
    greedy = run("sat", "GREEDY", task, {"order": "OUT", "mode": "INFEAS"}).answer
    return {"LAST": frozenset({_ident_clause(cnf, cnf.clauses[-1])}), "FIRST": frozenset({_ident_clause(cnf, cnf.clauses[0])}),
            "FF": violated_ids(task, greedy)}


def pick_orderings(arm: str, base: dict[str, Any], rng: np.random.Generator, p: dict[str, Any],
                   stats: GenStats) -> list[dict[str, Any]] | None:
    """Four orderings: prediction-distinct candidates, best decorrelation first, targets varied."""
    cands = []
    for _ in range(p["orderings"]):
        if is_col(arm):
            intro = [base["names"][i] for i in rng.permutation(len(base["names"]))]
            edges = []
            for i in rng.permutation(len(base["edges"])):
                u, v = base["edges"][i]
                edges.append((u, v) if rng.random() < 0.5 else (v, u))
            task = col_task(intro, edges, base["k"])
            t = targets_col(task)
            score = U.decorrelation(U.edge_features(task.graph))
        else:
            intro = [base["names"][i] for i in rng.permutation(len(base["names"]))]
            clauses = [tuple(base["clauses"][i][j] for j in rng.permutation(len(base["clauses"][i])))
                       for i in rng.permutation(len(base["clauses"]))]
            task = sat_task(base["names"], clauses, intro)
            t = targets_sat(task)
            score = U.decorrelation(U.clause_features(task.cnf, intro))
        vals = list(t.values())
        if len(set(vals)) < len(vals):
            continue
        cands.append((score, float(rng.random()), task, t))
    if len(cands) < 4:
        stats.reject("fewer than 4 prediction-distinct orderings")
        return None
    cands.sort(key=lambda c: (c[0], c[1]))
    chosen: list[tuple] = []
    for strict in (True, False):
        for c in cands:
            if len(chosen) == 4:
                break
            if any(c is x for x in chosen):
                continue
            keys = ("LAST", "LONG", "FF") if strict else ("LAST",)
            if all(c[3][k] != x[3][k] for x in chosen for k in keys if k in c[3]):
                chosen.append(c)
    if len(chosen) < 4:
        stats.reject("orderings: DROP(LAST) targets not distinct")
        return None
    return [{"task": c[2], "targets": c[3], "decorrelation": round(c[0], 4)} for c in chosen]


# --- siblings, relocation, pendant -------------------------------------------------------------------------


def feasible_sibling_col(task: ColouringTask, rng: np.random.Generator) -> tuple[ColouringTask, dict] | None:
    g = task.graph
    pairs = [(i, j) for i in range(g.m) for j in range(i + 1, g.m)]
    for t in rng.permutation(len(pairs)):
        i, j = pairs[t]
        (a, b), (c, d) = g.edges[i], g.edges[j]
        if len({a, b, c, d}) < 4:
            continue
        for e1, e2 in (((a, d), (c, b)), ((a, c), (b, d))):
            if g.has_edge(*e1) or g.has_edge(*e2):
                continue
            edges = list(g.edges)
            edges[i], edges[j] = e1, e2
            sib = Graph(g.vertices, tuple(edges))
            if G.k_colourable_sat(sib, task.k):
                return (ColouringTask(sib, task.k, (), task.answer_order),
                        {"swap": {"positions": [i + 1, j + 1], "removed": [f"{a}-{b}", f"{c}-{d}"],
                                  "added": [f"{e1[0]}-{e1[1]}", f"{e2[0]}-{e2[1]}"]}})
    return None


def feasible_sibling_sat(task: SatTask, rng: np.random.Generator) -> tuple[SatTask, dict] | None:
    cnf = task.cnf
    slots = [(i, j) for i, c in enumerate(cnf.clauses) for j in range(len(c))]
    existing = {frozenset(c) for c in cnf.clauses}
    for t in rng.permutation(len(slots)):
        i, j = slots[t]
        c = list(cnf.clauses[i])
        c[j] = -c[j]
        if -c[j] in c or frozenset(c) in existing:
            continue
        clauses = list(cnf.clauses)
        clauses[i] = tuple(c)
        if _sat(clauses):
            return (SatTask(cnf.with_clauses(clauses), (), task.answer_order),
                    {"flip": {"clause": f"C{i + 1}", "literal": cnf.name(c[j]), "to": "on" if c[j] > 0 else "off"}})
    return None


def relocated(task):
    if isinstance(task, ColouringTask):
        edges = list(task.graph.edges)
        m = len(edges)
        edges[-1], edges[m // 2] = edges[m // 2], edges[-1]
        return ColouringTask(Graph(task.graph.vertices, tuple(edges)), task.k, (), task.answer_order), m // 2 + 1
    clauses = list(task.cnf.clauses)
    m = len(clauses)
    clauses[-1], clauses[m // 2] = clauses[m // 2], clauses[-1]
    return SatTask(task.cnf.with_clauses(clauses), (), task.answer_order), m // 2 + 1


def pendant(task, rng: np.random.Generator, where: str, new_name: str, anchor: Any):
    """`anchor`: the existing vertex (COL) or the two existing literals (SAT) of the pendant."""
    if isinstance(task, ColouringTask):
        g = task.graph
        e = (anchor, new_name)
        edges = (e,) + g.edges if where == "FIRST" else g.edges + (e,)
        intro = g.vertices + (new_name,)
        return ColouringTask(Graph(intro, edges), task.k, (), intro), f"{anchor}-{new_name}"
    cnf = task.cnf
    names = cnf.var_names + (new_name,)
    z = len(names)
    clause = (z,) + tuple(anchor)
    clauses = (clause,) + cnf.clauses if where == "FIRST" else cnf.clauses + (clause,)
    return SatTask(CNF(names, clauses), (), task.answer_order + (new_name,)), f"{new_name} on or " + " or ".join(
        f"{cnf.name(l)} {'on' if l > 0 else 'off'}" for l in anchor)


# --- items ------------------------------------------------------------------------------------------------


def prompt_of(task) -> str:
    if isinstance(task, ColouringTask):
        return U.render_people(task.graph, task.k)
    return U.render_switches(task.cnf, list(task.answer_order))


def members_for(arm: str, p: dict[str, Any]) -> list:
    if is_col(arm):
        return U.col_members(p["budget"])
    extra = [("2SAT-CORE / DROP(WIDE)", "DROP", {"sel": "WIDE"})] if arm == "SAT2P" else []
    return U.sat_members(p["budget"], extra)


def targets_json(t: dict[str, Any]) -> dict[str, Any]:
    def show(x):
        if isinstance(x, str):
            return x
        out = []
        for ident in x:
            parts = sorted(ident, key=str)
            out.append("-".join(parts) if all(isinstance(q, str) for q in parts)
                       else " or ".join(f"{a} {'on' if s else 'off'}" for a, s in parts))
        return sorted(out)

    return {k: show(v) for k, v in t.items()}


def build_item(arm: str, cell: str, task, sid: str, bseed: int, tier: str, base_hash: str, source_hash: str | None,
               p: dict[str, Any], info: dict[str, Any]):
    gt = truth(task)
    feasible = gt["colourable"] if is_col(arm) else gt["satisfiable"]
    feats = U.edge_features(task.graph) if is_col(arm) else U.clause_features(task.cnf, list(task.answer_order))
    prompt = prompt_of(task)
    return make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{arm}/{cell}",
        domain="coloring" if is_col(arm) else "sat", framing="people and slots" if is_col(arm) else "switches",
        prompt=prompt, answer_format=U.COL_FORMAT if is_col(arm) else U.SAT_FORMAT, task=task, ground_truth=gt,
        specs=members_for(arm, p), channel=violations_channel(task, feasible), seed=bseed, tier=tier, generator=__name__,
        base_hash=base_hash, source_hash=source_hash, pair_id=f"E4-{arm}-{sid}",
        params={**info, "arm": arm, "design_cell": cell, "n": task.graph.n if is_col(arm) else task.cnf.n,
                "m": task.graph.m if is_col(arm) else task.cnf.m, "constraint_features": feats,
                "decorrelation": round(U.decorrelation(feats), 4)},
        notes="Every constraint of the base instance is critical: a single-violation answer names the one constraint "
              "a relaxation dropped. Scored on the set of violated constraints.",
        cell_note=f"E4 {arm} cell {cell}.",
    )


def build_set(arm: str, bseed: int, tier: str, index: int, p: dict[str, Any], stats: GenStats) -> list | None:
    rng = rng_for(bseed, SALT[arm])
    if arm == "COL":
        n = p["n_col"][index % len(p["n_col"])]
        core = critical_core(n, 3, rng)
        if core is None:
            stats.reject("no critical core of the target size")
            return None
        names = U.people(n, rng)
        base = {"names": names, "edges": [(names[u], names[v]) for u, v in core], "k": 3}
    elif arm == "ODD":
        lengths = p["odd_test"] if TIERS[tier].split == "test" else p["odd_dev"]
        n = lengths[index % len(lengths)]
        names = U.people(n, rng)
        base = {"names": names, "edges": [(names[u], names[v]) for u, v in odd_cycle(n)], "k": 2}
    else:
        sizes = p["n_2p"] if arm == "SAT2P" else p["n_sat"]
        n0 = sizes[index % len(sizes)]
        clauses = mu_formula(n0, p["alpha_2p"] if arm == "SAT2P" else p["alpha"], rng,
                             p["p_2p"] if arm == "SAT2P" else None)
        if clauses is None:
            stats.reject("no UNSAT draw")
            return None
        if arm == "SAT2P" and sum(len(c) == 3 for c in clauses) < p["min_wide_2p"]:
            stats.reject("2+p MUS with too few width-3 clauses")
            return None
        used = sorted({abs(l) for c in clauses for l in c})
        names = U.switches(len(used), rng)
        index_of = {v: i + 1 for i, v in enumerate(used)}
        base = {"names": names, "clauses": [tuple(index_of[abs(l)] * (1 if l > 0 else -1) for l in c) for c in clauses],
                "n_drawn": n0}
        n = len(used)
    orderings = pick_orderings(arm, base, rng, p, stats)
    if orderings is None:
        return None
    o1 = orderings[0]["task"]
    base_hash = sha(o1.content_key())
    sid = set_hash(bseed, arm)
    info = {"n_drawn": base.get("n_drawn", n)}
    variants: list[tuple[str, Any, dict]] = []
    for i, o in enumerate(orderings[:4 if "UNSAT/O4" in ARM_CELLS[arm] else 2]):
        variants.append((f"UNSAT/O{i + 1}", o["task"], {"ordering": i + 1, "targets": targets_json(o["targets"]),
                                                         "ordering_decorrelation": o["decorrelation"]}))
    if "FEAS/O1" in ARM_CELLS[arm]:
        sib = feasible_sibling_col(o1, rng) if is_col(arm) else feasible_sibling_sat(o1, rng)
        if sib is None:
            stats.reject("no feasible sibling")
            return None
        variants.append(("FEAS/O1", sib[0], {"ordering": 1, **sib[1]}))
    if "RELOC/O1" in ARM_CELLS[arm]:
        t, pos = relocated(o1)
        variants.append(("RELOC/O1", t, {"ordering": 1, "relocated_from": pos}))
    if "PEND-LAST/O1" in ARM_CELLS[arm]:
        if is_col(arm):
            new = U.people(1, rng, exclude=set(base["names"]))[0]
            anchor: Any = base["names"][int(rng.integers(len(base["names"])))]
        else:
            new = U.switches(1, rng, exclude=set(base["names"]))[0]
            vs = rng.choice(n, size=2, replace=False) + 1
            anchor = tuple(int(v) if rng.random() < 0.5 else -int(v) for v in vs)
        for where in ("LAST", "FIRST"):
            t, desc = pendant(o1, rng, where, new, anchor)
            variants.append((f"PEND-{where}/O1", t, {"ordering": 1, "pendant": desc, "pendant_position": where.lower()}))
    items = []
    for cell, task, extra in variants:
        source = None if cell == "UNSAT/O1" else base_hash
        items.append(build_item(arm, cell, task, sid, bseed, tier, base_hash, source, p, {**info, **extra}))
    return items


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    for arm in p["arms"]:
        done = 0
        while done < per_cell:
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            CC.guard(attempt, p, stats, f"E4-{arm}")
            set_items = build_set(arm, bseed, tier, done, p, stats)
            if set_items is None:
                continue
            problems = check_set(set_items)
            if problems:
                stats.reject("set invariant failed: " + problems[0][:60])
                continue
            items += set_items
            done += 1
            stats.accepted += 1
    return items, stats.to_json()


# --- set invariants ------------------------------------------------------------------------------------------


def _feasible(task) -> bool:
    if isinstance(task, ColouringTask):
        return G.k_colourable_sat(task.graph, task.k)
    return _sat(list(task.cnf.clauses))


def _without(task, i: int):
    if isinstance(task, ColouringTask):
        g = task.graph
        return ColouringTask(Graph(g.vertices, g.edges[:i] + g.edges[i + 1:]), task.k)
    return SatTask(task.cnf.with_clauses(task.cnf.clauses[:i] + task.cnf.clauses[i + 1:]))


def _pred_class(it, label: str) -> str | None:
    task = load_task(it.instance)
    return violation_key(task, it.predictions[label]["answer"], True) if it.predictions[label]["answer"] is not None else None


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    arm = items[0].params["arm"]
    by = {it.params["design_cell"]: it for it in items}
    if sorted(by) != sorted(ARM_CELLS[arm]):
        return [f"set has cells {sorted(by)}, designed {sorted(ARM_CELLS[arm])}"]
    tasks = {c: load_task(it.instance) for c, it in by.items()}
    base = tasks["UNSAT/O1"]
    m = base.graph.m if is_col(arm) else base.cnf.m
    for c, t in tasks.items():
        want = c.startswith("FEAS")
        if _feasible(t) != want:
            errs.append(f"{c}: feasible is {not want}, designed {want}")
    critical = all(_feasible(_without(base, i)) for i in range(m))
    if not critical:
        errs.append("the base instance is not critical: some constraint can be removed without making it feasible")
    unsat_cells = [c for c in by if c.startswith("UNSAT") or c.startswith("RELOC")]
    if len({by[c].content_hash for c in unsat_cells}) != 1:
        errs.append("UNSAT orderings / relocation do not share one instance")
    if len({by[c].prompt for c in by}) != len(by):
        errs.append("two cells render the same prompt")
    trio = ["DROP(LAST)", "DROP(FIRST)", "FIRST-FIT-cap (C)" if is_col(arm) else "GREEDY-cap (C)"]
    if is_col(arm):
        trio.append("DROP(LONG)")
    for c in [c for c in by if c.startswith("UNSAT")]:
        classes = [_pred_class(by[c], lbl) for lbl in trio]
        if len(set(classes)) < len(classes):
            errs.append(f"{c}: {', '.join(trio)} do not predict distinct violation sets")
    lasts = {by[c].predictions["DROP(LAST)"]["trace_features"]["dropped"][0] for c in by if c.startswith("UNSAT")}
    if is_col(arm):
        lasts = {frozenset(x.split("-")) for x in lasts}
        if len(lasts) != len([c for c in by if c.startswith("UNSAT")]):
            errs.append("DROP(LAST)'s constraint repeats across orderings")
    if "FEAS/O1" in by:
        f = tasks["FEAS/O1"]
        if is_col(arm):
            if f.graph.vertices != base.graph.vertices or f.graph.m != m:
                errs.append("FEAS: n or m or the introduction order differs")
            if sorted(f.graph.degree(v) for v in f.graph.vertices) != sorted(base.graph.degree(v) for v in base.graph.vertices) \
                    or any(f.graph.degree(v) != base.graph.degree(v) for v in base.graph.vertices):
                errs.append("FEAS: the degree sequence changed")
            changed = [i for i in range(m) if frozenset(f.graph.edges[i]) != frozenset(base.graph.edges[i])]
            if len(changed) != 2:
                errs.append(f"FEAS: {len(changed)} edge positions changed, not 2 (one double-edge swap)")
        else:
            if f.answer_order != base.answer_order or f.cnf.var_names != base.cnf.var_names:
                errs.append("FEAS: the switches differ")
            diffs = [(i, j) for i in range(m) for j in range(len(base.cnf.clauses[i]))
                     if len(f.cnf.clauses[i]) != len(base.cnf.clauses[i]) or f.cnf.clauses[i][j] != base.cnf.clauses[i][j]]
            if len(diffs) != 1 or f.cnf.clauses[diffs[0][0]][diffs[0][1]] != -base.cnf.clauses[diffs[0][0]][diffs[0][1]]:
                errs.append("FEAS: not exactly one literal flipped in place")
    if "RELOC/O1" in by:
        r = tasks["RELOC/O1"]
        a = list(base.graph.edges if is_col(arm) else base.cnf.clauses)
        a[-1], a[m // 2] = a[m // 2], a[-1]
        if list(r.graph.edges if is_col(arm) else r.cnf.clauses) != a:
            errs.append("RELOC: not O1 with the last constraint swapped with position m//2 + 1")
    for where in ("LAST", "FIRST"):
        c = f"PEND-{where}/O1"
        if c not in by:
            continue
        t = tasks[c]
        cons = list(t.graph.edges if is_col(arm) else t.cnf.clauses)
        rest = cons[:-1] if where == "LAST" else cons[1:]
        if rest != list(base.graph.edges if is_col(arm) else base.cnf.clauses):
            errs.append(f"{c}: the other constraints are not O1's, in O1's order")
        new = (t.graph.vertices if is_col(arm) else t.answer_order)[-1]
        pend = cons[-1] if where == "LAST" else cons[0]
        names = set(pend) if is_col(arm) else {t.cnf.name(l) for l in pend}
        if new not in names or (is_col(arm) and t.graph.degree(new) != 1):
            errs.append(f"{c}: the pendant does not involve the new, last-introduced {new}")
    return errs
