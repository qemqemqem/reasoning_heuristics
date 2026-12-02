"""B1/G E5: cross-link decomposition quads (G `IGNORE-CROSSLINKS`; B1_G_relax_decompose.md §2.10).

Do models solve weakly coupled instances part by part, label each part canonically and never
reconcile the cross-part constraints? IC then errs exactly when the canonical part solutions
clash on the cross-links. And is a "part" defined by the text layout (IC-TEXT) or by the graph
(IC-GRAPH)?

Arms and cells (a set is one part pair, or one entailment premise sequence):

- COL2 (k = 2): two Prüfer trees (sizes from `tree_sizes`, BFS introduction order, edges in BFS
  order), c = 2 cross-links. COL3 (k = 3): two 2-trees (each new vertex joined to both ends of a
  random earlier edge; construction order = introduction order; uniquely 3-colourable), c = 3
  cross-links, all from one A-vertex. SAT: two 8-switch parts, random 2/3-clause rules added until
  the part has exactly 2 models (counted by brute force), c = 2 binary cross rules.
  Cells: {NC, SC, BD} × {CLU (A's constraints, then B's, then an "Also, ..." paragraph of the
  cross-links), INT (one list, shuffled by a permutation fixed per set, so every intra constraint
  and every cross slot keeps its position across the three cells)}.
  - NC: the canonical part solutions (EXACT_LEX per part, first vertex colour 1 / all-False-first)
    satisfy every cross-link; SC: they violate them (COL2, SAT: all c; COL3: two of three, the
    doc's (1, 2, 1) pattern) but relabelling B (a colour permutation / B's other model) satisfies
    them; BD: no relabelling does (the instance is infeasible), and the canonical solutions
    violate exactly one cross-link (COL3: B-endpoint colours (1, 2, 3) relative to the A-vertex).
  - Held fixed across the three cells: the parts, the intra-part constraints and their list
    positions, the cross-link count and the multiset of cross-link endpoint intra-part degrees
    (variable occurrence counts for SAT), and (COL3) the A-vertex. Only the cross-link endpoints
    (and, SAT, signs) change.
- ENT: header-move minimal pairs, in E1-E3's three-way format (TRUE / FALSE / UNDETERMINED; the
  question library's E5 prompt). One premise sequence of N = 96 premises (`ent_premises`): a depth-8
  chain (`ent_depth`) fact a0 -> a1 -> ... -> a8 = q in proof order at sorted random positions,
  among dead distractors built as in E3 (E3's quota: 20 facts, 40 one-antecedent rules, 36 AND-rules;
  facts whose atoms head no rule, rules whose first antecedent is a sink that is never a fact nor
  derivable, and q's second mention, a dead rule with a private sink). It is rendered with a
  "Part 1: / Part 2:" header pair at four places: SPLIT (Part 2 starts at the chain's second rule,
  so a derived literal must cross), FACT (Part 2 starts at the first rule: only the given fact
  crosses, IC-FACTS*), JOINED (Part 2 starts after the chain: x′), NOHEADER (no headers: control).
  Polarity: g = TRUE or FALSE, alternating across skeletons (a FALSE chain ends "then not q", and
  q's dead mention matches it). CATCH: the SPLIT rendering with the chain's middle link reversed
  (g = UNDETERMINED; BICONDITIONAL commits to the skeleton's polarity), one per skeleton. Over an
  even number of skeletons the arm is 40% TRUE, 40% FALSE and 20% UNDETERMINED, so no constant
  answer scores above 40%; the five dev skeletons give 48 / 32 / 20 (all-YES scored 100% before).

Members: EXACT; IC-GRAPH (planted parts), IC-TEXT (the rendered paragraphs: the parts on CLU, no
decomposition on INT), IC-ALIGN; DROP(LAST, m = c) (the "Also" addendum on CLU); the E4 roster
(DROP(LAST / FIRST / LONG), FIRST-FIT-cap, DSATUR-cap, DPLL-b, CYCLIC, ...; GREEDY-cap etc. on
SAT). ENT (b1_a's three-way members, with E1-E3's labels): EXACT, IC-TEXT, IC-FACTS, UP-inf,
UP-PASS-1, PS(RECENT, N/2), PS(FIRST, N/2), BC-10, BICONDITIONAL, NONE, FREQ, NOISY-EXACT,
PERCEPTION-NOISE, RANDOM (the question library's E5 roster, plus IC-FACTS, BICONDITIONAL and
PERCEPTION-NOISE).
Scoring channel: `violations` on COL / SAT (as E4), the three-way answer on ENT (as E1-E3).

Rejections (doc): no endpoint-degree signature realising all three cells; FIRST-FIT-cap /
GREEDY-cap predicting IC-GRAPH's answer on an SC item.

Readings and deviations:

- ENT is at the doc's size (N = 96, d = 8): the ground truth and the members are b1_a's SAT and
  unit-propagation ports, not truth tables (until 2026-12-02 the arm was yes/no at 16 premises,
  d = 4, all YES). The doc gives the arm no premise quota; it takes E3's. The doc's 40 catches per
  80 pairs become one catch per skeleton, and every skeleton gets all four header cells.
- The robustness arm (non-unique parts, scored on violation location) is not built.
- The SAT parts' "relabelling" is B's other model (IC-ALIGN on SAT picks the B model with the
  fewest violated cross rules given A's canonical model, ties to the LEX-least).
"""

from __future__ import annotations

import itertools
from collections import defaultdict
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import b1_a_util as A
from reasoning_heuristics.generators import b1_b_util as U
from reasoning_heuristics.generators import c_common as CC
from reasoning_heuristics.generators.common import GenStats, make_item, set_hash, violation_key, violations_channel
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics import b1_a as M
from reasoning_heuristics.heuristics.b1_b import lex_colouring
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask, SatTask, load_task
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "B1/G", "E5"
LEXICON_PARTITIONED = False

QUADS = ("NC", "SC", "BD")
RENDERINGS = ("CLU", "INT")
ENT_CELLS = ("NOHEADER", "SPLIT", "FACT", "JOINED", "CATCH")
SALT = {"COL2": "B1E5col2", "COL3": "B1E5col3", "SAT": "B1E5sat", "ENT": "B1E5ent"}
CROSS = {"COL2": 2, "COL3": 3, "SAT": 2}
DEFAULTS = {"arms": ["COL2", "COL3", "SAT", "ENT"], "tree_sizes": [6, 8, 10], "two_tree_sizes": [8, 10, 12],
            "sat_part_vars": 8, "ent_premises": 96, "ent_depth": 8, "budget": 20, "max_attempts": 2000}
HEADINGS = {"COL": ("Team North conflicts:", "Team South conflicts:", "Also, across teams:"),
            "SAT": ("Panel North rules:", "Panel South rules:", "Also, linking the two panels:")}


def cells(params: dict[str, Any]) -> list[str]:
    out = []
    for arm in params.get("arms", DEFAULTS["arms"]):
        if arm == "ENT":
            out += [f"ENT/{c}" for c in ENT_CELLS]
        else:
            out += [f"{arm}/{q}/{r}" for q in QUADS for r in RENDERINGS]
    return out


# --- parts -----------------------------------------------------------------------------------------------


def prufer_tree(s: int, rng: np.random.Generator) -> tuple[list[int], list[tuple[int, int]]]:
    """A uniformly random labelled tree on s vertices (Prüfer), as (BFS order, BFS edges)."""
    seq = [int(x) for x in rng.integers(0, s, size=s - 2)]
    degree = [1] * s
    for x in seq:
        degree[x] += 1
    edges = []
    for x in seq:
        leaf = min(i for i in range(s) if degree[i] == 1)
        edges.append((leaf, x))
        degree[leaf] -= 1
        degree[x] -= 1
    u, v = [i for i in range(s) if degree[i] == 1]
    edges.append((u, v))
    adj: dict[int, list[int]] = defaultdict(list)
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    root = int(rng.integers(s))
    order, bfs_edges, seen = [root], [], {root}
    i = 0
    while i < len(order):
        x = order[i]
        i += 1
        for y in [adj[x][j] for j in rng.permutation(len(adj[x]))]:
            if y not in seen:
                seen.add(y)
                order.append(y)
                bfs_edges.append((x, y))
    return order, bfs_edges


def two_tree(s: int, rng: np.random.Generator) -> tuple[list[int], list[tuple[int, int]]]:
    edges = [(0, 1), (0, 2), (1, 2)]
    for v in range(3, s):
        a, b = edges[int(rng.integers(len(edges)))]
        edges += [(a, v), (b, v)]
    return list(range(s)), edges


def model_count_part(n: int, clauses: list[tuple[int, ...]]) -> list[tuple[bool, ...]]:
    """Models of a part over variables 1..n, by brute force."""
    bits = ((np.arange(2 ** n)[:, None] >> np.arange(n)[None, :]) & 1).astype(bool)
    ok = np.ones(2 ** n, dtype=bool)
    for c in clauses:
        sat = np.zeros(2 ** n, dtype=bool)
        for l in c:
            sat |= bits[:, abs(l) - 1] if l > 0 else ~bits[:, abs(l) - 1]
        ok &= sat
    return [tuple(bool(x) for x in row) for row in bits[ok]]


def two_model_part(n: int, rng: np.random.Generator, tries: int = 400) -> list[tuple[int, ...]] | None:
    """Random 2/3-clause rules over variables 1..n, added while at least two models remain,
    until exactly two do."""
    clauses: list[tuple[int, ...]] = []
    for _ in range(tries):
        w = 2 if rng.random() < 0.5 else 3
        vs = rng.choice(n, size=w, replace=False) + 1
        c = tuple(int(v) if rng.random() < 0.5 else -int(v) for v in vs)
        if frozenset(c) in {frozenset(x) for x in clauses}:
            continue
        k = len(model_count_part(n, clauses + [c]))
        if k < 2:
            continue
        clauses.append(c)
        if k == 2:
            if all(any(abs(l) == v for c2 in clauses for l in c2) for v in range(1, n + 1)):
                return clauses
            return None
    return None


# --- quads: COL ------------------------------------------------------------------------------------------


def col_parts(arm: str, rng: np.random.Generator, p: dict[str, Any]) -> dict[str, Any]:
    k = 2 if arm == "COL2" else 3
    sizes = p["tree_sizes"] if k == 2 else p["two_tree_sizes"]
    sa, sb = (int(sizes[int(rng.integers(len(sizes)))]) for _ in range(2))
    names = U.people(sa + sb, rng)
    parts = []
    for s, pool in ((sa, names[:sa]), (sb, names[sa:])):
        order, edges = prufer_tree(s, rng) if k == 2 else two_tree(s, rng)
        intro = [pool[i] for i in order]
        es = [(pool[a], pool[b]) for a, b in edges]
        g = Graph(tuple(intro), tuple(es))
        parts.append({"intro": intro, "edges": es, "canonical": lex_colouring(g, k), "degree": {v: g.degree(v) for v in intro}})
    return {"k": k, "parts": parts}


def col_candidates(arm: str, info: dict[str, Any], rng: np.random.Generator) -> dict[str, dict] | None:
    """One cross-link set per cell (NC, SC, BD), with one shared endpoint-degree signature."""
    A, B = info["parts"]
    ca, cb = A["canonical"], B["canonical"]
    by_sig: dict[tuple, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    if arm == "COL2":
        links = [(a, b) for a in A["intro"] for b in B["intro"]]
        for l1, l2 in itertools.combinations(links, 2):
            eq = [ca[a] == cb[b] for a, b in (l1, l2)]
            cell = "NC" if not any(eq) else "SC" if all(eq) else "BD"
            sig = tuple(sorted((A["degree"][a], B["degree"][b]) for a, b in (l1, l2)))
            by_sig[sig][cell].append([l1, l2])
    else:
        for a in [A["intro"][i] for i in rng.permutation(len(A["intro"]))]:
            for trio in itertools.combinations(B["intro"], 3):
                same = [cb[b] == ca[a] for b in trio]
                distinct = len({cb[b] for b in trio})
                if sum(same) == 0 and distinct == 2:
                    cell = "NC"
                elif sum(same) == 2:
                    cell = "SC"
                elif distinct == 3:
                    cell = "BD"
                else:
                    continue
                sig = (A["degree"][a],) + tuple(sorted(B["degree"][b] for b in trio))
                by_sig[(a,) + sig][cell].append([(a, b) for b in trio])
    sigs = sorted((s for s, d in by_sig.items() if all(d[c] for c in QUADS)), key=repr)
    if not sigs:
        return None
    sig = sigs[int(rng.integers(len(sigs)))]
    out = {}
    for c in QUADS:
        cand = by_sig[sig][c]
        links = cand[int(rng.integers(len(cand)))]
        out[c] = {"links": [links[i] for i in rng.permutation(len(links))], "signature": [list(x) if isinstance(x, tuple) else x for x in sig]}
    return out


# --- quads: SAT ------------------------------------------------------------------------------------------


def sat_parts(rng: np.random.Generator, p: dict[str, Any]) -> dict[str, Any] | None:
    n = p["sat_part_vars"]
    names = U.switches(2 * n, rng)
    parts = []
    for half in (0, 1):
        clauses = two_model_part(n, rng)
        if clauses is None:
            return None
        pool = names[half * n:(half + 1) * n]
        order = [int(i) for i in rng.permutation(n)]  # introduction order of the part's variables
        intro = [pool[i] for i in order]
        models = model_count_part(n, clauses)
        models = sorted(models, key=lambda m: tuple(m[i] for i in order))  # LEX order: canonical first
        occ = {pool[v - 1]: sum(1 for c in clauses for l in c if abs(l) == v) for v in range(1, n + 1)}
        parts.append({"intro": intro, "pool": pool, "clauses": [tuple((1 if l > 0 else -1, pool[abs(l) - 1]) for l in c) for c in clauses],
                      "models": [{pool[i]: m[i] for i in range(n)} for m in models], "occ": occ})
    return {"parts": parts}


def sat_candidates(info: dict[str, Any], rng: np.random.Generator) -> dict[str, dict] | None:
    A, B = info["parts"]
    singles = [((sa, a), (sb, b)) for a in A["pool"] for b in B["pool"] for sa in (1, -1) for sb in (1, -1)]

    def holds(lit, model):
        s, v = lit
        return model[v] == (s > 0)

    by_sig: dict[tuple, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for c1, c2 in itertools.combinations(singles, 2):
        if {c1[0][1], c1[1][1]} == {c2[0][1], c2[1][1]}:
            continue  # two rules on the same pair of switches
        pair = (c1, c2)

        def sat_with(ma, mb):
            return [holds(c[0], ma) or holds(c[1], mb) for c in pair]

        canon = sat_with(A["models"][0], B["models"][0])
        combos = [all(sat_with(ma, mb)) for ma in A["models"] for mb in B["models"]]
        if all(canon):
            cell = "NC"
        elif not any(canon) and any(combos) and all(sat_with(A["models"][0], B["models"][1])):
            cell = "SC"
        elif not any(combos) and sum(canon) == 1:
            cell = "BD"
        else:
            continue
        sig = tuple(sorted((A["occ"][c[0][1]], B["occ"][c[1][1]]) for c in pair))
        by_sig[sig][cell].append(list(pair))
    sigs = sorted((s for s, d in by_sig.items() if all(d[c] for c in QUADS)), key=repr)
    if not sigs:
        return None
    sig = sigs[int(rng.integers(len(sigs)))]
    out = {}
    for c in QUADS:
        cand = by_sig[sig][c]
        links = cand[int(rng.integers(len(cand)))]
        out[c] = {"links": [links[i] for i in rng.permutation(len(links))], "signature": [list(x) for x in sig]}
    return out


# --- items ------------------------------------------------------------------------------------------------


def quad_task(arm: str, info: dict[str, Any], links: list, perm: list[int] | None):
    """The task with the constraint list A, B, cross (CLU), or permuted by `perm` (INT)."""
    A, B = info["parts"]
    if arm.startswith("COL"):
        cons = A["edges"] + B["edges"] + [tuple(l) for l in links]
        if perm is not None:
            cons = [cons[i] for i in perm]
        intro = A["intro"] + B["intro"]
        return ColouringTask(Graph(tuple(intro), tuple(cons)), info["k"], (), tuple(intro))
    names = A["intro"] + B["intro"]
    index = {v: i + 1 for i, v in enumerate(names)}
    cons = A["clauses"] + B["clauses"] + [tuple(l) for l in links]
    clauses = [tuple(s * index[v] for s, v in c) for c in cons]
    if perm is not None:
        clauses = [clauses[i] for i in perm]
    return SatTask(CNF(tuple(names), tuple(clauses)), (), tuple(names))


def quad_members(arm: str, rendering: str, info: dict[str, Any], p: dict[str, Any]) -> list:
    A, B = info["parts"]
    parts = [A["intro"], B["intro"]]
    c = CROSS[arm]
    extra = [("IC-GRAPH", "IC", {"parts": parts}),
             ("IC-TEXT", "IC", {"parts": parts if rendering == "CLU" else None}),
             ("IC-ALIGN", "IC", {"parts": parts, "align": True}),
             (f"DROP(LAST, m={c})", "DROP", {"sel": "LAST", "m": c})]
    return U.col_members(p["budget"], extra) if arm.startswith("COL") else U.sat_members(p["budget"], extra)


def quad_prompt(arm: str, task, info: dict[str, Any], rendering: str) -> str:
    A, B = info["parts"]
    kind = "COL" if arm.startswith("COL") else "SAT"
    heads = HEADINGS[kind]
    na = len(A["edges"] if kind == "COL" else A["clauses"])
    nb = len(B["edges"] if kind == "COL" else B["clauses"])
    sections = [(heads[0], na), (heads[1], nb), (heads[2], CROSS[arm])] if rendering == "CLU" else None
    if kind == "COL":
        return U.render_people(task.graph, task.k, sections)
    return U.render_switches(task.cnf, list(task.answer_order), sections)


def show_links(arm: str, links: list) -> list[str]:
    if arm.startswith("COL"):
        return [f"{a}-{b}" for a, b in links]
    return [" or ".join(f"{v} {'on' if s > 0 else 'off'}" for s, v in c) for c in links]


def build_quad_set(arm: str, bseed: int, tier: str, p: dict[str, Any], stats: GenStats) -> list | None:
    rng = rng_for(bseed, SALT[arm])
    if arm.startswith("COL"):
        info = col_parts(arm, rng, p)
        cand = col_candidates(arm, info, rng)
    else:
        info = sat_parts(rng, p)
        if info is None:
            stats.reject("no two-model part")
            return None
        cand = sat_candidates(info, rng)
    if cand is None:
        stats.reject("no endpoint-degree signature realises NC, SC and BD")
        return None
    A, B = info["parts"]
    m = len(A["edges"] if arm.startswith("COL") else A["clauses"]) + len(B["edges"] if arm.startswith("COL") else B["clauses"]) + CROSS[arm]
    perm = [int(i) for i in rng.permutation(m)]
    sid = set_hash(bseed, arm)
    base_task = quad_task(arm, info, cand["NC"]["links"], None)
    base_hash = sha(base_task.content_key())
    canon = ({"canonical_A": A["canonical"], "canonical_B": B["canonical"]} if arm.startswith("COL") else
             {"canonical_A": A["models"][0], "canonical_B": B["models"][0], "alternative_B": B["models"][1],
              "alternative_A": A["models"][1]})
    items = []
    for q in QUADS:
        for r in RENDERINGS:
            task = quad_task(arm, info, cand[q]["links"], perm if r == "INT" else None)
            gt = truth(task)
            feasible = gt["colourable"] if arm.startswith("COL") else gt["satisfiable"]
            cross_pos = [perm.index(i) + 1 for i in range(m - CROSS[arm], m)] if r == "INT" else list(range(m - CROSS[arm] + 1, m + 1))
            items.append(make_item(
                vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"{arm}/{q}/{r}",
                domain="coloring" if arm.startswith("COL") else "sat",
                framing=("people and slots" if arm.startswith("COL") else "switches") + (", clustered" if r == "CLU" else ", interleaved"),
                prompt=quad_prompt(arm, task, info, r), answer_format=U.COL_FORMAT if arm.startswith("COL") else U.SAT_FORMAT,
                task=task, ground_truth=gt, specs=quad_members(arm, r, info, p), channel=violations_channel(task, feasible),
                seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
                source_hash=None if (q, r) == ("NC", "CLU") else base_hash, pair_id=f"E5-{arm}-{sid}",
                params={"arm": arm, "design_cell": f"{q}/{r}", "quad": q, "rendering": r,
                        "parts": [A["intro"], B["intro"]], "cross_links": show_links(arm, cand[q]["links"]),
                        "cross_positions": cross_pos, "endpoint_degree_signature": cand[q]["signature"],
                        "permutation": perm if r == "INT" else None, **canon},
                notes="Two planted parts with unique solutions (up to relabelling) joined by cross-links; the cell fixes "
                      "how the canonical part solutions meet the cross-links. Scored on the set of violated constraints.",
                cell_note=f"E5 {arm} {q} ({'clustered' if r == 'CLU' else 'interleaved'}).",
            ))
    return items


# --- entailment header-move pairs (three-way, B1/G E1-E3's format) ----------------------------------------------


def ent_quota(n: int, d: int) -> dict[str, int]:
    """B1/G E3's premise-type quota at N = 96 (20 facts, 40 one-antecedent rules, 36 AND-rules; the doc
    gives E5's arm none), scaled to n premises."""
    facts, rules = max(2, round(n * 20 / 96)), max(d + 1, round(n * 40 / 96))
    if n - facts - rules < 0:
        raise ValueError(f"{n} premises cannot hold a depth-{d} chain within the quota")
    return {"fact": facts, "rule": rules, "AND-rule": n - facts - rules}


def ent_specs(sections: list[int], n: int) -> list:
    """The three-way roster (b1_a's ports, E1-E3's labels): the question library's E5 members plus IC-FACTS,
    BICONDITIONAL (it commits on the catch) and PERCEPTION-NOISE."""
    return [A.spec("IC-TEXT", "IC-TEXT", sections=sections), A.spec("IC-FACTS", "IC-TEXT", sections=sections, facts=True),
            A.spec("UP-inf", "UP-k/R", k=None), A.spec("UP-PASS-1", "UP-PASS-p", p=1),
            A.spec(f"PS(RECENT,{n // 2})", "PREMISE-SUBSET/TFU", sel="RECENT", j=n // 2),
            A.spec(f"PS(FIRST,{n // 2})", "PREMISE-SUBSET/TFU", sel="FIRST", j=n // 2),
            A.spec("BC-10", "BC-b", b=10), A.spec("BICONDITIONAL", "BICOND/TFU")] + A.NULLS


def ent_skeleton(rng: np.random.Generator, split: str, n: int, d: int, polarity: bool) -> tuple[list, list, str]:
    """(cone, distractors, q): the chain a0 -> a1 -> ... -> a(d) = q (FALSE polarity: the last link ends
    "then not q") and the dead distractors that fill the quota, built as in B1/G E3: facts whose atoms head
    no rule (they appear elsewhere only as the second antecedent of a dead AND-rule), rules whose first
    antecedent is a sink (never a fact, never derivable) with sink heads, and q's second mention, a dead
    rule with a private sink and the cone head's polarity. No premise repeats."""
    left = ent_quota(n, d)
    pool = A.AtomPool(rng, split)
    chain = [pool.take() for _ in range(d + 1)]
    q = chain[-1]
    cone = [A.lit(chain[0])] + [A.rule([A.lit(chain[i - 1])], A.lit(chain[i], polarity if i == d else True))
                                for i in range(1, d + 1)]
    dead_q = A.rule([A.lit(pool.take())], A.lit(q, polarity))
    left["fact"] -= 1
    left["rule"] -= d + 1
    facts = [A.lit(pool.take()) for _ in range(left["fact"])]
    n_sinks = max(6, (left["rule"] + left["AND-rule"]) // 3)
    sinks = [pool.take() for _ in range(n_sinks)]
    fact_atoms = [f[1] for f in facts]
    dead: list = []
    while left["rule"] > 0 or left["AND-rule"] > 0:
        s1, s2 = (sinks[int(i)] for i in rng.choice(n_sinks, size=2, replace=False))
        if left["rule"] > 0 and (left["AND-rule"] == 0 or rng.random() < 0.5):
            f, kind = A.rule([A.lit(s1)], A.lit(s2)), "rule"
        else:
            x = fact_atoms[int(rng.integers(len(fact_atoms)))] if fact_atoms and rng.random() < 0.5 else \
                sinks[int(rng.integers(n_sinks))]
            if x in (s1, s2):
                continue
            f, kind = A.rule([A.lit(s1), A.lit(x)], A.lit(s2)), "AND-rule"
        if f in dead:
            continue
        dead.append(f)
        left[kind] -= 1
    others = facts + dead + [dead_q]
    return cone, [others[int(i)] for i in rng.permutation(len(others))], q


def ent_set(bseed: int, tier: str, p: dict[str, Any], stats: GenStats, polarity: bool) -> list | None:
    rng = rng_for(bseed, SALT["ENT"])
    n, d = p["ent_premises"], p["ent_depth"]
    if d < 2:
        raise ValueError("the header cells need a chain of depth >= 2")
    split = TIERS[tier].split
    cone, others, q = ent_skeleton(rng, split, n, d, polarity)
    # chain premises in proof order at sorted random positions, with room for every header
    for _ in range(200):
        pos = sorted(int(x) for x in rng.choice(n, size=d + 1, replace=False))
        if pos[0] >= 1 and pos[1] - pos[0] >= 2 and pos[2] - pos[1] >= 2 and pos[-1] <= n - 3:
            break
    else:
        stats.reject("no chain placement")
        return None
    seq: list = [None] * n
    for f, i in zip(cone, pos):
        seq[i] = f
    rest = iter(others)
    seq = [f if f is not None else next(rest) for f in seq]
    mid = (d + 1) // 2  # the catch reverses link `mid` (a(mid-1) -> a(mid)), whose head is positive
    catch_seq = list(seq)
    link = seq[pos[mid]]
    catch_seq[pos[mid]] = ("if", link[2], link[1])
    task, catch_task = A.task_of(seq, q), A.task_of(catch_seq, q)
    want = M.TRUE if polarity else M.FALSE
    for t, g_want, what in ((task, want, "determined"), (catch_task, M.UND, "catch")):
        g = M.sat_answer(t.premises, M.query(t))
        if g != g_want:
            stats.reject(f"ENT {what}: g = {g}")
            return None
    headers = {"NOHEADER": None, "SPLIT": pos[2], "FACT": pos[1], "JOINED": pos[-1] + 1, "CATCH": pos[2]}
    base_hash = sha(task.content_key())
    sid = set_hash(bseed, "ENT")
    items = []
    for cell in ENT_CELLS:
        h = headers[cell]
        t = catch_task if cell == "CATCH" else task
        sections = [] if h is None else [h]
        prompt = ent_prompt(t, h)
        catch = {"catch": "reversed middle link", "edited_premise": pos[mid] + 1, "link": mid} if cell == "CATCH" else {}
        items.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"ENT/{cell}", domain="entailment",
            framing="facts and rules, two parts" if h is not None else "facts and rules", prompt=prompt,
            answer_format=A.ANSWER_FORMAT, task=t, ground_truth={"answer": M.exact3(t)}, specs=ent_specs(sections, n),
            channel=A.channel(), seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if cell == "NOHEADER" else base_hash, pair_id=f"E5-ENT-{sid}",
            params={"arm": "ENT", "design_cell": cell, "polarity": want, "premises": n, "depth": d,
                    "chain_positions": [x + 1 for x in pos], "part2_starts_at": None if h is None else h + 1,
                    "sections": sections, **catch, "types": A.type_counts(t.premises), "negations": A.negations(t.premises),
                    "q_mentions": A.mention_count(t.premises, q), "prompt_tokens": tokens.count(prompt),
                    "tokenizer_proxy": tokens.PROXY_NAME},
            notes="One premise sequence; only the position of the 'Part 2' header moves. IC-TEXT reasons inside each "
                  "part and never carries a derived literal across; IC-FACTS shares the stated facts." +
                  (" Catch: the SPLIT rendering with the chain's middle link reversed, so nothing settles the query; "
                   "BICONDITIONAL commits." if cell == "CATCH" else ""),
            roles={"IC-TEXT": "G: the rendered parts, never reconciled", "IC-FACTS": "G: the parts, sharing stated facts",
                   "BICONDITIONAL": "designated B4 commission on the catch"},
            cell_note=f"E5 header move, cell {cell}: g = {M.exact3(t)}.",
        ))
    return items


def ent_prompt(task: EntailmentTask, header: int | None) -> str:
    """The question library's E5 prompt (B1/G E1-E3's, with "Part 1:" / "Part 2:" heading the sections)."""
    lines = []
    for i, f in enumerate(task.premises):
        if header is not None and i == 0:
            lines.append("Part 1:")
        if header is not None and i == header:
            lines.append("Part 2:")
        lines.append(f"{i + 1}. {A.sentence(f)}")
    question = f"Question: Is it true that {A.render_lit(task.probe)}?"
    return "\n\n".join([A.PREAMBLE, "Premises:\n" + "\n".join(lines), question, A.INSTRUCTION])


# --- driver -------------------------------------------------------------------------------------------------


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
            CC.guard(attempt, p, stats, f"E5-{arm}")
            if arm == "ENT":  # TRUE / FALSE skeletons alternate
                set_items = ent_set(bseed, tier, p, stats, polarity=done % 2 == 0)
            else:
                set_items = build_quad_set(arm, bseed, tier, p, stats)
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


# --- set invariants -----------------------------------------------------------------------------------------


def _key(it, label: str) -> str | None:
    task = load_task(it.instance)
    ans = it.predictions[label]["answer"]
    return violation_key(task, ans, True) if ans is not None else None


def check_set(items: list) -> list[str]:
    arm = items[0].params["arm"]
    by = {it.params["design_cell"]: it for it in items}
    if arm == "ENT":
        return _check_ent(by)
    errs: list[str] = []
    want = [f"{q}/{r}" for q in QUADS for r in RENDERINGS]
    if sorted(by) != sorted(want):
        return [f"set has cells {sorted(by)}"]
    c = CROSS[arm]
    col = arm.startswith("COL")
    tasks = {k: load_task(it.instance) for k, it in by.items()}
    cons = {k: list(t.graph.edges if col else t.cnf.clauses) for k, t in tasks.items()}
    m = len(cons["NC/CLU"])
    for q in QUADS:
        if by[f"{q}/CLU"].content_hash != by[f"{q}/INT"].content_hash:
            errs.append(f"{q}: the two renderings state different instances")
        if cons[f"{q}/CLU"][:m - c] != cons["NC/CLU"][:m - c]:
            errs.append(f"{q}: the intra-part constraints differ from NC's")
        perm = by[f"{q}/INT"].params["permutation"]
        if cons[f"{q}/INT"] != [cons[f"{q}/CLU"][i] for i in perm] or perm != by["NC/INT"].params["permutation"]:
            errs.append(f"{q}/INT is not the set's fixed shuffle of {q}/CLU")
    sigs = {repr(by[f"{q}/CLU"].params["endpoint_degree_signature"]) for q in QUADS}
    if len(sigs) != 1:
        errs.append("cross-link endpoint degrees differ across cells")
    feasible = {q: (by[f"{q}/CLU"].ground_truth.get("colourable") if col else by[f"{q}/CLU"].ground_truth.get("satisfiable"))
                for q in QUADS}
    if feasible != {"NC": True, "SC": True, "BD": False}:
        errs.append(f"ground truths {feasible}, designed NC/SC feasible, BD infeasible")
    for r in RENDERINGS:
        cross_labels = {}
        for q in QUADS:
            it = by[f"{q}/{r}"]
            t = tasks[f"{q}/{r}"]
            pos = it.params["cross_positions"]
            labels = ([f"{t.graph.edges[i - 1][0]}-{t.graph.edges[i - 1][1]}" for i in pos] if col else [f"C{i}" for i in pos])
            cross_labels[q] = set(labels)
            ic = _key(it, "IC-GRAPH")
            align = _key(it, "IC-ALIGN")
            if q == "NC" and ic != "proper":
                errs.append(f"NC/{r}: IC-GRAPH does not satisfy the cross-links ({ic})")
            if q in ("SC", "BD"):
                bad = set(ic[len("violates "):].split(", ")) if ic and ic.startswith("violates ") else set()
                n_want = (2 if arm == "COL3" else c) if q == "SC" else 1
                if not bad or not bad <= cross_labels[q] or len(bad) != n_want:
                    errs.append(f"{q}/{r}: IC-GRAPH violates {ic}, designed {n_want} cross-link(s) only")
            if q in ("NC", "SC") and align != "proper":
                errs.append(f"{q}/{r}: IC-ALIGN leaves violations ({align})")
            if q == "BD" and (not align or not align.startswith("violates ") or align.count(",") != 0):
                errs.append(f"BD/{r}: IC-ALIGN should violate exactly one cross-link ({align})")
            if q == "SC":
                ff = _key(it, "FIRST-FIT-cap (C)" if col else "GREEDY-cap (C)")
                if ff == ic:
                    errs.append(f"SC/{r}: FIRST-FIT-cap / GREEDY-cap predicts IC-GRAPH's answer")
    return errs


def _check_ent(by: dict) -> list[str]:
    errs: list[str] = []
    if sorted(by) != sorted(ENT_CELLS):
        return [f"set has cells {sorted(by)}"]
    headed = [c for c in ENT_CELLS if c != "CATCH"]
    if len({by[c].content_hash for c in headed}) != 1:
        errs.append("the header cells do not share one premise sequence")
    if any(by[c].instance["premises"] != by["NOHEADER"].instance["premises"] for c in headed):
        errs.append("premise order differs across the header cells")
    polarities = {it.params["polarity"] for it in by.values()}
    if len(polarities) != 1 or not polarities <= {M.TRUE, M.FALSE}:
        return errs + [f"polarities {sorted(polarities)}"]
    g, und = polarities.pop(), M.UND
    want = {"EXACT": {"NOHEADER": g, "SPLIT": g, "FACT": g, "JOINED": g, "CATCH": und},
            "UP-inf": {"NOHEADER": g, "SPLIT": g, "FACT": g, "JOINED": g, "CATCH": und},
            "IC-TEXT": {"NOHEADER": g, "SPLIT": und, "FACT": und, "JOINED": g, "CATCH": und},
            "IC-FACTS": {"NOHEADER": g, "SPLIT": und, "FACT": g, "JOINED": g, "CATCH": und},
            "BICONDITIONAL": {c: g for c in ENT_CELLS}}  # correct on the determined cells, commits on the catch
    for lbl, row in want.items():
        got = {c: by[c].predictions[lbl]["answer"] for c in ENT_CELLS}
        if got != row:
            errs.append(f"{lbl} predicts {got}, designed {row}")
    gts = {c: by[c].ground_truth["answer"] for c in ENT_CELLS}
    if gts != want["EXACT"]:
        errs.append(f"ground truths {gts}, designed {want['EXACT']}")
    base, catch = by["NOHEADER"], by["CATCH"]
    if base.predictions["UP-inf"]["trace_features"]["q_depth"] != base.params["depth"]:
        errs.append("the query's UP depth is not the chain's depth (a shortcut derivation)")
    diff = [i for i, (a, b) in enumerate(zip(base.instance["premises"], catch.instance["premises"])) if a != b]
    if len(diff) != 1 or diff[0] + 1 != catch.params.get("edited_premise") or catch.params["sections"] != by["SPLIT"].params["sections"]:
        errs.append("the catch is not the SPLIT rendering with one premise edited")
    if any(it.params["q_mentions"] != 2 for it in by.values()):
        errs.append("the query is not mentioned exactly twice")
    return errs
