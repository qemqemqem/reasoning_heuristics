"""E E3: computation tree vs ball, cycle-parity covers (COVER) [diagnostic] (E §2.8 E3, §2.13).

Pairs (U, S) on the same names: U = two disjoint odd m-cycles (not two-colourable), S = one even
2m-cycle (two-colourable). S is U re-wired at one random position r: the edges (a_r, a_{r+1})
and (b_r, b_{r+1}) become (a_r, b_{r+1}) and (b_r, a_{r+1}), so S is the connected 2-lift of C_m
and U the trivial one. Both have 2m nodes of degree 2 and the same name multiset in the edge
list, and every radius-r ball is a path for r < (m - 1)/2.

Factors (cells m × anchoring × domain × member = 7 × 2 × 2 × 2 = 56):
- m ∈ {3, 5, ..., 15};
- anchoring: none, or "a_i is on team A, b_i is on team B" for a random i (one anchor per cycle
  in U; antipodal in S, where the distance m is odd, so S stays two-colourable); identical
  anchor strings in both members;
- domain:
  - COL: "Can everyone be split into two teams so that no two people who clash are on the same
    team?" (k = 2, anchors as fixed colours; team A = colour 1), plus a bipartite distractor
    (20 people, 24 clashes, every person in a clash, even cycles only), the same within a pair;
  - SAT: each clash as the ≠-pair (x or y), (not x or not y); anchors as unit clauses (a_i),
    (not b_i); plus a satisfiable random 3-SAT filler (20 variables, α = 2), the same within a
    pair. Following the example library, the SAT rendering has the filler but no bipartite
    distractor.
- Edges / clauses are shuffled together with the distractor / filler (a cycle is never contiguous
  text) and written in a random orientation / literal order; the order is the same within a pair
  except that the two re-wired edges keep their slots.

Answers: decision JSON ({"possible": ...} / {"satisfiable": ...}) on the decision channel. The
doc asks for one word, yes / no; the JSON decision formats are the ones the scorer reads for
colouring and SAT decisions, and the decision is still one token.

Members (decision versions; E §1.3 and the E3 table): EXACT; E BP-t and WP-t (t = 2, 4, 6, 8);
E LOCAL-EXACT-r (r = 1, 3, 5); B1 UP-k on SAT (k = 2, 4, 6, 8); C1 FIRST-FIT / GREEDY in mention
order; C2 DSATUR / UC; F WALK (SAT); H RANDOM; A1 constants; NOISY-EXACT and PERCEPTION-NOISE.
The knees are what the reference implementations compute, recorded per item
(`params.contradiction_round`, `params.local_exact_radius`): anchored WP / BP / UP find U's
contradiction iff t ≥ (m + 1)/2 (m ≤ 2t − 1) and LOCAL-EXACT-r sees U's odd cycle iff r ≥ (m − 1)/2 (both
anchorings); the doc's tables state "m ≤ 2t + 1" for E-MP in one place and "2t − 1" in another,
and leave the off-by-one to the implementation, as here.

Lineage: U is the set's base; S is derived from it (the re-wiring is the manipulation).

Not built: the doc's thinking-budget conditions (runner conditions, not items). F MIN-CONFLICTS
for colouring is not in the zoo, so F is listed on SAT items only.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.counterfactual import surface
from reasoning_heuristics.generators import mp_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, decision_channel, make_item, set_hash
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.lexicon import PEOPLE
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "E", "E3"
LEXICON_PARTITIONED = False
MEMBERS_OF_PAIR = ("U", "S")
DEFAULTS = {"ms": [3, 5, 7, 9, 11, 13, 15], "anchorings": ["anch", "unanch"], "domains": ["COL", "SAT"],
            "distractor_nodes": 20, "distractor_edges": 24, "filler_vars": 20, "filler_alpha": 2.0,
            "ts": [2, 4, 6, 8], "rs": [1, 3, 5], "max_attempts": 2000}
SALT = "E-E3-cover"


def cells(params: dict[str, Any]) -> list[str]:
    p = {**DEFAULTS, **params}
    return [f"{dom}/m={m}/{a}/{u}" for dom in p["domains"] for m in p["ms"] for a in p["anchorings"] for u in MEMBERS_OF_PAIR]


# --- structure ---------------------------------------------------------------------------------------


def cycle_edges(m: int, r: int, which: str) -> list[tuple[tuple[str, int], tuple[str, int]]]:
    """Edges on abstract nodes ("a", i) / ("b", i). U: two m-cycles; S: re-wired at position r.
    Returned in slot order: the 2m - 2 shared edges, then the two edges that differ."""
    shared = [((c, i), (c, (i + 1) % m)) for c in "ab" for i in range(m) if i != r]
    if which == "U":
        diff = [(("a", r), ("a", (r + 1) % m)), (("b", r), ("b", (r + 1) % m))]
    else:
        diff = [(("a", r), ("b", (r + 1) % m)), (("b", r), ("a", (r + 1) % m))]
    return shared + diff


def bipartite_distractor(rng, nodes: int, edges: int) -> list[tuple[int, int]]:
    """A random bipartite graph on parts of nodes/2, `edges` distinct edges, no isolated node."""
    half = nodes // 2
    while True:
        pairs = [(i, j) for i in range(half) for j in range(half, nodes)]
        pick = rng.choice(len(pairs), size=edges, replace=False)
        es = [pairs[int(k)] for k in pick]
        if len({x for e in es for x in e}) == nodes:
            return es


def contradiction_round(m: int) -> int:
    """The least t at which anchored WP-t, BP-t (and the repo's UP-t) find an odd m-cycle's
    contradiction: the fronts from the anchor meet at the antipodal edge after (m - 1)/2 rounds and
    collide one round later. Asserted on every item by `check_set`."""
    return (m + 1) // 2


# --- items ----------------------------------------------------------------------------------------------


def colouring_pair(rng, m: int, anchored: bool, p: dict[str, Any]) -> dict[str, Any]:
    r = int(rng.integers(m))
    anchor_i = int(rng.integers(m))
    nd = p["distractor_nodes"]
    who = U.names(2 * m + nd, rng, tuple(PEOPLE))
    name = {("a", i): who[i] for i in range(m)} | {("b", i): who[m + i] for i in range(m)}
    name |= {("d", i): who[2 * m + i] for i in range(nd)}
    dist = [(("d", x), ("d", y)) for x, y in bipartite_distractor(rng, nd, p["distractor_edges"])]
    n_slots = 2 * m + len(dist)
    slots = [int(x) for x in rng.permutation(n_slots)]  # slot k of the listing holds edge slots[k]
    flips = [bool(rng.integers(2)) for _ in range(n_slots)]
    out = {}
    for which in MEMBERS_OF_PAIR:
        edges_abs = cycle_edges(m, r, which) + dist
        listed = []
        for k in range(n_slots):
            u, w = edges_abs[slots[k]]
            listed.append((name[w], name[u]) if flips[k] else (name[u], name[w]))
        mention = list(dict.fromkeys(x for e in listed for x in e))
        g = Graph(tuple(mention), tuple(listed))
        fixed = ((name[("a", anchor_i)], 1), (name[("b", anchor_i)], 2)) if anchored else ()
        out[which] = ColouringTask(g, 2, fixed, None)
    return {"tasks": out, "rewire_position": r, "anchors": [name[("a", anchor_i)], name[("b", anchor_i)]] if anchored else []}


def colouring_prompt(task: ColouringTask) -> str:
    g = task.graph
    lines = ["The following pairs of people clash:"]
    lines += [f"{i}. {u} and {w}" for i, (u, w) in enumerate(g.edges, 1)]
    text = "\n".join(lines) + "\n\n"
    if task.fixed:
        (a, _), (b, _) = task.fixed
        text += f"{a} must be on team A and {b} must be on team B.\n\n"
    text += (f"Can all {g.n} people be split into two teams, A and B, so that no two people who clash are on the "
             f"same team?\n{U.COL_DECISION_INSTRUCTION}")
    return text


def sat_pair(rng, m: int, anchored: bool, p: dict[str, Any]) -> dict[str, Any]:
    r = int(rng.integers(m))
    anchor_i = int(rng.integers(m))
    nf = p["filler_vars"]
    n = 2 * m + nf
    words = U.names(n, rng)
    idx = {("a", i): i + 1 for i in range(m)} | {("b", i): m + i + 1 for i in range(m)}
    filler_vars = list(range(2 * m + 1, n + 1))
    while True:
        filler = U.random_3sat(rng, filler_vars, int(round(p["filler_alpha"] * nf)))
        if U.exact_sat(filler):
            break
    units = [(idx[("a", anchor_i)],), (-idx[("b", anchor_i)],)] if anchored else []
    # slots: the ≠-pairs of the cycle edges (two clauses each), the units, the filler
    shared_pairs = 2 * m - 2
    n_slots = 2 * (2 * m) + len(units) + len(filler)
    slots = [int(x) for x in rng.permutation(n_slots)]
    lit_orders = [[int(x) for x in rng.permutation(3)] for _ in range(n_slots)]
    out = {}
    for which in MEMBERS_OF_PAIR:
        clauses: list[tuple[int, ...]] = []
        for u, w in cycle_edges(m, r, which):
            clauses += [(idx[u], idx[w]), (-idx[u], -idx[w])]
        clauses += units + filler
        assert len(clauses) == n_slots and shared_pairs * 2 <= n_slots
        listed = []
        for k in range(n_slots):
            c = clauses[slots[k]]
            order = [i for i in lit_orders[k] if i < len(c)]
            listed.append(tuple(c[i] for i in order))
        cnf = CNF(tuple(words), tuple(listed))
        out[which] = SatTask(cnf)
    anchors = [words[idx[("a", anchor_i)] - 1], words[idx[("b", anchor_i)] - 1]] if anchored else []
    return {"tasks": out, "rewire_position": r, "anchors": anchors}


def sat_prompt(task: SatTask) -> str:
    return U.render_cnf(task.cnf, "Is there an assignment of True / False to the variables that satisfies every clause?",
                        U.SAT_DECISION_INSTRUCTION)


def members(domain: str, p: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    if domain == "COL":
        specs = [("exact", "EXACT", {}), ("A1 ALWAYS-POSSIBLE", "ALWAYS-POSSIBLE", {}),
                 ("A1 ALWAYS-IMPOSSIBLE", "ALWAYS-IMPOSSIBLE", {}), ("H RANDOM", "RANDOM-DEC", {}),
                 ("NOISY-EXACT", "NOISY-EXACT/decision", {"p": 0.01}),
                 ("PERCEPTION-NOISE", "PERCEPTION-NOISE/decision", {"runs": 50, "seed": 0}),
                 ("C1 FIRST-FIT", "FF", {"order": "LIST", "k": 2, "mode": "ABORT"}),
                 ("C2 DSATUR", "DSATUR", {"k": 2, "mode": "ABORT"})]
        specs += [(f"E WP-{t}", "WP-t/decision", {"t": t}) for t in p["ts"]]
        specs += [(f"E BP-{t}", "BP-t/decision", {"t": t}) for t in p["ts"]]
        specs += [(f"E LOCAL-EXACT-{r}", "LOCAL-EXACT-r/decision", {"r": r}) for r in p["rs"]]
        return specs
    specs = [("exact", "EXACT", {}), ("A1 ALWAYS-SAT", "ALWAYS-SAT", {}), ("A1 ALWAYS-UNSAT", "ALWAYS-UNSAT", {}),
             ("H RANDOM", "RANDOM", {}), ("NOISY-EXACT", "NOISY-EXACT", {"variant": "READ", "p": 0.01}),
             ("PERCEPTION-NOISE", "PERCEPTION-NOISE", {"p_d": 0.02, "p_f": 0.01, "runs": 50, "seed": 0}),
             ("C1 GREEDY", "GREEDY", {"order": "MENTION", "mode": "ABORT"}), ("C2 UC", "UC", {}),
             ("F WALK-200", "WALK-k/decision", {"flips": 200, "runs": 30, "p": 0.5, "seed": 0})]
    specs += [(f"B1 UP-{t}", "UP-k", {"k": t}) for t in p["ts"]]
    specs += [(f"E WP-{t}", "WP-t/decision", {"t": t}) for t in p["ts"]]
    specs += [(f"E BP-{t}", "BP-t/decision", {"t": t}) for t in p["ts"]]
    specs += [(f"E LOCAL-EXACT-{r}", "LOCAL-EXACT-r/decision", {"r": r}) for r in p["rs"]]
    return specs


def make_pair(tier: str, bseed: int, domain: str, m: int, anchoring: str, p: dict[str, Any]) -> list:
    rng = rng_for(bseed, SALT)
    anchored = anchoring == "anch"
    built = (colouring_pair if domain == "COL" else sat_pair)(rng, m, anchored, p)
    tasks = built["tasks"]
    sid = set_hash(bseed, domain, m, anchoring)
    base_hash = content_hash(tasks["U"])
    channel = decision_channel("POSSIBLE", "IMPOSSIBLE") if domain == "COL" else decision_channel("SAT", "UNSAT")
    specs = members(domain, p)
    items = []
    for which in MEMBERS_OF_PAIR:
        task = tasks[which]
        prompt = colouring_prompt(task) if domain == "COL" else sat_prompt(task)
        gt = truth(task)
        items.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{domain}/m={m}/{anchoring}/{which}",
            domain="colouring (teams)" if domain == "COL" else "sat", framing="clash pairs" if domain == "COL" else "CNF words",
            prompt=prompt, answer_format=U.COL_DECISION_FORMAT if domain == "COL" else U.SAT_DECISION_FORMAT,
            task=task, ground_truth=gt, specs=specs, channel=channel, seed=bseed, tier=tier, generator=__name__,
            base_hash=base_hash, source_hash=None if which == "U" else base_hash, pair_id=f"E3-{sid}",
            params={"m": m, "anchored": anchored, "domain": domain, "member": which,
                    "structure": "two disjoint odd m-cycles" if which == "U" else "one even 2m-cycle (U re-wired)",
                    "rewire_position": built["rewire_position"], "anchors": built["anchors"],
                    "contradiction_round": contradiction_round(m) if anchored and which == "U" else None,
                    "local_exact_radius": (m - 1) // 2 if which == "U" else None,
                    "distractor": ({"nodes": p["distractor_nodes"], "edges": p["distractor_edges"]} if domain == "COL"
                                   else {"filler_vars": p["filler_vars"], "filler_alpha": p["filler_alpha"]}),
                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
            notes=("U and S use the same names, counts and degrees; S re-wires two of U's edges. "
                   "Anchored WP / BP / UP reach U's contradiction only after about m/2 rounds; unanchored, anonymous "
                   "message passing has nothing to propagate, while LOCAL-EXACT-r (names usable) sees odd cycles of "
                   "length m <= 2r + 1."),
            cell_note=f"m = {m}, {'anchored' if anchored else 'unanchored'}, {domain}, member {which}.",
        ))
    return items


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    for domain in p["domains"]:
        for m in p["ms"]:
            for anchoring in p["anchorings"]:
                for _ in range(per_cell):
                    bseed = base_seed(tier, seed, attempt)
                    attempt += 1
                    stats.attempts += 1
                    pair = make_pair(tier, bseed, domain, m, anchoring, p)
                    problems = check_set(pair)
                    if problems:
                        raise RuntimeError(f"E3 {domain} m={m} {anchoring}: {problems}")
                    items += pair
                    stats.accepted += 1
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.params["member"]: it for it in items}
    if sorted(by) != sorted(MEMBERS_OF_PAIR):
        return ["the set does not hold one U and one S item"]
    tu, ts = (load_task(by[w].instance) for w in MEMBERS_OF_PAIR)
    p0 = by["U"].params
    m, anchored, domain = p0["m"], p0["anchored"], p0["domain"]
    key = "colourable" if domain == "COL" else "satisfiable"
    if by["U"].ground_truth[key] is not False or by["S"].ground_truth[key] is not True:
        errs.append("U must be impossible and S possible")
    if domain == "COL":
        gu, gs = tu.graph, ts.graph
        if sorted(gu.vertices) != sorted(gs.vertices) or gu.m != gs.m:
            errs.append("U and S differ in names or edge counts")
        if sorted(gu.degree(v) for v in gu.vertices) != sorted(gs.degree(v) for v in gs.vertices):
            errs.append("U and S differ in their degree sequences")
        if tu.fixed != ts.fixed:
            errs.append("the anchors differ")
        diff = [i for i, (e, f) in enumerate(zip(gu.edges, gs.edges)) if set(e) != set(f)]
        if len(diff) != 2:
            errs.append(f"U and S differ in {len(diff)} listed pairs, not the two re-wired ones")
    else:
        cu, cs = tu.cnf, ts.cnf
        if cu.var_names != cs.var_names or cu.m != cs.m:
            errs.append("U and S differ in names or clause counts")
        diff = [i for i, (a, b) in enumerate(zip(cu.clauses, cs.clauses)) if a != b]
        if len(diff) != 4:
            errs.append(f"U and S differ in {len(diff)} clauses, not the four of the two re-wired pairs")
    errs += surface.equal_token_multisets({w: by[w].prompt for w in MEMBERS_OF_PAIR})
    # the designed knees, as the reference members compute them
    for w in MEMBERS_OF_PAIR:
        preds = by[w].predictions
        neg = "IMPOSSIBLE" if domain == "COL" else "UNSAT"
        for lbl, rec in preds.items():
            if lbl.startswith("E WP-") or lbl.startswith("E BP-") or lbl.startswith("B1 UP-"):
                t = int(lbl.rsplit("-", 1)[1])
                want = neg if (w == "U" and anchored and t >= contradiction_round(m)) else None
                got = rec["answer"]
                if (got == neg) != (want == neg):
                    errs.append(f"{w}: {lbl} answers {got}, the design expects {'a contradiction' if want else 'none'}")
            if lbl.startswith("E LOCAL-EXACT-"):
                r = int(lbl.rsplit("-", 1)[1])
                sees = w == "U" and r >= (m - 1) // 2
                if (rec["answer"] == neg) != sees:
                    errs.append(f"{w}: {lbl} answers {rec['answer']}, the design expects {'the odd cycle' if sees else 'no odd cycle'}")
    return errs
