"""D/F E6: violation profiles. Where do wrong assignments come from? (D/F §2.7 E6, §2.9 E6.)

E6 analyses the infeasible answers that E1-E5 and E7 produce; its own items are two sets.

COL (the dedicated E6-COL set): 3-colouring items at the measured 50%-colourability density,
n in {20, 30}, answer then edge echo. Cells COL/n{20,30}/{COLOURABLE,UNCOLOURABLE}; each item is
its own base. Density: G(n, m) with m = 40 at n = 20 and m = 62 at n = 30, where 300 draws gave
P(3-colourable) = 0.49 and about 0.5 (measured for this module). The doc's "70% colourable" is a
mix the study sets by allocating items to the two cells; per_cell is the same in each cell here.
Members: EXACT (any proper 3-colouring, as partitions); FIRST-FIT in listing order (-ABORT, and
-INFEAS: a stuck vertex takes its least-conflicted colour, a C dead end); DSATUR (-INFEAS);
D = colouring DPLL-b (forward checking, DSATUR order) complete, and with b = 8 nodes and the FILL
default (first-fit completion of the last conflict-free state, D-FILL); F = MIN-CONFLICTS from a
FIRST-FIT start and from a random start (k = n moves, 100 runs, near-miss colourings);
NOISY-EXACT; PERCEPTION-NOISE (exact on a graph read with dropped or invented edges: a decision);
RANDOM (uniform colouring); ALWAYS-IMPOSSIBLE (A1). The edge echo is not scored by the scorer:
`parse_echo` reads it from the response and reports the echoed, missing and invented edges and
whether each violated edge of the answer is missing from the echo (the perception signature).

VER (E6-VER verification probes, §2.9 E6): a random 3-SAT formula (n = 14, m = 60, satisfiable)
with "Here is an assignment: ..." and the question "which clauses does it fail to satisfy?",
answered `{"violated": [...]}` (a new parser in evals/scoring.py, `violated_json`). In the study
each model is probed with its own wrong answers (`probe_item(source_item, assignment)` builds that
probe from any D/F SAT item); here the assignments under test come from the reference members on
the same formula, one per cell, like the library's E6.1 / E6.2:
  VER/WALK        the modal failure of WALK-k (k = n, 200 runs, random start);
  VER/D-FILL      DPLL-b[MOMS, MAJ] stopped at b = N / 2 nodes with the FILL default;
  VER/C           C-UC/CONT[MENTION, MAJ] (or C-GREEDY when C-UC succeeds);
  VER/PERCEPTION  a misread sign: the first (clause c, literal) whose sign flip gives a formula with a
                  solution that violates c (MiniSat's model);
  VER/NE          an overlooked clause: the first clause other than c such that the formula without it
                  has a solution violating it (MiniSat's model). Overlooking c itself has the same
                  answer set as misreading it (the library notes the first slip coincides with the
                  first misreading), so NE takes the next clause;
  VER/POLARITY    the POLARITY assignment;
  VER/CONTROL     a satisfying assignment (the correct answer is the empty list), the set's base.
A formula is kept when the six source assignments are infeasible and pairwise different.
Members on a probe: VERIFY (checks every clause: the source was a procedural error, F, D-FILL, C,
NE or POLARITY, and the violation is found on re-check), VERIFY-MISREAD (the source misread the
formula and still reads it that way: it reports no violated clause), VERIFY-GUESS (names one clause
at random). Every probe records the violation profile of its assignment (`violation_profile`):
V, H (Hamming distance to the nearest solution, by enumeration), LM0, tail concentration under
MENTION and INDEX, the frustration log-likelihood ratio (200 WalkSAT runs), the violated clauses'
prompt positions.

Readings and deviations:
- E6 has no generated set for the E1-E5/E7 answers themselves: those are model outputs, which
  `violation_profile` classifies, and `probe_item` turns into probes.
- Tail concentration uses the static primary orders (MENTION, INDEX); MOMS is dynamic, so its
  "first half" depends on the run.
- The NE slip and the PERCEPTION misreading are deterministic picks (the first qualifying literal,
  then the first other clause), so the two probes violate different clauses.
- The colouring answer JSON uses the repo's `col_json` keys with the colouring under "colouring"
  (`{"possible": true, "colouring": {"v1": 2, ...}, "edges": ["v1-v2", ...]}`).
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_b_util as U
from reasoning_heuristics.generators.c_common import colouring_channel
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash, witness_channel
from reasoning_heuristics.heuristics import df_b as B
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.sat import walk_run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E6"
LEXICON_PARTITIONED = False
COL_FORMAT = "col_json"
VER_FORMAT = "violated_json"
SOURCES = ["WALK", "D-FILL", "C", "NE", "PERCEPTION", "POLARITY"]
DEFAULTS = {"parts": ["COL", "VER"], "col_sizes": {"20": 40, "30": 62}, "n_ver": 14, "m_ver": 60, "walk_runs": 100,
            "profile_runs": 200, "max_attempts": 20_000, "max_partitions": 500_000}


def cells(params: dict[str, Any]) -> list[str]:
    parts = params.get("parts", DEFAULTS["parts"])
    out = []
    if "COL" in parts:
        out += [f"COL/n{n}/{c}" for n in params.get("col_sizes", DEFAULTS["col_sizes"]) for c in ("COLOURABLE", "UNCOLOURABLE")]
    if "VER" in parts:
        out += [f"VER/{s}" for s in SOURCES + ["CONTROL"]]
    return out


# --- violation profiles (the E6 statistics of one wrong answer) ------------------------------------------


def breaks(cnf: CNF, vals: dict[int, bool], u: int) -> int:
    """Clauses satisfied now that flipping u would falsify."""
    out = 0
    for c in cnf.clauses:
        true = [l for l in c if B.lit_true(l, vals)]
        if len(true) == 1 and abs(true[0]) == u:
            out += 1
    return out


def leftover_distribution(cnf: CNF, runs: int, seed: int = 0) -> Counter:
    """How often each clause (0-based) is left violated at the end of a failed WalkSAT run (k = n)."""
    rng = np.random.default_rng(seed)
    left: Counter = Counter()
    for _ in range(runs):
        vals = {v: bool(rng.integers(2)) for v in range(1, cnf.n + 1)}
        final, _ = walk_run(cnf, vals, cnf.n, 0.5, "RANDOM", rng)
        left.update(B.falsified(cnf, final))
    return left


def violation_profile(cnf: CNF, assignment: dict[str, bool], runs: int = 200) -> dict[str, Any]:
    """E6's statistics of an assignment (D/F §2.7 E6): V, H, LM0, tail concentration under MENTION
    and INDEX, the frustration log-likelihood ratio, and the violated clauses' prompt positions."""
    vals = {cnf.index(k): v for k, v in assignment.items()}
    bad = B.falsified(cnf, vals)
    sols = S.all_solutions(cnf)
    used = cnf.used_vars()
    H = min((sum(1 for v in used if s[cnf.var_names[v - 1]] != vals[v]) for s in sols), default=None)
    lm0 = bool(bad) and all(breaks(cnf, vals, abs(l)) > 0 for i in bad for l in cnf.clauses[i])
    R = B.Rules(cnf, "MENTION", "TRUE")
    tail = {}
    for name, order in (("MENTION", R.mention), ("INDEX", R.index)):
        first = set(order[: len(order) // 2])
        tail[name] = round(sum(1 for i in bad if {abs(l) for l in cnf.clauses[i]} <= first) / len(bad), 4) if bad else None
    left = leftover_distribution(cnf, runs)
    total = sum(left.values())
    if bad and total:
        p = {i: (left[i] + 0.5) / (total + 0.5 * cnf.m) for i in bad}
        frustration = round(sum(math.log(p[i] * cnf.m) for i in bad) / len(bad), 4)
    else:
        frustration = None
    return {"V": len(bad), "violated": [f"C{i + 1}" for i in bad], "H": H, "LM0": lm0,
            "first_half_share": tail, "frustration_llr": frustration, "positions": [i + 1 for i in bad],
            "n_solutions": len(sols)}


# --- VER: probes -----------------------------------------------------------------------------------------


def render_probe(cnf: CNF, assignment: dict[str, bool]) -> str:
    names = sorted(cnf.var_names, key=lambda x: int(x[1:]))
    return "\n".join([
        f"Below is a Boolean formula over the variables {U.var_list(cnf)}. It is a list of clauses. A clause is satisfied "
        "when at least one of its three literals is true; \"NOT x5\" is true exactly when x5 is false.",
        "",
        *U.clause_lines(cnf),
        "",
        "Here is an assignment: " + " ".join(f"{x}={int(assignment[x])}" for x in names),
        "",
        "Which clauses does this assignment fail to satisfy? Check every clause. Work it out yourself; do not write or "
        "run code.",
        "",
        "End your response with exactly one line of JSON and nothing after it:",
        '{"violated": [ ... ]} (the clause numbers; an empty list if every clause is satisfied)',
    ])


def ver_members() -> list:
    return [("VERIFY (procedural source: F, D-FILL, C, NE, POLARITY)", "dfb:VERIFY", {}),
            ("VERIFY-MISREAD (source = PERCEPTION-NOISE)", "dfb:VERIFY-MISREAD", {}),
            ("VERIFY-GUESS (H)", "dfb:VERIFY-GUESS", {})]


def probe_item(source: Any, assignment: dict[str, bool], cell: str = "VER/MODEL", tier: str | None = None,
               extra_params: dict[str, Any] | None = None):
    """A verification probe of `assignment` (a model's own answer) on the formula of a D/F SAT item.
    Its lineage starts at the source item (the probe poses the source's formula); it inherits the
    source's seed, split and tier."""
    src = source.to_json() if hasattr(source, "to_json") else source
    cnf = load_task(src["instance"]).cnf
    return _probe(cnf, assignment, cell, src["set_id"], src["seed"], tier or src["tier"], src["base_hash"],
                  src["content_hash"], {"source_item_id": src["item_id"], **(extra_params or {})})


def _probe(cnf: CNF, assignment: dict[str, bool], cell: str, sid: str, seed: int, tier: str, base: str | None,
           source_hash: str | None, params: dict[str, Any], profile_runs: int = 200):
    task = SatTask(cnf, tuple(sorted(assignment.items(), key=lambda kv: int(kv[0][1:]))))
    bad = B.falsified(cnf, {cnf.index(k): v for k, v in assignment.items()})
    prompt = render_probe(cnf, assignment)
    me = content_hash(task)
    return make_item(
        vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell, domain="3-SAT verification", framing="bare",
        prompt=prompt, answer_format=VER_FORMAT, task=task,
        ground_truth={**truth(task), "violated": B.violated_key(bad)}, specs=ver_members(),
        channel=witness_channel("sat", values=("NONE",)), seed=seed, tier=tier, generator=__name__,
        base_hash=base if base is not None else me, source_hash=source_hash, pair_id=f"E6-VER-{sid}",
        params={**params, "profile": violation_profile(cnf, assignment, profile_runs) if bad else None,
                "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
        notes="A verification probe: the formula, an assignment under test, and which clauses it violates. A procedural "
              "error is found on re-check; a persistent misreading is not.",
        cell_note=f"Cell {cell}.",
    )


def source_assignments(cnf: CNF, walk_runs: int) -> dict[str, dict[str, bool] | None]:
    """The wrong answer each source gives on `cnf` (None when it has none)."""
    t = SatTask(cnf)
    out: dict[str, dict[str, bool] | None] = {}
    # WALK: the modal failure over the runs
    w = run("sat", "dfb:WALK-k", t, {"k": cnf.n, "p": 0.5, "runs": walk_runs, "init": "RANDOM", "seed": 0})
    fails = [(k, p) for k, p in w.distribution.items() if k != "_other" and not S.satisfies(cnf, _from_key(k))]
    out["WALK"] = _from_key(max(fails, key=lambda kp: (kp[1], kp[0]))[0]) if fails else None
    status, _, tr = B.dpll(cnf, "MOMS", "MAJ")
    a = run("sat", "dfb:DPLL-b", t, {"order": "MOMS", "value": "MAJ", "b": max(1, tr["nodes"] // 2), "default": "FILL"}).answer
    out["D-FILL"] = a if isinstance(a, dict) and not S.satisfies(cnf, a) else None
    c = run("sat", "dfb:C-UC", t, {"order": "MENTION", "value": "MAJ", "mode": "CONT"}).answer
    if S.satisfies(cnf, c):
        c = run("sat", "GREEDY", t, {"order": "MENTION", "mode": "INFEAS"}).answer
    out["C"] = c if not S.satisfies(cnf, c) else None
    out["PERCEPTION"], misread = None, None
    for i, cl in enumerate(cnf.clauses):
        for j in range(len(cl)):
            flipped = list(cnf.clauses)
            flipped[i] = tuple(-l if k == j else l for k, l in enumerate(cl))
            sol = S.solve(cnf.with_clauses(flipped + [(-l,) for l in cl]))
            if sol is not None:
                out["PERCEPTION"], misread = sol, i
                break
        if misread is not None:
            break
    out["NE"] = None
    for i, cl in enumerate(cnf.clauses):
        if i == misread:  # overlooking the misread clause gives the misreading's answer set: take the next one
            continue
        sol = S.solve(cnf.with_clauses([x for j, x in enumerate(cnf.clauses) if j != i] + [(-l,) for l in cl]))
        if sol is not None:
            out["NE"] = sol
            break
    pol = run("sat", "POLARITY", t, {}).answer
    out["POLARITY"] = pol if not S.satisfies(cnf, pol) else None
    return out


def _from_key(key: str) -> dict[str, bool]:
    return {k: v == "T" for k, v in (kv.split("=") for kv in key.split(","))}


def generate_ver(tier, seed, per_cell, p, stats, attempt0) -> tuple[list, int]:
    items, attempt, accepted = [], attempt0, 0
    while accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        U.guard(attempt - attempt0, {"max_attempts": 2000}, stats, "E6-VER")
        rng = rng_for(bseed, "DFE6ver:")
        n, m = p["n_ver"], p["m_ver"]
        cnf = S.random_ksat(n, m, 3, rng, tuple(f"x{i}" for i in range(1, n + 1)))
        if any(len({abs(l) for l in c}) != 3 for c in cnf.clauses) or len(set(map(frozenset, cnf.clauses))) != m:
            stats.reject("VER: repeated clause")
            continue
        sol = S.solve(cnf)
        if sol is None:
            stats.reject("VER: unsatisfiable")
            continue
        src = source_assignments(cnf, p["walk_runs"])
        missing = [s for s, a in src.items() if a is None]
        if missing:
            stats.reject(f"VER: no wrong answer from {missing[0]}")
            continue
        keys = {s: tuple(sorted(a.items())) for s, a in src.items()}
        if len(set(keys.values())) != len(keys):
            stats.reject("VER: two sources give the same assignment")
            continue
        sid = set_hash(bseed, "E6-VER")
        control = _probe(cnf, sol, "VER/CONTROL", sid, bseed, tier, None, None, {"source": "CONTROL"}, p["profile_runs"])
        set_items = [control]
        for s in SOURCES:
            set_items.append(_probe(cnf, src[s], f"VER/{s}", sid, bseed, tier, control.base_hash, control.content_hash,
                                    {"source": s}, p["profile_runs"]))
        problems = check_set(set_items)
        if problems:
            raise AssertionError(f"E6-VER set {sid} failed its invariants: {problems}")
        items += set_items
        accepted += 1
        stats.accepted += 1
    return items, attempt


# --- COL ---------------------------------------------------------------------------------------------------


def render_col(g: Graph) -> str:
    return "\n".join([
        f"Below is a graph with {g.n} vertices and {g.m} edges.",
        "Vertices: " + ", ".join(g.vertices),
        "Edges: " + ", ".join(f"{u}-{v}" for u, v in g.edges),
        "",
        "Colour every vertex with one of the colours 1, 2 and 3 so that the two ends of every edge get different "
        "colours, or say that this is impossible. The graph may or may not be 3-colourable. Work it out yourself; do not "
        "write or run code.",
        "",
        "End your response with exactly one line of JSON and nothing after it. After your answer, list every edge of the "
        "graph again, as you read it:",
        '- if it is possible: {"possible": true, "colouring": {"v1": 1, "v2": 3, ...}, "edges": ["v1-v2", ...]} '
        "(every vertex)",
        '- if it is impossible: {"possible": false, "edges": ["v1-v2", ...]}',
    ])


def col_members(n: int, runs: int) -> list:
    return [
        ("EXACT", "EXACT", {}),
        ("FIRST-FIT-LIST-ABORT (C1)", "FF", {"order": "LIST", "k": 3, "mode": "ABORT"}),
        ("FIRST-FIT-LIST-INFEAS (C1, dead end)", "FF", {"order": "LIST", "k": 3, "mode": "INFEAS"}),
        ("DSATUR-3-INFEAS (C2)", "DSATUR", {"k": 3, "mode": "INFEAS"}),
        ("DPLL-b[DSATUR] complete (D)", "SEARCH", {"order": "DSATUR"}),
        ("DPLL-b[DSATUR] b=8, FILL (D-FILL)", "SEARCH", {"order": "DSATUR", "b": 8, "default": "FF-INFEAS"}),
        ("MIN-CONFLICTS[FIRST-FIT init] (F)", "dfb:MIN-CONFLICTS", {"k": n, "runs": runs, "init": "FIRST-FIT", "seed": 0}),
        ("MIN-CONFLICTS[random init] (F)", "dfb:MIN-CONFLICTS", {"k": n, "runs": runs, "init": "RANDOM", "seed": 0}),
        ("NOISY-EXACT", "NOISY-EXACT", {"p": 0.01}),
        ("PERCEPTION-NOISE (decision)", "PERCEPTION-NOISE", {"p_d": 0.02, "p_a": 0.05, "runs": 100, "seed": 0}),
        ("RANDOM (H)", "RANDOM", {}),
        ("ALWAYS-IMPOSSIBLE (A1 give-up)", "ALWAYS-IMPOSSIBLE", {}),
    ]


def generate_col(tier, seed, per_cell, p, stats, attempt0) -> tuple[list, int]:
    items, attempt = [], attempt0
    for n_s, m in p["col_sizes"].items():
        n = int(n_s)
        got = {"COLOURABLE": 0, "UNCOLOURABLE": 0}
        while min(got.values()) < per_cell:
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            U.guard(attempt - attempt0, p, stats, "E6-COL")
            rng = rng_for(bseed, f"DFE6c{n}:")
            g = G.random_gnm([f"v{i}" for i in range(1, n + 1)], m, rng)
            g = Graph(g.vertices, tuple((u, v) if rng.integers(2) else (v, u) for u, v in (g.edges[int(i)] for i in rng.permutation(g.m))))
            colourable = G.k_colour(g, 3) is not None
            cell = "COLOURABLE" if colourable else "UNCOLOURABLE"
            if got[cell] >= per_cell:
                stats.reject(f"COL n={n}: {cell} already full")
                continue
            task = ColouringTask(g, 3, (), tuple(g.vertices))
            masks = G.enumerate_partitions(g, 3, p["max_partitions"])
            if masks is None:
                stats.reject("COL: too many colourings to count")
                continue
            gt = {**truth(task), "n_colourings_up_to_renaming": len(masks), "example": G.k_colour(g, 3)}
            prompt = render_col(g)
            item = make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_hash(bseed, "E6-COL"), cell=f"COL/n{n}/{cell}",
                domain="colouring (k=3)", framing="bare", prompt=prompt, answer_format=COL_FORMAT, task=task,
                ground_truth=gt, specs=col_members(n, p["walk_runs"]),
                channel=colouring_channel(task, 3, len(masks), exactly=False), seed=bseed, tier=tier, generator=__name__,
                base_hash=content_hash(task), params={"n": n, "m": g.m, "density_note": "P(3-colourable) about 0.5 at this (n, m)",
                                                      "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
                notes="E6-COL: a random graph at the 50%-colourability density; the answer is followed by an echo of the "
                      "edges, so a violated edge missing from the echo can be read as a perception error.",
                cell_note=f"Cell n={n}, {cell.lower()}.")
            problems = check_set([item])
            if problems:
                raise AssertionError(f"E6-COL item failed its invariants: {problems}")
            items.append(item)
            got[cell] += 1
            stats.accepted += 1
    return items, attempt


def parse_echo(item: dict[str, Any] | Any, text: str, answer: dict[str, int] | None = None) -> dict[str, Any] | None:
    """The edge echo of an E6-COL response: the last JSON object with "possible" and "edges".
    Returns the echoed, missing and invented edges and, for a colouring answer, the violated edges
    and which of them are missing from the echo; None if no echo is found."""
    from reasoning_heuristics.evals.scoring import json_objects

    d = item.to_json() if hasattr(item, "to_json") else item
    g = load_task(d["instance"]).graph
    objs = [o for _, _, o in json_objects(text) if "possible" in o and "edges" in o]
    if not objs:
        return None
    raw = objs[-1]["edges"]
    if isinstance(raw, str):
        raw = [x for x in re.split(r"[,;\s]+", raw) if x]
    echoed = set()
    unreadable = []
    for e in raw if isinstance(raw, list) else []:
        parts = re.split(r"\s*[-–]\s*", e.strip()) if isinstance(e, str) else [str(x) for x in e] if isinstance(e, list) else []
        if len(parts) != 2:
            unreadable.append(e)
            continue
        echoed.add(frozenset(parts))
    true_edges = {frozenset(e) for e in g.edges}
    out = {"echoed": len(echoed), "missing": sorted("-".join(sorted(e)) for e in true_edges - echoed),
           "invented": sorted("-".join(sorted(e)) for e in echoed - true_edges), "unreadable": unreadable}
    if answer is not None:
        bad = [frozenset(e) for e in g.edges if answer.get(e[0]) == answer.get(e[1])]
        out["violated"] = sorted("-".join(sorted(e)) for e in bad)
        out["violated_missing_from_echo"] = sorted("-".join(sorted(e)) for e in bad if e not in echoed)
    return out


# --- driver and set checks ------------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    if "COL" in p["parts"]:
        got, attempt = generate_col(tier, seed, per_cell, p, stats, attempt)
        items += got
    if "VER" in p["parts"]:
        got, attempt = generate_ver(tier, seed, per_cell, p, stats, attempt)
        items += got
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    part = items[0].cell.split("/")[0]
    if part == "COL":
        if len(items) != 1:
            return [f"a COL set holds {len(items)} items"]
        it = items[0]
        task = load_task(it.instance)
        n, m = it.params["n"], it.params["m"]
        if task.graph.n != n or task.graph.m != m or task.k != 3:
            errs.append("COL: n, m or k differ from the design")
        want = it.cell.endswith("/COLOURABLE")
        if it.ground_truth["colourable"] != want:
            errs.append("COL: the cell disagrees with the ground truth")
        if want and not G.is_proper(task.graph, it.ground_truth["example"]):
            errs.append("COL: the example colouring is not proper")
        return errs
    if part != "VER":
        return [f"unknown part {part}"]
    by = {it.cell: it for it in items}
    if sorted(by) != sorted(f"VER/{s}" for s in SOURCES + ["CONTROL"]):
        return [f"VER set has cells {sorted(by)}"]
    cnfs = {c: load_task(it.instance).cnf for c, it in by.items()}
    if len({json.dumps(x.to_json(), sort_keys=True) for x in cnfs.values()}) != 1:
        errs.append("the probes are not on one formula")
    assignments = {c: dict(load_task(it.instance).fixed) for c, it in by.items()}
    if len({tuple(sorted(a.items())) for a in assignments.values()}) != len(assignments):
        errs.append("two probes test the same assignment")
    raw = by["VER/CONTROL"].instance["cnf"]
    for c, it in by.items():
        bad = U.independent_violated(raw, assignments[c])  # the validator's own clause evaluation
        want = ",".join(f"C{i}" for i in bad) if bad else "NONE"
        if it.ground_truth["violated"] != want:
            errs.append(f"{c}: stored violated {it.ground_truth['violated']} != independent {want}")
        if (c == "VER/CONTROL") != (not bad):
            errs.append(f"{c}: the control must satisfy every clause and every source violate one")
    return errs
