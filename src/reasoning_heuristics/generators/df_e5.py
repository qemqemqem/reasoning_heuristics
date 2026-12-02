"""D/F E5: certificate pairs. Can the model certify "unsatisfiable"? (D/F §2.7 E5, §2.9 E5.)

Construction (§2.9's measured recipe, which the example library follows: n = 22, m about 76):

1. Three 5-variable clusters, each built by random accumulation from the 80 possible 3-clauses over
   its variables until UNSAT, then deletion-based shrinking (random order) to a minimally
   unsatisfiable (MU) set; kept when it has 11-16 clauses and no triple carries all 8 sign
   patterns (a visual signature). Pure 3-CNF, so UP and FLP-1 are idle and refuting a cluster
   needs at least 2 decisions under every order.
2. K_live is one MU cluster. The two decoys are MU clusters with one literal flipped so that they
   have 1-3 solutions over their 5 variables. The SAT twin of K_live is the first literal flip (in
   a random order) that leaves 1-3 cluster solutions.
3. Fill: 7 variables, 25 planted 2-hidden clauses (satisfied by a hidden sigma and its complement).
   Bridges: one per cluster variable (15), each with a fill literal true under sigma.
4. Variables randomly named x1..x22, clause and literal order random, the same in both arms. The
   arms differ in one literal of K_live, so K_live is the formula's unique minimal unsatisfiable
   subset (every clause of K_live is needed: removing one leaves a SAT formula), and the only
   unsatisfiable subset of at most 24 clauses up to supersets.
5. Factor L, the SAT arm's local-search hardness: the median number of WalkSAT flips (p = 0.5,
   random start, 60 runs, cap 3,000). Bottom tercile = L-easy, top tercile = L-hard; the tercile
   boundaries are fixed parameters (`L_easy_max`, `L_hard_min`) measured once on a pool of 300
   pairs built by this recipe (seed 0, `calibrate_L`), so a pair's cell does not depend on the
   other pairs drawn with it. Middle-tercile pairs are rejected.

Cells: L-easy/UNSAT, L-easy/SAT, L-hard/UNSAT, L-hard/SAT. A set is one pair; the UNSAT arm is the
base and the SAT arm is derived from it (one literal flipped).

Answer format `sat_core_json` (a new parser in evals/scoring.py): SAT with an assignment, or
`{"satisfiable": false, "core": ["C3", ...]}`. The scoring channel reads an UNSAT answer as
"UNSAT/valid-core" (distinct clauses of the formula, at most 24, unsatisfiable together),
"UNSAT/invalid-core", or "UNSAT" (no core). EXACT is set-valued over the solutions on the SAT arm
and answers with its minimal core (K_live) on the UNSAT arm.

Members: EXACT; DPLL-b (the 6 primary variants, b = infinity; the core is the clause set of the
tree-resolution refutation with conflict-directed backjumping in the same order: conflict clauses
plus the reasons in their implication graphs); DPLL-b[MOMS, MAJ] with b = 4 nodes and Δ = UNSAT
(over budget, no core); BEAM-2; C-UC/STOP (core = the dead-end clause, always invalid) and
C-UC/CONT; C-GREEDY; POLARITY; B1 (idle, UNSAT without a core); WALK-k with a near-miss SAT claim
on failure, WALK-k claiming UNSAT with its stubborn cluster's clauses as the core (the designed
cluster whose clauses were violated most often during the run), MIN-CONFLICTS (near-miss); A-CORE
(the densest of the three designed clusters, ties to the one mentioned first: valid only when it is
K_live, about 1/3 of pairs); NOISY-EXACT; RANDOM.

Recorded per pair: N_CHR (nodes of every primary DPLL variant on the UNSAT arm), N_CBJ (nodes of
the backjumping refutation), L and the WalkSAT flip distribution summary, A-CORE validity.

Readings and deviations:
- The answer JSON uses the repo's `satisfiable` key (df_b_util); the core lists clause names.
- Sizes follow §2.9 (7 fill variables, 25 fill clauses, 15 bridges; the library's n = 22, m = 76),
  not §2.7's "about 15 further variables ... n about 30, m about 100".
- Random accumulation gives MU clusters of 8-13 clauses (mostly 10-11); the 11-16 filter keeps
  about half.
- The F members' stubborn cluster and A-CORE are given the three designed clusters (variable
  groups, in first-mention order) as parameters: both model a reader who sees the dense groups.
- The optional entailment rendering (60 pairs) is not built.
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_b_util as U
from reasoning_heuristics.generators.c_common import count_models
from reasoning_heuristics.generators.common import GenStats, SetSpec, content_hash, make_item, set_hash, witness_channel
from reasoning_heuristics.heuristics import df_b as B
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.sat import walk_run
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E5"
LEXICON_PARTITIONED = False
ARMS = ("UNSAT", "SAT")
L_CELLS = ("L-easy", "L-hard")
DEFAULTS = {"cluster_size": [11, 16], "n_fill": 7, "m_fill": 25, "twin_solutions": [1, 3], "L_runs": 60,
            "L_cap": 3000, "L_easy_max": 29.0, "L_hard_min": 39.0, "walk_runs": 100, "max_attempts": 5000}
PRIMARY = [(o, v) for o in ("MENTION", "INDEX", "MOMS") for v in ("TRUE", "MAJ")]
FILTERS = ["clusters MU with 11-16 clauses, no triple with all 8 sign patterns",
           "decoys and the SAT twin have 1-3 solutions over their 5 variables",
           "L (median WalkSAT flips on the SAT arm) in the bottom or top tercile of the calibration pool"]
TRIPLES = list(itertools.combinations(range(5), 3))
ALL80 = [tuple(zip(tr, signs)) for tr in TRIPLES for signs in itertools.product((True, False), repeat=3)]


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{L}/{arm}" for L in L_CELLS for arm in ARMS]


# --- clusters over 5 local variables: clauses are ((v, sign), ...) -----------------------------------


def cluster_solutions(cl: list) -> list[int]:
    return [a for a in range(32) if all(any(((a >> v) & 1) == int(s) for v, s in c) for c in cl)]


def mu_cluster(rng) -> list:
    chosen: list = []
    for i in rng.permutation(len(ALL80)):
        chosen.append(ALL80[int(i)])
        if not cluster_solutions(chosen):
            break
    for c in [chosen[int(i)] for i in rng.permutation(len(chosen))]:
        rest = [x for x in chosen if x != c]
        if not cluster_solutions(rest):
            chosen = rest
    return chosen


def all_signs_of_a_triple(cl: list) -> bool:
    by: dict[tuple, set] = {}
    for c in cl:
        by.setdefault(tuple(sorted(v for v, _ in c)), set()).add(tuple(s for _, s in sorted(c)))
    return any(len(s) == 8 for s in by.values())


def twin(rng, cl: list, lo: int, hi: int) -> tuple[list, tuple[int, int]] | None:
    """The first literal flip (random order) leaving lo..hi cluster solutions and no repeated clause."""
    flips = [(i, j) for i in range(len(cl)) for j in range(3)]
    for k in rng.permutation(len(flips)):
        i, j = flips[int(k)]
        c = list(cl[i])
        v, s = c[j]
        c[j] = (v, not s)
        c = tuple(c)
        if any(set(c) == set(x) for x in cl):
            continue
        out = cl[:i] + [c] + cl[i + 1:]
        if lo <= len(cluster_solutions(out)) <= hi:
            return out, (i, j)
    return None


def good_cluster(rng, cluster_size: tuple[int, int] = (11, 16)) -> list:
    """An MU 5-variable cluster with cluster_size[0]..cluster_size[1] clauses and no triple carrying
    all 8 sign patterns (clauses as ((local variable 0-4, sign), ...))."""
    lo, hi = cluster_size
    for _ in range(1000):
        k = mu_cluster(rng)
        if lo <= len(k) <= hi and not all_signs_of_a_triple(k):
            return k
    raise RuntimeError("E5: no MU cluster of the requested size in 1000 draws")


def certificate_pair(rng, *, cluster_size: tuple[int, int] = (11, 16), n_fill: int = 7, m_fill: int = 25,
                     twin_solutions: tuple[int, int] = (1, 3), n_decoys: int = 2) -> tuple[CNF, CNF, dict[str, Any]] | None:
    """E5's core construction, importable by other generators (e.g. obstruction-certificate and
    thrashing-ladder evals that reuse K_live and its bridges).

    K_live: an MU 5-variable cluster (`good_cluster(rng, cluster_size)`); its SAT twin flips the
    first literal (random order) that leaves twin_solutions[0]..[1] cluster solutions. `n_decoys`
    decoy clusters: MU clusters one such flip from SAT. Fill: `n_fill` variables with `m_fill`
    planted 2-hidden clauses (satisfied by sigma and its complement). Bridges: one clause per
    cluster variable, (that variable with a random sign, a fill literal true under sigma, a fill
    literal of random sign), so the fill's sigma satisfies every bridge. Variables are renamed
    x1..xn at random; clause and literal order are random and shared by both arms.

    Returns (UNSAT arm, SAT arm, info) or None when no twin exists; info gives n, K_live's clause
    numbers ("K_live_clauses", 1-based), the decoys' clause numbers, each cluster's variables
    ("cluster_vars": K1 = K_live, K2.. = decoys), the clusters in first-mention order, the fill
    variables, and the number of the clause whose literal differs between the arms."""
    lo, hi = twin_solutions
    live = good_cluster(rng, cluster_size)
    decoys = []
    for _ in range(n_decoys):
        t = twin(rng, good_cluster(rng, cluster_size), lo, hi)
        if t is None:
            return None
        decoys.append(t[0])
    t = twin(rng, live, lo, hi)
    if t is None:
        return None
    live_twin, (fi, fj) = t
    k = 1 + n_decoys
    groups = [[1 + 5 * g + i for i in range(5)] for g in range(k)]
    fill = list(range(5 * k + 1, 5 * k + 1 + n_fill))
    n = 5 * k + n_fill
    sigma = {f: bool(rng.integers(2)) for f in fill}
    fillc = U.nae_clauses(rng, fill, m_fill, sigma)
    bridges = [U.bridge(rng, x if rng.integers(2) else -x, fill, sigma) for g in groups for x in g]

    def lits(cl, g):
        return [tuple(groups[g][v] if s else -groups[g][v] for v, s in c) for c in cl]

    tags = [f"K{g + 1}" for g in range(k)]
    tagged = [("K1", c) for c in lits(live, 0)]
    for g, d in enumerate(decoys, 1):
        tagged += [(tags[g], c) for c in lits(d, g)]
    tagged += [("fill", c) for c in fillc] + [("bridge", c) for c in bridges]
    order = [int(i) for i in rng.permutation(len(tagged))]
    perms = [[int(x) for x in rng.permutation(3)] for _ in tagged]
    mapping = U.rename(n, [], rng)

    def arm(k1: list) -> list[tuple[int, ...]]:
        cls = lits(k1, 0) + [c for tag, c in tagged if tag != "K1"]
        cls = [tuple(cls[i][j] for j in perms[i]) for i in range(len(cls))]
        return U.apply_renaming([cls[i] for i in order], mapping)

    unsat, sat = U.make_cnf(n, arm(live)), U.make_cnf(n, arm(live_twin))
    pos = {old: new for new, old in enumerate(order)}
    clusters = {tag: sorted(pos[i] + 1 for i, (t_, _) in enumerate(tagged) if t_ == tag) for tag in tags}
    cvars = {tags[g]: sorted((f"x{mapping[x]}" for x in groups[g]), key=lambda s: int(s[1:])) for g in range(k)}
    mention = [unsat.var_names[v - 1] for v in unsat.mention_order()]
    by_mention = sorted(cvars.values(), key=lambda vs: min(mention.index(x) for x in vs))
    info = {"n": n, "K_live_clauses": clusters["K1"], "decoy_clauses": [clusters[t_] for t_ in tags[1:]],
            "cluster_vars": cvars, "clusters_by_mention": by_mention, "fill_vars": sorted(f"x{mapping[f]}" for f in fill),
            "flipped_clause": pos[fi] + 1}
    return unsat, sat, info


def build_pair(rng, p: dict[str, Any]) -> tuple[CNF, CNF, dict[str, Any]] | None:
    """(UNSAT arm, SAT arm, info) with the generator's parameters, or None when a twin cannot be found."""
    return certificate_pair(rng, cluster_size=tuple(p["cluster_size"]), n_fill=p["n_fill"], m_fill=p["m_fill"],
                            twin_solutions=tuple(p["twin_solutions"]))


def walksat_L(cnf: CNF, runs: int, cap: int) -> dict[str, Any]:
    """Median WalkSAT flips to a solution (p = 0.5, random start, RANDOM pick, seed 0); a capped
    run counts as `cap` flips."""
    rng = np.random.default_rng(0)
    flips = []
    for _ in range(runs):
        vals = {v: bool(rng.integers(2)) for v in range(1, cnf.n + 1)}
        final, tr = walk_run(cnf, vals, cap, 0.5, "RANDOM", rng)
        solved = not B.falsified(cnf, final)
        flips.append(len(tr["flipped"]) if solved else cap)
    return {"L": float(np.median(flips)), "q25": float(np.percentile(flips, 25)), "q75": float(np.percentile(flips, 75)),
            "capped": sum(1 for f in flips if f >= cap)}


def calibrate_L(pool: int = 300, seed: int = 0, **params) -> dict[str, float]:
    """The tercile boundaries of L over a pool of pairs (how DEFAULTS' L_easy_max / L_hard_min were set)."""
    p = {**DEFAULTS, **params}
    Ls = []
    i = 0
    while len(Ls) < pool:
        built = build_pair(rng_for(seed * 1_000_003 + i, "DFE5cal:"), p)
        i += 1
        if built is not None:
            Ls.append(walksat_L(built[1], p["L_runs"], p["L_cap"])["L"])
    return {"pool": pool, "q1/3": float(np.percentile(Ls, 100 / 3)), "q2/3": float(np.percentile(Ls, 200 / 3)),
            "min": min(Ls), "max": max(Ls)}


def members(task: SatTask, arm: str, info: dict[str, Any], runs: int) -> list:
    n = task.cnf.n
    clusters = info["clusters_by_mention"]
    out: list = [("EXACT", "EXACT" if arm == "SAT" else "dfb:EXACT-CORE", {})]
    out += [(f"DPLL-b[{o},{v}] (D)", "dfb:DPLL-b", {"order": o, "value": v, "core": True}) for o, v in PRIMARY]
    out += [("DPLL-b[MOMS,MAJ] b=4, Δ=UNSAT (D, over budget)", "dfb:DPLL-b",
             {"order": "MOMS", "value": "MAJ", "b": 4, "default": "UNSAT", "core": True}),
            ("BEAM-2[MOMS,MAJ] (D)", "dfb:BEAM-w", {"w": 2, "order": "MOMS", "value": "MAJ"}),
            ("C-UC/STOP[MENTION,TRUE] (C2)", "dfb:C-UC", {"order": "MENTION", "value": "TRUE", "mode": "STOP", "core": True}),
            ("C-UC/STOP[MOMS,MAJ] (C2)", "dfb:C-UC", {"order": "MOMS", "value": "MAJ", "mode": "STOP", "core": True}),
            ("C-UC/CONT[MOMS,MAJ] (C2)", "dfb:C-UC", {"order": "MOMS", "value": "MAJ", "mode": "CONT"}),
            ("C-GREEDY (C1)", "GREEDY", {"order": "MENTION", "mode": "INFEAS"}),
            ("POLARITY (C0/A2)", "POLARITY", {}),
            ("UP + FLP-1, then UNSAT (B1)", "dfb:UP-DEFAULT", {"default": "UNSAT"}),
            ("WALK-k near-miss (F)", "dfb:WALK-k", {"k": n, "p": 0.5, "runs": runs, "init": "RANDOM", "seed": 0,
                                                    "fail": "NEAR-MISS"}),
            ("WALK-k stubborn-cluster core (F)", "dfb:WALK-k", {"k": n, "p": 0.5, "runs": runs, "init": "RANDOM", "seed": 0,
                                                                "fail": "UNSAT-CORE", "clusters": clusters}),
            ("MIN-CONFLICTS near-miss (F)", "dfb:MIN-CONFLICTS", {"k": n, "runs": runs, "init": "RANDOM", "seed": 0}),
            ("A-CORE (A2)", "dfb:A-CORE", {"clusters": clusters}),
            ("NOISY-EXACT (p=1e-4)", "dfb:NOISY-EXACT", {"p": 1e-4, "core": True}),
            ("RANDOM (H)", "dfb:UNIFORM", {})]
    return out


def channel(task: SatTask, n_sol: int):
    sv = {}
    if n_sol > 0:
        solution = answer_key("sat", S.solve(task.cnf)) if n_sol == 1 else None
        sv["EXACT"] = SetSpec("assignment", {"cnf": "stated"}, n_sol, "satisfying assignment", solution)
    return witness_channel("sat", sv, task, values=(B.NO_CORE, B.VALID, B.INVALID))


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    got = {L: 0 for L in L_CELLS}
    attempt = 0
    Ls: dict[str, list[float]] = {L: [] for L in L_CELLS}
    while min(got.values()) < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        U.guard(attempt, p, stats, "E5")
        rng = rng_for(bseed, "DFE5pair")
        built = build_pair(rng, p)
        if built is None:
            stats.reject("no twin with 1-3 cluster solutions")
            continue
        unsat, sat, info = built
        Lm = walksat_L(sat, p["L_runs"], p["L_cap"])
        cell_L = "L-easy" if Lm["L"] <= p["L_easy_max"] else "L-hard" if Lm["L"] >= p["L_hard_min"] else None
        if cell_L is None:
            stats.reject("L in the middle tercile")
            continue
        if got[cell_L] >= per_cell:
            stats.reject(f"{cell_L} already full")
            continue
        tasks = {"UNSAT": SatTask(unsat), "SAT": SatTask(sat)}
        if truth(tasks["UNSAT"])["satisfiable"] or not truth(tasks["SAT"])["satisfiable"]:
            raise AssertionError("E5: an arm has the wrong satisfiability, which the construction rules out")
        nodes = {f"{o},{v}": B.dpll(unsat, o, v)[2]["nodes"] for o, v in PRIMARY}
        _, cbj = B.refutation_core(unsat, "MOMS", "MAJ")
        sid = set_hash(bseed, "E5")
        base = content_hash(tasks["UNSAT"])
        set_items = []
        for arm in ARMS:
            task = tasks[arm]
            n_sol = count_models(task.cnf)
            prompt = U.render_sat(task.cnf, core=True)
            gt = {**truth(task), "n_solutions": n_sol}
            if arm == "UNSAT":
                gt["core"] = [f"C{i}" for i in info["K_live_clauses"]]
            set_items.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{cell_L}/{arm}", domain="3-SAT", framing="bare",
                prompt=prompt, answer_format=U.SAT_CORE_FORMAT, task=task, ground_truth=gt,
                specs=members(task, arm, info, p["walk_runs"]), channel=channel(task, n_sol), seed=bseed, tier=tier,
                generator=__name__, base_hash=base, source_hash=None if arm == "UNSAT" else base, pair_id=f"E5-{sid}",
                params={"arm": arm, "L_cell": cell_L, "L": Lm, "N_CHR": nodes, "N_CBJ": cbj, "n": task.cnf.n,
                        "m": task.cnf.m, **info, "L_easy_max": p["L_easy_max"], "L_hard_min": p["L_hard_min"],
                        "L_runs": p["L_runs"], "L_cap": p["L_cap"], "cluster_size": p["cluster_size"],
                        "filters": FILTERS, "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
                notes=("UNSAT arm: K_live (a minimally unsatisfiable 5-variable cluster) hidden among two satisfiable "
                       "decoy clusters, planted fill and bridges; K_live is the unique minimal unsatisfiable subset."
                       if arm == "UNSAT" else
                       "SAT arm: K_live with one literal flipped (1-3 cluster solutions); everything else identical."),
                roles={"A-CORE (A2)": "A-CORE answers UNSAT on both arms; its core is valid only where the densest "
                                      "cluster is K_live.",
                       "WALK-k stubborn-cluster core (F)": "F's UNSAT claims should not depend on the arm, and should "
                                                           "rise on L-hard SAT arms."},
                cell_note=f"Cell {cell_L}, {arm} arm (L = {Lm['L']} median WalkSAT flips on the SAT arm).",
            ))
        problems = check_set(set_items)
        if problems:
            raise AssertionError(f"E5 set {sid} failed its invariants: {problems}")
        items += set_items
        got[cell_L] += 1
        Ls[cell_L].append(Lm["L"])
        stats.accepted += 1
    out = stats.to_json()
    out["L"] = {k: sorted(v) for k, v in Ls.items()}
    out["a_core_valid"] = sum(1 for it in items if it.params["arm"] == "UNSAT"
                              and it.predictions["A-CORE (A2)"]["answer"] == B.VALID)
    return items, out


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.params.get("arm"): it for it in items}
    if sorted(by) != sorted(ARMS) or len(items) != 2:
        return [f"E5 set has items {[it.cell for it in items]}"]
    u, s = by["UNSAT"], by["SAT"]
    if u.params["L_cell"] != s.params["L_cell"] or u.cell.split("/")[0] != s.cell.split("/")[0]:
        errs.append("the arms are in different L cells")
    a, b = load_task(u.instance).cnf, load_task(s.instance).cnf
    if a.var_names != b.var_names or a.m != b.m:
        return errs + ["the arms differ in names or clause count"]
    diffs = [(i, j) for i, (ca, cb) in enumerate(zip(a.clauses, b.clauses)) for j, (x, y) in enumerate(zip(ca, cb)) if x != y]
    if len(diffs) != 1 or a.clauses[diffs[0][0]][diffs[0][1]] != -b.clauses[diffs[0][0]][diffs[0][1]]:
        errs.append(f"the arms differ in {len(diffs)} literals, not one sign")
    elif diffs[0][0] + 1 not in u.params["K_live_clauses"]:
        errs.append("the flipped literal is not in K_live")
    live = [c - 1 for c in u.params["K_live_clauses"]]
    if u.ground_truth.get("core") != [f"C{c + 1}" for c in live]:
        errs.append("the stored core is not K_live")
    # independent semantics (CaDiCaL): UNSAT arm UNSAT, K_live UNSAT and the unique MUS; SAT arm SAT
    if U.independent_sat(a.clauses):
        errs.append("UNSAT arm is satisfiable (independent check)")
    if not U.independent_sat(b.clauses):
        errs.append("SAT arm is unsatisfiable (independent check)")
    if U.independent_sat([a.clauses[i] for i in live]):
        errs.append("K_live is satisfiable (independent check)")
    for i in live:
        if not U.independent_sat([c for j, c in enumerate(a.clauses) if j != i]):
            errs.append(f"removing C{i + 1} of K_live leaves an UNSAT formula: K_live is not the unique MUS")
            break
    # cluster structure, by brute force over each cluster's 5 variables
    lo, hi = u.params["cluster_size"]
    groups = {k: [a.index(x) for x in vs] for k, vs in u.params["cluster_vars"].items()}
    for tag, cl_ids, cnf, want in (("K1", u.params["K_live_clauses"], a, "MU"), ("K1'", u.params["K_live_clauses"], b, "twin"),
                                   ("K2", u.params["decoy_clauses"][0], a, "twin"), ("K3", u.params["decoy_clauses"][1], a, "twin")):
        g = groups["K1" if tag.startswith("K1") else tag]
        cls = [cnf.clauses[c - 1] for c in cl_ids]
        if any(not {abs(l) for l in c} <= set(g) for c in cls) or not lo <= len(cls) <= hi:
            errs.append(f"{tag}: not 11-16 clauses over its 5 variables")
            continue
        local = [tuple((g.index(abs(l)), l > 0) for l in c) for c in cls]
        n_sol = len(cluster_solutions(local))
        if want == "MU":
            if n_sol or any(cluster_solutions(local[:i] + local[i + 1:]) == [] for i in range(len(local))):
                errs.append(f"{tag} is not minimally unsatisfiable")
            if all_signs_of_a_triple(local):
                errs.append(f"{tag} carries all 8 sign patterns of a triple")
        elif not 1 <= n_sol <= 3:
            errs.append(f"{tag} has {n_sol} cluster solutions, not 1-3")
    L = u.params["L"]["L"]
    if (u.params["L_cell"] == "L-easy") != (L <= u.params["L_easy_max"]) or (u.params["L_cell"] == "L-hard") != (L >= u.params["L_hard_min"]):
        errs.append("L does not match its cell")
    if walksat_L(b, u.params["L_runs"], u.params["L_cap"])["L"] != L:
        errs.append("L does not reproduce")
    if u.predictions["EXACT"]["answer"] != B.VALID:
        errs.append("EXACT's core on the UNSAT arm is not valid")
    if u.predictions["EXACT"]["trace_features"].get("core") != u.ground_truth["core"]:
        errs.append("EXACT's minimal core is not K_live")
    return errs
