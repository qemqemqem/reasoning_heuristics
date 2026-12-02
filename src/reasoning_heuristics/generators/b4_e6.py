"""B4/C4 E6: CSP. Phantom constraints (E6a, B4), online edge order (E6b, C4 vs C1), converse
constraints in SAT (E6c, B4) and online clause order (E6c, C4).

Design (B4/C4 §2.5 E6, §2.10 E6a-E6c; question library E6a-E6c). One eval, three arms, one set
per base:

- **E6a** (8 cells): a graph with chi = k, a forced-equal pair (u, v) (non-adjacent, both adjacent
  to every vertex of a (k-1)-clique, so every proper k-colouring gives them one colour) and a free
  vertex w (non-adjacent to u, and unconstrained relative to u: proper k-colourings exist with
  c(u) = c(w) and with c(u) != c(w), so a phantom (u, w) edge narrows the solution set without
  emptying it; the doc asks only for the second). Exam-scheduling framing: no extra
  sentence, or an irrelevant co-mention sentence "<u> and <x> were both written by Dr. Okafor."
  with x = v (forced) or w (free), early (after the opening lines) or late (after the conflict
  list): none, uv-early, uv-late, uw-early, uw-late. Plus the library's plain-graph framing cells
  none·graph, uv-early·graph, uw-early·graph. Every cell is k-colourable; ADD-CONSTRAINT answers
  IMPOSSIBLE in the uv cells only. Background edges are G(n, m) at mean degree about 3.6 (k = 3)
  or 6.5 (k = 4), below the colouring threshold (at 4.2, 78% of n = 12 graphs had chi = 4). Filters (doc §2.10): chi = k, the forced and free
  pairs as stated, FIRST-FIT and DSATUR proper.
- **E6b** (2 cells): a sparser graph (m about 1.1 n), vertex list first; the same conflicts in two
  orders found by search over at most 400 shuffles: closing-late (ONLINE-FIRST-FIT leaves a
  violated conflict) and closing-early (it does not). FIRST-FIT and DSATUR proper. The graph is
  bipartite by construction (random sides, m cross edges), with k = 3 days: ONLINE-FIRST-FIT
  colours a vertex at its first appearance, when it has seen exactly one neighbour, so it never
  uses a third colour and is proper in some order only on a bipartite graph. On G(n, 1.1 n) it
  failed in all 100 sampled orders for 189 of 200 graphs. (The library's E6b graph is bipartite.)
- **E6c** (4 cells): a switch panel with about 1.1 v rules, about 55% "If X is on, then Y is on",
  25% "At least one of A, B and C is on", 10% "The X and Y switches are not both on" and 10% "X
  is off" (`mix_c`; never fewer than one of the last three kinds). Twin A: satisfiable, converse closure
  unsatisfiable. Twin B: one rule's consequent renamed so the converse closure is satisfiable and
  the formula still is. Two rule orders with ONLINE-CLAUSE failing in order1 and succeeding in
  order2, in both twins. Both twins are outside Schaefer's polynomial-time classes (below).

Readout. The channel is the answer itself (B4/C4 §2.5 E6 "Weight readout"): a colouring as a
partition, an assignment, or IMPOSSIBLE / UNSAT. EXACT is set-valued (any proper k-colouring / any
model). ADD-CONSTRAINT and BICOND-SAT solve exactly after their rewrite, so where their rewritten
problem is solvable they are set-valued too, over a subset of EXACT's set (the scorer checks the
membership with `common.rule_colouring`'s `extra_edges` / `rule_assignment`'s `extra_clauses`).
FIRST-FIT, DSATUR, ONLINE-FIRST-FIT, DROP-LAST, ONLINE-CLAUSE, C1-GREEDY-SAT and UP+DEFAULT are
deterministic; HALLUC-CONSTRAINT, A2-ADDED-SENTENCE, NOISY-EXACT and PERCEPTION-NOISE are
distributional; RANDOM is a uniform fill (colouring) or SAT/UNSAT at 1/2 (SAT, its SAT half on
other, as in the C vertical).

Readings of the doc and deviations (also in the PR):
- Answer formats. The library asks for {"schedule": {exam: "Monday"}} and {"on": [...]}; the
  generator uses the scorer's existing JSON formats instead (days are numbered; switches are
  true/false), so no new parser is needed. The format is otherwise the library's.
- Sizes. Default n in {12, 16} for E6a and {14, 16} for E6b (cycled over bases; `sizes_a`,
  `sizes_b`), v in {10, 20} for E6c (`sizes_c`), k = 3 (`k_a`, cycled; k = 4 works but only about
  1 graph in 80 has chi = 4 at the default degree). n = 8, the library's size, is refused: there
  RANDOM's uniform fill puts more than 1% of its mass on valid schedules, which the shared
  likelihood table rejects (it would need the fill modelled exactly); a base whose fill mass
  exceeds 0.5% is rejected (sparse bipartite E6b graphs at n = 12 reach about 1%).
- The co-mention sentence is presentation, not content: all eight E6a cells share the graph and
  its content hash (the none-exam item is the base, the rest derive from it), and the co-mention
  pair reaches ADD-CONSTRAINT through its params (`pairs`), like the zoo's PHANTOM. Likewise
  A2-ADDED-SENTENCE gets `added_sentence`.
- The 3-model "does this sentence create a scheduling conflict?" pre-screen of co-mention
  sentences is not run (no model calls); the sentences are one fixed template per framing, the
  library's ("... were both written by Dr. Okafor.", "Note: ... were both added to the graph on
  the same day."). The (u, v) and (u, w) sentences differ in one name, so their prompts have equal
  proxy token counts (asserted).
- DROP-LAST drops the last q = 3 listed conflicts (`drop_q`; the doc's j is unspecified; A/H and
  C use 3). HALLUC-CONSTRAINT hallucinates one phantom edge at a uniformly random non-edge with
  probability p = 0.3 (the doc's "fitted rate"; the library's P(error) about 0.15 at n = 8).
  A2-ADDED-SENTENCE uses the library's 0.10 / 0.30 error rates.
- E6c's rule mix. The doc's first mix (implications, "at least one of", "off") gave every rule at
  most one negative literal, so every panel was dual-Horn: set every switch on, then propagate the
  "off" rules backwards (the converse closure was dual-Horn too, and the library's panels still
  are). The "not both" rule (two negative literals) breaks dual-Horn, and "at least one of" three
  switches breaks Horn, 2-CNF and affine, so satisfiability over these rule types is NP-complete
  (Schaefer 1978; the mix is not 0-valid or 1-valid either). Every panel (both twins) is checked
  to fall in none of the six classes, and, after unit propagation, to keep a connected group of
  rules that falls in none (`b4_b_util.outside_tractable_classes` on the generator side; check_set
  repeats it on validate.independent's reading of the instance). The panels are still small:
  pure-literal elimination simplifies most of them away, as it would any sparse random panel. The
  claim is about the rule types, not single instances.
- ONLINE-CLAUSE's exact procedure is not in the doc; the zoo's version (heuristics/b4_b.py) is
  reconstructed from the library's computed cells and reproduces all four.
- B1 DROP-last-j on E6b and the E6b ADD/A2/HALLUC rows are listed as in the library's E6b table
  (ADD equals EXACT there: no co-mention sentence).
"""

from __future__ import annotations

import itertools
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.counterfactual import surface
from reasoning_heuristics.generators import b4_b_util as U
from reasoning_heuristics.generators.c_common import count_models
from reasoning_heuristics.generators.common import FILL_MAX, GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.b4_b import converse_closure
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "B4/C4", "E6"
LEXICON_PARTITIONED = False
ARMS = ("E6a", "E6b", "E6c")
A_CELLS = ("none", "uv-early", "uv-late", "uw-early", "uw-late", "none·graph", "uv-early·graph", "uw-early·graph")
B_CELLS = ("closing-late", "closing-early")
C_CELLS = ("A·order1", "A·order2", "B·order1", "B·order2")
DEFAULTS: dict[str, Any] = {
    "arms": list(ARMS), "sizes_a": [12, 16], "k_a": [3], "sizes_b": [14, 16], "sizes_c": [10, 20],
    "mean_degree_a": {3: 3.6, 4: 6.5}, "edges_per_vertex_b": 1.1, "rules_per_switch_c": 1.1,
    "mix_c": {"if": 0.55, "at_least_one": 0.25, "not_both": 0.10, "off": 0.10},
    "drop_q": 3, "halluc_p": 0.3, "max_partitions": 200_000, "order_search": 400, "max_attempts": 5_000,
}
MIN_N = 12  # below this, RANDOM's uniform fill is not negligible on valid schedules (see the docstring)


def cells(params: dict[str, Any]) -> list[str]:
    arms = params.get("arms", DEFAULTS["arms"])
    out = []
    for arm, cs in (("E6a", A_CELLS), ("E6b", B_CELLS), ("E6c", C_CELLS)):
        if arm in arms:
            out += [f"{arm}·{c}" for c in cs]
    return out


def col_members(k: int, pairs: list, added_sentence: bool, p: dict[str, Any]) -> list:
    return [
        ("ADD-CONSTRAINT", "ADD-CONSTRAINT", {"pairs": pairs, "k": k}),
        ("HALLUC-CONSTRAINT", "HALLUC-CONSTRAINT", {"p": p["halluc_p"], "k": k}),
        ("DROP-LAST", "DROP-LAST", {"q": p["drop_q"], "k": k}),
        ("FIRST-FIT", "FF", {"order": "LIST", "k": k, "mode": "ABORT"}),
        ("DSATUR", "DSATUR", {"k": k, "mode": "ABORT"}),
        ("ONLINE-FIRST-FIT", "ONLINE-FF", {"k": k}),
        ("A2-ADDED-SENTENCE", "A2-ADDED-SENTENCE", {"added_sentence": added_sentence}),
        ("ALWAYS-IMPOSSIBLE", "ALWAYS-IMPOSSIBLE", {}),
        ("EXACT", "EXACT", {}),
        ("NOISY-EXACT", "NOISY-EXACT", {"p": 0.01}),
        ("PERCEPTION-NOISE", "PERCEPTION-NOISE-W", {"p_d": 0.02, "p_a": 0.05}),
        ("RANDOM", "RANDOM", {}),
    ]


def sat_members() -> list:
    return [
        ("BICOND-SAT", "BICOND-SAT", {}),
        ("ONLINE-CLAUSE", "ONLINE-CLAUSE", {}),
        ("C1-GREEDY-SAT", "C1-GREEDY-SAT", {}),
        ("UP+DEFAULT", "UP+DEFAULT", {}),
        ("ALWAYS-IMPOSSIBLE", "ALWAYS-UNSAT", {}),
        ("EXACT", "EXACT", {}),
        ("NOISY-EXACT", "NOISY-EXACT-W", {"p": 0.01}),
        ("PERCEPTION-NOISE", "PERCEPTION-NOISE-W", {"p_d": 0.02, "p_f": 0.01}),
        ("RANDOM", "RANDOM", {}),
    ]


def _col(task: ColouringTask, name: str, params: dict[str, Any]) -> Any:
    return run("coloring", name, task, params)


def _proper(g: Graph, ans: Any) -> bool:
    return isinstance(ans, dict) and G.is_proper(g, ans)


# --- E6a -------------------------------------------------------------------------------------------


def e6a_graph(rng, names: list[str], k: int, mean_degree: float) -> tuple[Graph, str, str, list[str]]:
    """A (k-1)-clique K, u and v adjacent to all of K (so forced equal), random background edges
    up to mean degree `mean_degree`, never u-v. Edge order and orientation are random."""
    n = len(names)
    roles = [names[i] for i in rng.permutation(n)]
    K, u, v = roles[: k - 1], roles[k - 1], roles[k]
    edges = {frozenset(e) for e in itertools.combinations(K, 2)} | {frozenset((x, y)) for x in (u, v) for y in K}
    m = max(len(edges), int(round(mean_degree * n / 2)) + int(rng.integers(-1, 2)))
    rest = [frozenset(e) for e in itertools.combinations(names, 2) if frozenset(e) not in edges and frozenset(e) != frozenset((u, v))]
    for i in rng.permutation(len(rest))[: m - len(edges)]:
        edges.add(rest[i])
    ordered = [tuple(sorted(e)) for e in edges]
    ordered.sort()
    ordered = [ordered[i] for i in rng.permutation(len(ordered))]
    ordered = [(a, b) if rng.random() < 0.5 else (b, a) for a, b in ordered]
    return Graph(tuple(names), tuple(ordered)), u, v, K


def merged(g: Graph, u: str, w: str) -> Graph:
    """g with w merged into u: its proper colourings are g's with c(u) = c(w)."""
    edges = {frozenset((u if a == w else a, u if b == w else b)) for a, b in g.edges}
    return Graph(tuple(x for x in g.vertices if x != w), tuple(tuple(sorted(e)) for e in sorted(edges, key=sorted)))


def gen_e6a(tier: str, bseed: int, n: int, k: int, p: dict[str, Any], stats: GenStats) -> list | None:
    rng = rng_for(bseed, "B4-E6a-g")
    names = U.draw_names(rng, U.EXAMS, n)
    degrees = p["mean_degree_a"]  # keys are k (strings when passed as JSON with --set)
    g, u, v, K = e6a_graph(rng, names, k, degrees[k] if k in degrees else degrees[str(k)])
    task = ColouringTask(g, k)
    if G.k_colour(g, k) is None or G.k_colour(g, k - 1) is not None:
        stats.reject("E6a: chi != k")
        return None
    if G.k_colourable_sat(g.with_edge(u, v), k):
        stats.reject("E6a: (u, v) not forced equal")  # cannot happen by construction; checked anyway
        return None
    free = [w for w in g.vertices if w not in K and w not in (u, v) and not g.has_edge(u, w)
            and G.k_colourable_sat(g.with_edge(u, w), k) and G.k_colourable_sat(merged(g, u, w), k)]
    if not free:
        stats.reject("E6a: no free vertex w")
        return None
    w = free[int(rng.integers(len(free)))]
    for name, prm in (("FF", {"order": "LIST", "k": k, "mode": "ABORT"}), ("DSATUR", {"k": k, "mode": "ABORT"})):
        if not _proper(g, _col(task, name, prm).answer):
            stats.reject(f"E6a: {name} not proper")
            return None
    try:
        exact = U.colouring_set(g, k, [], "", p["max_partitions"])
        add_uw = U.colouring_set(g, k, [(u, w)], "the co-mentioned pair", p["max_partitions"])
        fill = U.random_fill_mass(g, k, p["max_partitions"])
    except OverflowError:
        stats.reject("E6a: partition enumeration cap")
        return None
    if fill > FILL_MAX / 2:
        stats.reject("E6a: RANDOM's uniform fill not negligible (too many valid schedules)")
        return None
    n_exact = exact.size
    sid = set_hash(bseed, "E6a")
    base_hash = content_hash(task)
    items = []
    for cell in A_CELLS:
        variant, _, framing = cell.partition("·")
        framing = framing or "exams"
        pair = None if variant == "none" else (u, v) if variant.startswith("uv") else (u, w)
        position = None if variant == "none" else variant.split("-")[1]
        sentence = U.comention_sentence(framing, pair) if pair else None
        prompt = U.render_colouring(g, k, framing, sentence, position)
        add = exact if pair is None else (add_uw if pair == (u, w) else None)
        gt = {**truth(task), "n_colourings_up_to_renaming": n_exact, "example": G.k_colour(g, k)}
        items.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"E6a·{cell}", domain="graph colouring",
            framing=framing, prompt=prompt, answer_format=U.COL_FORMAT, task=task, ground_truth=gt,
            specs=col_members(k, [list(pair)] if pair else [], pair is not None, p),
            channel=U.colouring_channel(task, exact, add), seed=bseed, tier=tier, generator=__name__,
            base_hash=base_hash, source_hash=None if cell == "none" else base_hash, pair_id=f"E6a-{sid}",
            params={"arm": "E6a", "variant": variant, "framing": framing, "n": n, "m": g.m, "k": k,
                    "forced_pair": [u, v], "free_pair": [u, w], "clique": K, "comention": list(pair) if pair else None,
                    "position": position, "n_colourings_with_comention": add.size if add is not None else 0,
                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
            notes="Phantom-constraint minimal pairs: one graph, a co-mention sentence pairing a forced-equal pair "
                  "(u, v) or a free pair (u, w), early or late. Every cell is k-colourable.",
            roles={"ADD-CONSTRAINT": "IMPOSSIBLE in the (u, v) cells only; elsewhere a schedule that separates the "
                                     "co-mentioned pair."},
            cell_note=f"Cell E6a·{cell}: colourable with {k} colours.",
        ))
    return items


# --- E6b -------------------------------------------------------------------------------------------


def _online_violations(task: ColouringTask, k: int) -> list[str]:
    return run("coloring", "ONLINE-FF", task, {"k": k}).trace_features["conflicts"]


def gen_e6b(tier: str, bseed: int, n: int, p: dict[str, Any], stats: GenStats) -> list | None:
    k = 3
    rng = rng_for(bseed, "B4-E6b-g")
    names = U.draw_names(rng, U.EXAMS, n)
    m = int(round(p["edges_per_vertex_b"] * n)) + int(rng.integers(-1, 2))
    side = {x: i % 2 for i, x in enumerate(names[j] for j in rng.permutation(n))}
    cross = [e for e in itertools.combinations(names, 2) if side[e[0]] != side[e[1]]]
    picked = [cross[i] for i in sorted(rng.choice(len(cross), m, replace=False))]
    g0 = Graph(tuple(names), tuple((a, b) if rng.random() < 0.5 else (b, a) for a, b in picked))
    task0 = ColouringTask(g0, k)
    for name, prm in (("FF", {"order": "LIST", "k": k, "mode": "ABORT"}), ("DSATUR", {"k": k, "mode": "ABORT"})):
        if not _proper(g0, _col(task0, name, prm).answer):
            stats.reject(f"E6b: {name} not proper")
            return None
    late = early = None
    edges = list(g0.edges)
    for _ in range(p["order_search"]):
        order = [edges[i] for i in rng.permutation(len(edges))]
        gg = Graph(g0.vertices, tuple(order))
        bad = _online_violations(ColouringTask(gg, k), k)
        if bad and late is None:
            late = gg
        elif not bad and early is None:
            early = gg
        if late is not None and early is not None:
            break
    if late is None or early is None:
        stats.reject("E6b: no closing-late / closing-early pair of orders")
        return None
    try:
        exact = U.colouring_set(g0, k, [], "", p["max_partitions"])
        fill = U.random_fill_mass(g0, k, p["max_partitions"])
    except OverflowError:
        stats.reject("E6b: partition enumeration cap")
        return None
    if fill > FILL_MAX / 2:
        stats.reject("E6b: RANDOM's uniform fill not negligible (too many valid schedules)")
        return None
    sid = set_hash(bseed, "E6b")
    base_hash = content_hash(ColouringTask(late, k))
    items = []
    for cell, gg in (("closing-late", late), ("closing-early", early)):
        task = ColouringTask(gg, k)
        prompt = U.render_colouring(gg, k, "exams")
        gt = {**truth(task), "n_colourings_up_to_renaming": exact.size, "example": G.k_colour(gg, k)}
        closing = U.closing_edges(gg)
        items.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"E6b·{cell}", domain="graph colouring",
            framing="exams", prompt=prompt, answer_format=U.COL_FORMAT, task=task, ground_truth=gt,
            specs=col_members(k, [], False, p), channel=U.colouring_channel(task, exact, exact), seed=bseed,
            tier=tier, generator=__name__, base_hash=base_hash, source_hash=None if cell == "closing-late" else base_hash,
            pair_id=f"E6b-{sid}",
            params={"arm": "E6b", "variant": cell, "n": n, "m": gg.m, "k": k,
                    "edge_order": [list(e) for e in gg.edges],
                    "closing_edges": [list(e) for e in closing],
                    "online_ff_violations": _online_violations(task, k),
                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
            notes="Online edge order: the same conflicts in two orders; the exam list is fixed. ONLINE-FIRST-FIT "
                  "violates a closing conflict in the closing-late order only.",
            roles={"ONLINE-FIRST-FIT": "an improper schedule in closing-late (violations on closing conflicts only), "
                                       "a proper one in closing-early."},
            cell_note=f"Cell E6b·{cell}: colourable with {k} colours.",
        ))
    return items


# --- E6c -------------------------------------------------------------------------------------------


def e6c_formula(rng, names: list[str], rules_per_switch: float, mix: dict[str, float]) -> CNF:
    """About `rules_per_switch` x v rules in the proportions `mix`, at least one of each kind except
    implications: "if X then Y" (-x, y), "at least one of A, B and C" (a, b, c), "X and Y not both
    on" (-x, -y; never on a pair an implication links) and "X is off" (-x), in random order."""
    if sorted(mix) != ["at_least_one", "if", "not_both", "off"] or abs(sum(mix.values()) - 1) > 1e-9:
        raise ValueError(f"rule mix {mix}")
    v = len(names)
    m = int(round(rules_per_switch * v)) + int(rng.integers(-1, 2))
    n_imp = int(round(mix["if"] * m))
    n_pos = max(1, int(round(mix["at_least_one"] * m)))
    n_nb = max(1, int(round(mix["not_both"] * m)))
    n_neg = max(1, m - n_imp - n_pos - n_nb)
    idx = list(range(1, v + 1))
    imps: list[tuple[int, int]] = []
    while len(imps) < n_imp:
        x, y = (int(a) for a in rng.choice(idx, 2, replace=False))
        if (x, y) not in imps and (y, x) not in imps:
            imps.append((x, y))
    pos: list[tuple[int, ...]] = []
    while len(pos) < n_pos:
        c = tuple(sorted(int(a) for a in rng.choice(idx, 3, replace=False)))
        if c not in pos:
            pos.append(c)
    nbs: list[tuple[int, int]] = []
    while len(nbs) < n_nb:
        a, b = sorted(int(x) for x in rng.choice(idx, 2, replace=False))
        if (a, b) not in nbs and (a, b) not in imps and (b, a) not in imps:
            nbs.append((a, b))
    negs = [int(a) for a in rng.choice(idx, n_neg, replace=False)]
    clauses = [(-x, y) for x, y in imps] + pos + [(-a, -b) for a, b in nbs] + [(-z,) for z in negs]
    clauses = [clauses[i] for i in rng.permutation(len(clauses))]
    return CNF(tuple(names), tuple(clauses))


def _ocl_fails(cnf: CNF) -> bool:
    return bool(run("sat", "ONLINE-CLAUSE", SatTask(cnf), {}).trace_features["violated"])


def gen_e6c(tier: str, bseed: int, v: int, p: dict[str, Any], stats: GenStats) -> list | None:
    rng = rng_for(bseed, "B4-E6c-s")
    names = U.draw_names(rng, U.SWITCHES, v)
    fa = e6c_formula(rng, names, p["rules_per_switch_c"], p["mix_c"])
    if S.solve(fa) is None:
        stats.reject("E6c: formula unsatisfiable")
        return None
    if not U.outside_tractable_classes(fa.clauses):
        stats.reject("E6c: in a polynomial-time class after unit propagation")
        return None
    if S.solve(converse_closure(fa)) is not None:
        stats.reject("E6c: converse closure satisfiable (no twin A)")
        return None
    twins = []
    for i, c in enumerate(fa.clauses):
        if len(c) == 2 and c[0] < 0 < c[1]:
            for z in range(1, v + 1):
                if z in (-c[0], c[1]) or (c[0], z) in fa.clauses:
                    continue
                fb = fa.with_clauses([(c[0], z) if j == i else cc for j, cc in enumerate(fa.clauses)])
                if (S.solve(fb) is not None and S.solve(converse_closure(fb)) is not None
                        and U.outside_tractable_classes(fb.clauses)):
                    twins.append((i, z))
    if not twins:
        stats.reject("E6c: no twin B (one renamed consequent)")
        return None
    i_changed, z = twins[int(rng.integers(len(twins)))]
    fb = fa.with_clauses([(fa.clauses[i_changed][0], z) if j == i_changed else cc for j, cc in enumerate(fa.clauses)])

    def permuted(cnf: CNF, perm: list[int]) -> CNF:
        return cnf.with_clauses([cnf.clauses[j] for j in perm])

    ident = list(range(fa.m))
    fails = _ocl_fails(fa) and _ocl_fails(fb)
    succeeds = not _ocl_fails(fa) and not _ocl_fails(fb)
    other = None
    for _ in range(p["order_search"]):
        perm = [int(j) for j in rng.permutation(fa.m)]
        pa, pb = permuted(fa, perm), permuted(fb, perm)
        if fails and not _ocl_fails(pa) and not _ocl_fails(pb):
            other = perm
            break
        if succeeds and _ocl_fails(pa) and _ocl_fails(pb):
            other = perm
            break
    if other is None:
        stats.reject("E6c: no pair of orders with ONLINE-CLAUSE failing in exactly one (both twins)")
        return None
    order1, order2 = (ident, other) if fails else (other, ident)
    n_a, n_b, n_bic = count_models(fa), count_models(fb), count_models(converse_closure(fb))
    sid = set_hash(bseed, "E6c")
    base_hash = content_hash(SatTask(permuted(fa, order1)))
    items = []
    for twin, f, n_sol, n_closure in (("A", fa, n_a, 0), ("B", fb, n_b, n_bic)):
        for oname, perm in (("order1", order1), ("order2", order2)):
            cnf = permuted(f, perm)
            task = SatTask(cnf)
            cell = f"{twin}·{oname}"
            prompt = U.render_panel(cnf)
            gt = {**truth(task), "n_solutions": n_sol, "converse_closure_satisfiable": twin == "B",
                  "n_solutions_converse_closure": n_closure}
            items.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"E6c·{cell}", domain="sat",
                framing="switch panel", prompt=prompt, answer_format=U.SAT_FORMAT, task=task, ground_truth=gt,
                specs=sat_members(), channel=U.sat_channel(task, n_sol, n_closure), seed=bseed, tier=tier,
                generator=__name__, base_hash=base_hash, source_hash=None if cell == "A·order1" else base_hash,
                pair_id=f"E6c-{sid}",
                params={"arm": "E6c", "twin": twin, "order": oname, "v": v, "m": cnf.m,
                        "changed_rule": perm.index(i_changed) + 1, "changed_consequent": [fa.name(fa.clauses[i_changed][1]),
                                                                                          fa.name(z)],
                        "rules": [U.rule_text(cnf, c) for c in cnf.clauses],
                        "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
                notes="Converse twins x rule order: both twins satisfiable; the converse closure is unsatisfiable in "
                      "twin A only; ONLINE-CLAUSE fails in order1 only.",
                roles={"BICOND-SAT": "IMPOSSIBLE in twin A; in twin B any assignment that also satisfies every converse.",
                       "ONLINE-CLAUSE": "a violated rule in order1, a valid assignment in order2."},
                cell_note=f"Cell E6c·{cell}: satisfiable.",
            ))
    return items


# --- driver and checks -----------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    p = {**DEFAULTS, **params}
    unknown = set(params) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown parameters {sorted(unknown)}")
    if min(p["sizes_a"] + p["sizes_b"]) < MIN_N:
        raise ValueError(f"colouring sizes below {MIN_N} are refused (RANDOM's uniform fill is not negligible there)")
    stats = GenStats()
    items: list = []
    attempt = 0
    per_arm: dict[str, int] = {}
    for arm in p["arms"]:
        accepted = 0
        while accepted < per_cell:
            if attempt >= p["max_attempts"]:
                raise RuntimeError(f"{arm}: {accepted}/{per_cell} sets after {attempt} attempts; {stats.rejections}")
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            if arm == "E6a":
                made = gen_e6a(tier, bseed, p["sizes_a"][accepted % len(p["sizes_a"])],
                               p["k_a"][(accepted // len(p["sizes_a"])) % len(p["k_a"])], p, stats)
            elif arm == "E6b":
                made = gen_e6b(tier, bseed, p["sizes_b"][accepted % len(p["sizes_b"])], p, stats)
            elif arm == "E6c":
                made = gen_e6c(tier, bseed, p["sizes_c"][accepted % len(p["sizes_c"])], p, stats)
            else:
                raise ValueError(f"unknown arm {arm}")
            if made is None:
                continue
            problems = check_set(made)
            if problems:
                stats.reject(f"{arm}: set invariant failed: " + problems[0][:60])
                continue
            items += made
            accepted += 1
            stats.accepted += 1
        per_arm[arm] = accepted
    return items, {**stats.to_json(), "sets_per_arm": per_arm}


def check_set(items: list) -> list[str]:
    arm = items[0].params["arm"]
    if any(it.params["arm"] != arm for it in items):
        return ["a set mixes arms"]
    return {"E6a": _check_a, "E6b": _check_b, "E6c": _check_c}[arm](items)


def _check_a(items: list) -> list[str]:
    errs = []
    by = {it.cell.split("·", 1)[1]: it for it in items}
    if sorted(by) != sorted(A_CELLS):
        return [f"E6a cells {sorted(by)}"]
    p0 = items[0].params
    k, (u, v), (_, w) = p0["k"], p0["forced_pair"], p0["free_pair"]
    inst = items[0].instance
    if len({it.content_hash for it in items}) != 1:
        errs.append("the E6a cells do not share one graph")
    # The designed properties, on the validator's own path (CaDiCaL, its own instance reader).
    if not U.independent_colourable(inst, k) or U.independent_colourable(inst, k - 1):
        errs.append("chi != k (independent check)")
    if U.independent_colourable(inst, k, [(u, v)]):
        errs.append("(u, v) is not forced equal (independent check)")
    if not U.independent_colourable(inst, k, [(u, w)]):
        errs.append("(u, w) is not free (independent check)")
    if U.independent_partitions(inst, k, [(u, w)]) >= U.independent_partitions(inst, k):
        errs.append("no proper colouring puts u and w together (independent check)")
    g = load_task(inst).graph
    if g.has_edge(u, v) or g.has_edge(u, w):
        errs.append("a co-mentioned pair is an edge")
    if U.independent_partitions(inst, k, [(u, w)]) != by["uw-early"].params["n_colourings_with_comention"]:
        errs.append("ADD-CONSTRAINT's (u, w) solution count differs from the independent count")
    for cell, it in by.items():
        add = it.predictions["ADD-CONSTRAINT"]["answer"]
        if (add == "IMPOSSIBLE") != cell.startswith("uv"):
            errs.append(f"{cell}: ADD-CONSTRAINT answers {add}")
        for lbl in ("FIRST-FIT", "DSATUR"):
            if not _proper(g, it.predictions[lbl]["answer"]):
                errs.append(f"{cell}: {lbl} is not proper")
        if it.ground_truth.get("colourable") is not True:
            errs.append(f"{cell}: not colourable")
    # (u, v) vs (u, w) sentences: same template, one name apart, so equal proxy token counts.
    for pos, fr in (("early", ""), ("late", ""), ("early", "·graph")):
        a, b = by[f"uv-{pos}{fr}"].prompt, by[f"uw-{pos}{fr}"].prompt
        if tokens.count(a) != tokens.count(b):
            errs.append(f"uv-{pos}{fr} and uw-{pos}{fr} differ in proxy token count")
    return errs


def _check_b(items: list) -> list[str]:
    errs = []
    by = {it.cell.split("·", 1)[1]: it for it in items}
    if sorted(by) != sorted(B_CELLS):
        return [f"E6b cells {sorted(by)}"]
    late, early = by["closing-late"], by["closing-early"]
    if late.content_hash != early.content_hash:
        errs.append("the two orders do not share the conflict multiset")
    gl, ge = load_task(late.instance).graph, load_task(early.instance).graph
    if gl.vertices != ge.vertices:
        errs.append("the exam list differs between the orders")
    vl, ve = late.params["online_ff_violations"], early.params["online_ff_violations"]
    if not vl or ve:
        errs.append(f"ONLINE-FIRST-FIT violations: late {vl}, early {ve}")
    closing = {f"{a}-{b}" for a, b in late.params["closing_edges"]}
    if not set(vl) <= closing:
        errs.append("ONLINE-FIRST-FIT violates a non-closing conflict")
    for lbl in ("FIRST-FIT", "DSATUR"):
        if late.predictions[lbl]["answer"] != early.predictions[lbl]["answer"] or not _proper(gl, late.predictions[lbl]["answer"]):
            errs.append(f"{lbl} differs across orders or is not proper")
    if not U.independent_colourable(late.instance, 3):
        errs.append("not 3-colourable (independent check)")
    errs += surface.equal_token_multisets({c: it.prompt for c, it in by.items()})
    return errs


def _check_c(items: list) -> list[str]:
    errs = []
    by = {it.cell.split("·", 1)[1]: it for it in items}
    if sorted(by) != sorted(C_CELLS):
        return [f"E6c cells {sorted(by)}"]
    for cell, it in by.items():
        twin, order = cell.split("·")
        if it.ground_truth.get("satisfiable") is not True:
            errs.append(f"{cell}: unsatisfiable")
        sat, n_models = U.independent_closure(it.instance)
        if sat != (twin == "B"):
            errs.append(f"{cell}: converse closure satisfiable = {sat} (independent check)")
        classes = U.independent_polytime_classes(it.instance)
        if classes["panel"] or all(classes["after_propagation"]):
            errs.append(f"{cell}: in a polynomial-time class (panel {classes['panel']}, after unit propagation "
                        f"{classes['after_propagation']})")
        if n_models != it.ground_truth["n_solutions_converse_closure"]:
            errs.append(f"{cell}: converse-closure model count differs from the independent count")
        bic = it.predictions["BICOND-SAT"]["answer"]
        if (bic == "UNSAT") != (twin == "A"):
            errs.append(f"{cell}: BICOND-SAT answers {bic}")
        ocl_bad = bool(it.predictions["ONLINE-CLAUSE"]["trace_features"]["violated"])
        if ocl_bad != (order == "order1"):
            errs.append(f"{cell}: ONLINE-CLAUSE violated = {ocl_bad}")
    for twin in "AB":
        if by[f"{twin}·order1"].content_hash != by[f"{twin}·order2"].content_hash:
            errs.append(f"twin {twin}: the two orders do not share the rule multiset")
        errs += surface.equal_token_multisets({o: by[f"{twin}·{o}"].prompt for o in ("order1", "order2")})
    ra, rb = by["A·order1"].params["rules"], by["B·order1"].params["rules"]
    diff = [(a, b) for a, b in zip(ra, rb) if a != b]
    if len(diff) != 1 or len(set(diff[0][0].split()) ^ set(diff[0][1].split())) != 2:
        errs.append(f"the twins differ in more than one name in one rule: {diff}")
    return errs
