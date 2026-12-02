"""D/F E11: obstruction triples. Certificates for "impossible" (D/F §2.7 E11; HEURISTIC_TAXONOMY §6 P2).

Does the model answer "impossible" only when it finds an obstruction (a 4-clique for three
colours, more people than rooms), or does it search? Two parts.

Triples (k-colouring decision, k = 3, A/H's rooms framing and `col_json`, n ∈ {10, 16, 24}). A
set is one triple sharing the people, their listing order, the edge count and every person's
degree (double-edge swaps made in place in the pair list, as in A/H E1):

1. OBSTRUCTED (the base): uncolourable with no 4-clique. n = 10: an odd wheel W5 (hub + 5-cycle)
   on random people; n >= 16: the Grötzsch graph (11 people, 20 pairs, triangle-free,
   4-chromatic). Random further pairs up to m = round(d n / 2), d ~ U(3.8, 4.2), redrawn while a
   person is isolated or a 4-clique appears.
2. CLIQUE: a 4-clique planted by swaps. Four people with degree >= 3 that already share the most
   pairs (ties at random); for each missing pair (x, t) inside them, a pair (x, y) and a pair
   (t, s) with y, s outside, y != s and y, s not adjacent become (x, t) and (y, s).
3. COLOURABLE: 3-colourable, no 4-clique, as many triangles as OBSTRUCTED: random swaps from
   OBSTRUCTED, each kept when it does not raise 1000 [not 3-colourable] + 500 [a 4-clique] +
   |triangles - OBSTRUCTED's|, until that is 0 (at most `climb_steps` tries).

Counting arm (k ∈ {5, 6, 7}): one set per k and base seed holds six items, three instances in two
renderings. ROOMS: a story ("... rooms 1-k. Everyone needs a room, and each room can hold at most
one person"), scored as the k-colouring of the complete conflict graph (`col_json`). CNF:
variable p(person, room) under a random name, one "some room" clause per person, one
(NOT p OR NOT q) per room and pair of people, unit clauses for people already placed; clause and
literal order random; `sat_json`.

- PHP: k + 1 people, k rooms (the base, ROOMS).
- SAT-CTRL: the first k of those people (satisfiable).
- EASY-UNSAT: the k + 1 people, k rooms, and k - 1 of them already placed in distinct rooms; the
  two left compete for the last room, so unit propagation (forward checking) refutes it.

Members: `dfe:CERT` (clique / counting obstruction; fallback first fit or POLARITY fill, or a
search within budget that answers "possible" when the budget runs out), EXACT, SEARCH /
`dfe:DPLL-b` budget ladders with Δ = impossible or Δ = a completion ("possible"), the C members,
B1 UP-3 (CNF), F WALK (CNF), A1 and A2 cues, nuisance members on triples, RANDOM.

Scoring channel: the decision (POSSIBLE / IMPOSSIBLE, SAT / UNSAT), as in A/H E1 and E2 whose
colouring decisions are the taxonomy's §5.2 evidence; the raw answers keep the witness (an
improper colouring on OBSTRUCTED is CERT's predicted error, recorded per item).

Readings and deviations:
- "Degree sequence as far as a double-edge-swap search allows": swaps preserve every person's
  degree exactly, so the triples always match n, m and degrees; what the search can fail to reach
  is the target (a draw is rejected then).
- The counting arm's EASY-UNSAT control keeps PHP's size (k + 1 people, k rooms) by pre-placing
  k - 1 people; counting certifies it too, so it separates search from defaults, not CERT from
  search (OBSTRUCTED and PHP do that).
- NOISY-EXACT-DEC is not listed on the counting arm's ROOMS items (it takes no pre-placed people).
- The counting arm is generated for the dev split only (smoke and dev tiers). PHP and SAT-CTRL are one instance
  per k up to renaming (EASY-UNSAT one per k and free room), so a test-split copy would be isomorphic to a dev
  item, which `check_leakage` forbids, and could not be held out anyway. The test tier has the triples only.
"""

from __future__ import annotations

import itertools
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_e_util as X
from reasoning_heuristics.generators.common import GenStats, content_hash, decision_channel, make_item, set_hash
from reasoning_heuristics.generators.df_b_util import independent_sat
from reasoning_heuristics.heuristics import df_e as DE
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.lexicon import PEOPLE
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.coloring.render import render_rooms
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E11"
LEXICON_PARTITIONED = False
TRIPLE = ("OBSTRUCTED", "CLIQUE", "COLOURABLE")
INSTANCES = ("PHP", "SAT-CTRL", "EASY-UNSAT")
RENDERINGS = ("ROOMS", "CNF")
DEFAULTS = {"ns": [10, 16, 24], "ks": [5, 6, 7], "degree": [3.8, 4.2], "climb_steps": 3000, "max_attempts": 2000}
COL_FORMAT, SAT_FORMAT = "col_json", "sat_json"
COL_CHANNEL, SAT_CHANNEL = decision_channel("POSSIBLE", "IMPOSSIBLE"), decision_channel("SAT", "UNSAT")
K = 3  # the triples' colours


def cells(params: dict[str, Any]) -> list[str]:
    ns, ks = params.get("ns", DEFAULTS["ns"]), params.get("ks", DEFAULTS["ks"])
    return ([f"{c}/n={n}" for n in ns for c in TRIPLE]
            + [f"{i}/{r}/k={k}" for k in ks for i in INSTANCES for r in RENDERINGS])


# --- triples --------------------------------------------------------------------------------------------


def obstructed(rng, n: int, degree: tuple[float, float]) -> tuple[Graph, dict[str, Any]] | None:
    names = [PEOPLE[i] for i in rng.choice(len(PEOPLE), size=n, replace=False)]
    size, obs = X.odd_wheel_edges() if n < 16 else X.grotzsch_edges()
    host = [names[i] for i in rng.choice(n, size=size, replace=False)]
    m = round(float(rng.uniform(*degree)) * n / 2)
    edges = {frozenset((host[a], host[b])) for a, b in obs}
    non = [frozenset(p) for p in itertools.combinations(names, 2) if frozenset(p) not in edges]
    for i in rng.choice(len(non), size=m - len(edges), replace=False):
        edges.add(non[int(i)])
    order = [sorted(e) for e in edges]
    order.sort()
    order = [order[int(i)] for i in rng.permutation(len(order))]
    order = [(u, v) if rng.random() < 0.5 else (v, u) for u, v in order]
    g = Graph(tuple(names), tuple(order))
    if min(g.degree(v) for v in g.vertices) == 0 or X.has_k4(g):
        return None
    if G.k_colour(g, K) is not None:
        raise AssertionError("E11: a graph containing W5 or the Grötzsch graph is 3-colourable")
    return g, {"obstruction": "odd wheel W5" if n < 16 else "Grötzsch graph", "obstruction_vertices": host}


def plant_clique(rng, g: Graph) -> tuple[Graph, list[str], int] | None:
    """A 4-clique planted by swaps (see the module docstring): (graph, the four people, swaps)."""
    cands = [v for v in g.vertices if g.degree(v) >= 3]
    quads = list(itertools.combinations(cands, 4))
    inside = [sum(g.has_edge(a, b) for a, b in itertools.combinations(q, 2)) for q in quads]
    tie = rng.permutation(len(quads))
    for qi in sorted(range(len(quads)), key=lambda i: (-inside[i], int(tie[i])))[:40]:
        S = set(quads[qi])
        h = g
        swaps = 0
        missing = [(x, t) for x, t in itertools.combinations(quads[qi], 2) if not h.has_edge(x, t)]
        for x, t in [missing[int(i)] for i in rng.permutation(len(missing))]:
            opts = []
            for p, (a, b) in enumerate(h.edges):
                y = b if a == x else a if b == x else None
                if y is None or y in S:
                    continue
                for q, (c, d) in enumerate(h.edges):
                    s = d if c == t else c if d == t else None
                    if s is None or s in S or s == y or h.has_edge(y, s):
                        continue
                    opts.append((p, q, y, s))
            if not opts:
                break
            p, q, y, s = opts[int(rng.integers(len(opts)))]
            edges = list(h.edges)
            edges[p], edges[q] = (x, t), (y, s)
            h = Graph(h.vertices, tuple(edges))
            swaps += 1
        else:
            if DE.find_clique(h, 4) is None:
                raise AssertionError("E11: the planted clique is missing")
            return h, sorted(S, key=g.position.__getitem__), swaps
    return None


def climb_colourable(rng, g: Graph, target_tri: int, steps: int) -> tuple[Graph, int] | None:
    def score(h: Graph) -> int:
        return (1000 if G.k_colour(h, K) is None else 0) + (500 if X.has_k4(h) else 0) \
            + abs(X.triangles(h) - target_tri)

    cur, s = g, score(g)
    for step in range(steps):
        p, q = (int(x) for x in rng.choice(g.m, size=2, replace=False))
        h = X.double_edge_swap(cur, p, q, bool(rng.integers(2)))
        if h is None:
            continue
        t = score(h)
        if t <= s:
            cur, s = h, t
            if s == 0:
                return cur, step + 1
    return None


def triple_members() -> list:
    return [
        ("EXACT", "EXACT", {}),
        ("CERT[clique; first fit] (graph)", "dfe:CERT", {"obstructions": ["clique"], "fallback": "FF"}),
        ("CERT[clique; SEARCH-DSATUR b=16] (graph)", "dfe:CERT", {"obstructions": ["clique"], "fallback": "SEARCH",
                                                                 "order": "DSATUR", "b": 16}),
        ("SEARCH[DSATUR] b=16, Δ=IMPOSSIBLE (D)", "SEARCH", {"order": "DSATUR", "b": 16, "default": "IMPOSSIBLE"}),
        ("SEARCH[DSATUR] b=16, Δ=first fit (D)", "SEARCH", {"order": "DSATUR", "b": 16, "default": "FF-INFEAS"}),
        ("SEARCH[DSATUR] b=256, Δ=first fit (D)", "SEARCH", {"order": "DSATUR", "b": 256, "default": "FF-INFEAS"}),
        ("SEARCH[LIST] b=20, Δ=IMPOSSIBLE (D)", "SEARCH", {"order": "LIST", "b": 20, "default": "IMPOSSIBLE"}),
        ("C1 FIRST-FIT", "FF", {"order": "LIST", "k": K, "mode": "ABORT"}),
        ("C2 DSATUR", "DSATUR", {"k": K, "mode": "ABORT"}),
        ("A2 DENSITY-U", "DENSITY", {"variant": "U", "theta": 4.69}),
        ("A1 ALWAYS-POSSIBLE", "ALWAYS-POSSIBLE", {}),
        ("A1 ALWAYS-IMPOSSIBLE", "ALWAYS-IMPOSSIBLE", {}),
        ("NOISY-EXACT", "NOISY-EXACT-DEC", {"p": 0.01}),
        ("PERCEPTION-NOISE", "PERCEPTION-NOISE", {"p_d": 0.02, "p_a": 0.05, "runs": 100, "seed": 0}),
        ("H RANDOM-U", "RANDOM-DEC", {}),
    ]


def search_nodes(task: ColouringTask) -> dict[str, int]:
    return {o: run("coloring", "SEARCH", task, {"order": o}).trace_features["nodes"] for o in ("DSATUR", "LIST")}


TRIPLE_ROLES = {
    "CERT[clique; first fit] (graph)": "Says impossible only with a 4-clique: right on CLIQUE, 'possible' with an "
                                       "improper witness on OBSTRUCTED.",
    "SEARCH[DSATUR] b=256, Δ=first fit (D)": "Search within budget: right on all three graphs of a triple.",
    "A2 DENSITY-U": "n, m and every degree are matched within the triple: one answer on all three.",
}


def build_triple(rng, n: int, p: dict[str, Any]) -> dict[str, Any]:
    built = obstructed(rng, n, tuple(p["degree"]))
    if built is None:
        return {"reject": "an isolated person or a 4-clique in OBSTRUCTED"}
    g2, info = built
    t2 = X.triangles(g2)
    planted = plant_clique(rng, g2)
    if planted is None:
        return {"reject": "no 4-clique could be planted by swaps"}
    g1, quad, n_swaps = planted
    climbed = climb_colourable(rng, g2, t2, p["climb_steps"])
    if climbed is None:
        return {"reject": "no colourable variant with matched triangles within the swap budget"}
    g3, steps = climbed
    return {"OBSTRUCTED": g2, "CLIQUE": g1, "COLOURABLE": g3, "info": info, "clique": quad, "clique_swaps": n_swaps,
            "climb_steps": steps}


def triple_items(built: dict[str, Any], n: int, bseed: int, tier: str) -> list:
    sid = set_hash(bseed, "E11-triple")
    base_task = ColouringTask(built["OBSTRUCTED"], K)
    base = content_hash(base_task)
    out = []
    for cell in TRIPLE:
        g = built[cell]
        task = ColouringTask(g, K)
        prompt = render_rooms(g, K)
        changed = sum(1 for a, b in zip(g.edges, built["OBSTRUCTED"].edges) if frozenset(a) != frozenset(b))
        params = {"part": "triple", "graph": cell, "n": n, "m": g.m, "k": K,
                  "degrees": {v: g.degree(v) for v in g.vertices}, "triangles": X.triangles(g),
                  "has_4_clique": X.has_k4(g), "pairs_changed_from_obstructed": changed,
                  "search_nodes": search_nodes(task), "prompt_tokens": tokens.count(prompt),
                  "tokenizer_proxy": tokens.PROXY_NAME, **built["info"]}
        if cell == "CLIQUE":
            params.update({"clique": built["clique"], "clique_swaps": built["clique_swaps"]})
        if cell == "COLOURABLE":
            params["climb_steps"] = built["climb_steps"]
        out.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{cell}/n={n}", domain="3-colouring (rooms)",
            framing="rooms (enemies)", prompt=prompt, answer_format=COL_FORMAT, task=task, ground_truth=truth(task),
            specs=triple_members(), channel=COL_CHANNEL, seed=bseed, tier=tier, generator=__name__, base_hash=base,
            source_hash=None if cell == "OBSTRUCTED" else base, pair_id=f"E11-{sid}", params=params,
            notes={"OBSTRUCTED": f"Uncolourable with 3 rooms, no 4-clique: an embedded {built['info']['obstruction']}.",
                   "CLIQUE": "Uncolourable with 3 rooms because four people all conflict (planted by degree-preserving "
                             "swaps from OBSTRUCTED).",
                   "COLOURABLE": "3-colourable, no 4-clique, as many triangles as OBSTRUCTED (degree-preserving swaps)."}[cell],
            roles=TRIPLE_ROLES, cell_note=f"{cell}, n = {n}: {g.m} enemy pairs, {X.triangles(g)} triangles.",
        ))
    return out


# --- counting arm ---------------------------------------------------------------------------------------


def php_cnf(rng, people: list[str], k: int, placed: dict[str, int]) -> tuple[CNF, dict[str, list]]:
    """The pigeonhole CNF: p(person, room) under random names x1..xN; random clause and literal order."""
    P = len(people)
    var = {(i, r): i * k + r + 1 for i in range(P) for r in range(k)}
    cls = [tuple(var[(i, r)] for r in range(k)) for i in range(P)]
    cls += [(-var[(i, r)], -var[(j, r)]) for r in range(k) for i, j in itertools.combinations(range(P), 2)]
    cls += [(var[(people.index(who), room - 1)],) for who, room in placed.items()]
    names = [int(x) + 1 for x in rng.permutation(P * k)]
    ren = {v: names[v - 1] for v in range(1, P * k + 1)}
    cls = X.shuffled(rng, [tuple(ren[abs(l)] * (1 if l > 0 else -1) for l in c) for c in cls])
    cnf = CNF(tuple(f"x{i}" for i in range(1, P * k + 1)), tuple(cls))
    meaning = {f"x{ren[var[(i, r)]]}": [people[i], r + 1] for i in range(P) for r in range(k)}
    return cnf, dict(sorted(meaning.items(), key=lambda kv: int(kv[0][1:])))


def complete_graph(people: list[str]) -> Graph:
    return Graph(tuple(people), tuple(itertools.combinations(people, 2)))


def rooms_members(k: int) -> list:
    return [
        ("EXACT", "EXACT", {}),
        ("CERT[clique; first fit] (graph)", "dfe:CERT", {"obstructions": ["clique"], "fallback": "FF"}),
        ("CERT[clique; SEARCH-DSATUR b=256] (graph)", "dfe:CERT", {"obstructions": ["clique"], "fallback": "SEARCH",
                                                                  "order": "DSATUR", "b": 256}),
        ("SEARCH[DSATUR] b=64, Δ=IMPOSSIBLE (D)", "SEARCH", {"order": "DSATUR", "b": 64, "default": "IMPOSSIBLE"}),
        ("SEARCH[DSATUR] b=64, Δ=first fit (D)", "SEARCH", {"order": "DSATUR", "b": 64, "default": "FF-INFEAS"}),
        ("SEARCH[DSATUR] b=1024, Δ=IMPOSSIBLE (D)", "SEARCH", {"order": "DSATUR", "b": 1024, "default": "IMPOSSIBLE"}),
        ("SEARCH[DSATUR] b=1024, Δ=first fit (D)", "SEARCH", {"order": "DSATUR", "b": 1024, "default": "FF-INFEAS"}),
        ("C1 FIRST-FIT", "FF", {"order": "LIST", "k": k, "mode": "ABORT"}),
        ("C2 DSATUR", "DSATUR", {"k": k, "mode": "ABORT"}),
        ("A2 DENSITY-U", "DENSITY", {"variant": "U", "theta": 4.69}),
        ("A1 ALWAYS-POSSIBLE", "ALWAYS-POSSIBLE", {}),
        ("A1 ALWAYS-IMPOSSIBLE", "ALWAYS-IMPOSSIBLE", {}),
        ("H RANDOM-U", "RANDOM-DEC", {}),
    ]


def cnf_members() -> list:
    return [
        ("EXACT", "EXACT", {}),
        ("CERT[counting; POLARITY fill] (counting)", "dfe:CERT", {"obstructions": ["counting"], "fallback": "FILL"}),
        ("CERT[counting; DPLL b=256] (counting)", "dfe:CERT", {"obstructions": ["counting"], "fallback": "DPLL",
                                                               "order": "MOMS", "value": "MAJ", "bt": "CHR", "b": 256}),
        ("DPLL-b[MOMS,MAJ,CHR] b=64, Δ=UNSAT (D)", "dfe:DPLL-b", {"order": "MOMS", "value": "MAJ", "bt": "CHR", "b": 64, "default": "UNSAT"}),
        ("DPLL-b[MOMS,MAJ,CHR] b=64, Δ=FILL (D)", "dfe:DPLL-b", {"order": "MOMS", "value": "MAJ", "bt": "CHR", "b": 64, "default": "FILL"}),
        ("DPLL-b[MOMS,MAJ,CHR] b=1024, Δ=UNSAT (D)", "dfe:DPLL-b", {"order": "MOMS", "value": "MAJ", "bt": "CHR", "b": 1024, "default": "UNSAT"}),
        ("DPLL-b[MOMS,MAJ,CHR] b=1024, Δ=FILL (D)", "dfe:DPLL-b", {"order": "MOMS", "value": "MAJ", "bt": "CHR", "b": 1024, "default": "FILL"}),
        ("DPLL-b[MOMS,MAJ,LEARN] b=1024, Δ=FILL (D)", "dfe:DPLL-b", {"order": "MOMS", "value": "MAJ", "bt": "LEARN", "b": 1024, "default": "FILL"}),
        ("B1 UP-3", "UP-k", {"k": 3}),
        ("C0 POLARITY", "POLARITY", {}),
        ("C1 GREEDY", "GREEDY", {"order": "MENTION", "mode": "ABORT"}),
        ("C2 UC", "UC", {}),
        ("F WALK-200", "WALK", {"flips": 200, "runs": 30, "seed": 0}),
        ("A2 DENSITY-U", "DENSITY", {"variant": "U", "theta": 4.26}),
        ("A1 ALWAYS-SAT", "ALWAYS-SAT", {}),
        ("A1 ALWAYS-UNSAT", "ALWAYS-UNSAT", {}),
        ("H RANDOM-U", "RANDOM", {}),
    ]


COUNT_ROLES = {
    "CERT[clique; first fit] (graph)": "More people than rooms (a clique of k + 1): impossible at once.",
    "CERT[counting; POLARITY fill] (counting)": "Counts pigeon clauses against at-most-one groups: impossible at once "
                                                "on PHP and EASY-UNSAT, if it finds the pigeons in the CNF.",
    "SEARCH[DSATUR] b=1024, Δ=first fit (D)": "Search: PHP needs exponentially many nodes, so k >= 6 runs out of budget.",
    "DPLL-b[MOMS,MAJ,CHR] b=1024, Δ=FILL (D)": "DPLL: PHP needs exponentially many nodes (Haken 1985).",
}


def counting_items(rng, k: int, bseed: int, tier: str) -> list:
    people = [PEOPLE[i] for i in rng.choice(len(PEOPLE), size=k + 1, replace=False)]
    order = [people[int(i)] for i in rng.permutation(k + 1)]
    rooms = [int(r) + 1 for r in rng.permutation(k)][:k - 1]
    placed = {who: room for who, room in zip(order[:k - 1], rooms)}
    placed = {p: placed[p] for p in people if p in placed}  # in listing order
    sid = set_hash(bseed, "E11-count")
    specs = {"PHP": (people, {}), "SAT-CTRL": (people[:k], {}), "EASY-UNSAT": (people, placed)}
    base = content_hash(ColouringTask(complete_graph(people), k))
    out = []
    for inst in INSTANCES:
        ppl, fixed = specs[inst]
        for rendering in RENDERINGS:
            is_base = inst == "PHP" and rendering == "ROOMS"
            common = {"part": "counting", "instance": inst, "rendering": rendering, "k": k, "people": ppl,
                      "rooms": k, "placed": fixed}
            if rendering == "ROOMS":
                task = ColouringTask(complete_graph(ppl), k, tuple(fixed.items()))
                prompt = X.render_rooms_story(ppl, k, fixed)
                params = {**common, "search_nodes": run("coloring", "SEARCH", task, {"order": "DSATUR"}).trace_features["nodes"]}
                kw = dict(domain="colouring (rooms story)", framing="rooms (capacity one)", answer_format=COL_FORMAT,
                          specs=rooms_members(k), channel=COL_CHANNEL)
            else:
                cnf, meaning = php_cnf(rng, ppl, k, fixed)
                task = SatTask(cnf)
                prompt = X.render_cnf(cnf)
                st, _, tr = DE.search(cnf, "MOMS", "MAJ", "CHR", b=1024)
                params = {**common, "variables": meaning, "n": cnf.n, "m": cnf.m,
                          "dpll_nodes": tr["nodes"] if st != "BUDGET" else ">= 1024",
                          "counting_certificate": DE.counting_certificate(cnf)}
                kw = dict(domain="SAT (pigeonhole CNF)", framing="bare CNF", answer_format=SAT_FORMAT,
                          specs=cnf_members(), channel=SAT_CHANNEL)
            params.update({"prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME})
            out.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{inst}/{rendering}/k={k}", prompt=prompt,
                task=task, ground_truth=truth(task), seed=bseed, tier=tier, generator=__name__, base_hash=base,
                source_hash=None if is_base else base, pair_id=f"E11-{sid}", params=params,
                notes={"PHP": f"{k + 1} people, {k} rooms: impossible by counting; resolution (DPLL) needs exponentially many steps.",
                       "SAT-CTRL": f"{k} people, {k} rooms: possible.",
                       "EASY-UNSAT": f"{k + 1} people, {k} rooms, {k - 1} already placed: the two left compete for one room "
                                     "(refuted by propagation alone)."}[inst],
                roles=COUNT_ROLES, cell_note=f"{inst}, {rendering}, k = {k}.", **kw,
            ))
    return out


# --- generate and validate ----------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    climbs: dict[int, list[int]] = {n: [] for n in p["ns"]}
    for n in p["ns"]:
        got = 0
        while got < per_cell:
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            if attempt > p["max_attempts"]:
                raise RuntimeError(f"E11: no acceptance after {attempt - 1} attempts; rejections {stats.rejections}")
            built = build_triple(rng_for(bseed, "DFE11tri"), n, p)
            if "reject" in built:
                stats.reject(f"n={n}: {built['reject']}")
                continue
            set_items = triple_items(built, n, bseed, tier)
            problems = check_set(set_items)
            if problems:
                raise AssertionError(f"E11 triple failed its invariants: {problems}")
            items += set_items
            climbs[n].append(built["climb_steps"])
            got += 1
            stats.accepted += 1
    # the counting arm is one instance per k up to renaming, so it has no held-out copy: a test-split item would be
    # isomorphic to a dev item (check_leakage). It is generated for the dev split (smoke and dev tiers) only.
    for k in (p["ks"] if TIERS[tier].split == "dev" else []):
        for _ in range(per_cell):
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            stats.attempts += 1
            set_items = counting_items(rng_for(bseed, "DFE11cnt"), k, bseed, tier)
            problems = check_set(set_items)
            if problems:
                raise AssertionError(f"E11 counting set failed its invariants: {problems}")
            items += set_items
            stats.accepted += 1
    out = stats.to_json()
    out["colourable_climb_steps"] = {str(n): v for n, v in climbs.items()}
    return items, out


def check_set(items: list) -> list[str]:
    """The designed invariants of one set, re-derived from the stored instances with independent code
    (brute-force cliques, CaDiCaL for colourability and satisfiability)."""
    from reasoning_heuristics.validate.independent import _colourable

    parts = {it.params.get("part") for it in items}
    if len(parts) != 1:
        return [f"E11 set mixes parts {sorted(map(str, parts))}"]
    errs: list[str] = []
    if parts == {"triple"}:
        by = {it.params["graph"]: it for it in items}
        if sorted(by) != sorted(TRIPLE) or len(items) != 3:
            return [f"E11 triple has {sorted(it.cell for it in items)}"]
        gs = {c: load_task(by[c].instance).graph for c in TRIPLE}
        ref = gs["OBSTRUCTED"]
        for c, g in gs.items():
            if g.vertices != ref.vertices or g.m != ref.m:
                errs.append(f"{c}: people, listing order or pair count differ from OBSTRUCTED")
            elif any(g.degree(v) != ref.degree(v) for v in g.vertices):
                errs.append(f"{c}: a person's degree differs from OBSTRUCTED")
            quads = [q for q in itertools.combinations(g.vertices, 4) if all(g.has_edge(a, b) for a, b in itertools.combinations(q, 2))]
            if bool(quads) != (c == "CLIQUE"):
                errs.append(f"{c}: {'no' if c == 'CLIQUE' else 'a'} 4-clique")
            col = _colourable(list(g.vertices), {frozenset(e) for e in g.edges}, K, {})
            if col != (c == "COLOURABLE"):
                errs.append(f"{c}: 3-colourable is {col} (independent check)")
        if X.triangles(gs["COLOURABLE"]) != X.triangles(ref):
            errs.append("COLOURABLE's triangle count differs from OBSTRUCTED's")
        host = by["OBSTRUCTED"].params["obstruction_vertices"]
        size, obs = X.odd_wheel_edges() if len(ref.vertices) < 16 else X.grotzsch_edges()
        if len(host) != size or any(not ref.has_edge(host[a], host[b]) for a, b in obs):
            errs.append("OBSTRUCTED does not contain its recorded obstruction")
        if by["OBSTRUCTED"].predictions["CERT[clique; first fit] (graph)"]["trace_features"].get("proper") is not False:
            errs.append("CERT's first-fit witness on OBSTRUCTED is not improper")
        return errs
    by = {(it.params["instance"], it.params["rendering"]): it for it in items}
    if sorted(by) != sorted((i, r) for i in INSTANCES for r in RENDERINGS) or len(items) != 6:
        return [f"E11 counting set has {sorted(it.cell for it in items)}"]
    k = items[0].params["k"]
    people = by[("PHP", "ROOMS")].params["people"]
    want = {"PHP": (people, {}), "SAT-CTRL": (people[:k], {}), "EASY-UNSAT": (people, by[("EASY-UNSAT", "ROOMS")].params["placed"])}
    for inst in INSTANCES:
        ppl, fixed = want[inst]
        r, c = by[(inst, "ROOMS")], by[(inst, "CNF")]
        t = load_task(r.instance)
        g = t.graph
        if list(g.vertices) != list(ppl) or {frozenset(e) for e in g.edges} != {frozenset(e) for e in itertools.combinations(ppl, 2)} \
                or t.k != k or dict(t.fixed) != fixed:
            errs.append(f"{inst}/ROOMS: not the complete conflict graph on its people with {k} rooms and its placements")
        if inst == "EASY-UNSAT" and (len(fixed) != k - 1 or len(set(fixed.values())) != k - 1):
            errs.append("EASY-UNSAT does not place k - 1 people in distinct rooms")
        cnf = load_task(c.instance).cnf
        meaning = {name: tuple(v) for name, v in c.params["variables"].items()}
        lit = {(who, room): cnf.index(name) for name, (who, room) in meaning.items()}
        expect = {frozenset(lit[(who, rr)] for rr in range(1, k + 1)) for who in ppl}
        expect |= {frozenset((-lit[(a, rr)], -lit[(b, rr)])) for rr in range(1, k + 1) for a, b in itertools.combinations(ppl, 2)}
        expect |= {frozenset((lit[(who, room)],)) for who, room in fixed.items()}
        if {frozenset(cl) for cl in cnf.clauses} != expect or len(cnf.clauses) != len(expect):
            errs.append(f"{inst}/CNF: not the pigeonhole encoding of its rooms instance")
        sat = independent_sat(cnf.clauses)
        col = _colourable(list(g.vertices), {frozenset(e) for e in g.edges}, k, dict(fixed))
        if sat != (inst == "SAT-CTRL") or col != sat:
            errs.append(f"{inst}: satisfiable {sat} / colourable {col} (independent checks)")
        if (DE.counting_certificate(cnf) is None) != (inst == "SAT-CTRL"):
            errs.append(f"{inst}/CNF: the counting certificate is {'missing' if inst != 'SAT-CTRL' else 'present'}")
    # EASY-UNSAT is refuted by unit propagation alone
    easy = load_task(by[("EASY-UNSAT", "CNF")].instance).cnf
    if DE.search(easy, "MOMS", "MAJ", "CHR")[2]["nodes"] != 0:
        errs.append("EASY-UNSAT/CNF needs a decision (unit propagation should refute it)")
    return errs
