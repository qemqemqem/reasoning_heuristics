"""E E1: locality and radius (LOC) (E §2.8 E1, §2.13 E1-S and E1-C).

Every item asks for one variable's value (single word, `SatTask.target`; scored on the
target-value channel). Two arms:

**E1-S (sparse; diagnostic).** The target v heads an equivalence chain v = c_0 ≡ c_1 ≡ ... ≡ c_8
(each link the pair (c_i or not c_{i+1}), (not c_i or c_{i+1})). Every c_i carries a balanced
pendant pair (c_i or l), (not c_i or l') with fresh degree-1 leaves (leaf signs random: a
degree-1 leaf's sign is a renaming), and v two more, so v's own polarity is tied. A satisfiable
random 3-SAT filler (20 variables, α ~ U[1.2, 2.0]) with 4 decoy equivalence pairs is
disconnected from the chain. The hub sits at c_d:
- hard channel: the unit clause (c_d) or (not c_d); the question is the backbone one ("Every
  satisfying assignment gives v the same value. Which value is it?"). Effective = flip the unit;
  null = flip the leaf of c_d's pendant clause printed next to the unit (its leaf sign is chosen
  so that the null changes the negation count in the same direction as the effective edit).
- soft channel: 3 extra pendant clauses (c_d or h_k) with one sign s and leaf signs s; v is free
  (exact P(v = s) = 8/9); the question is a preference ("Choose any assignment that satisfies
  all the clauses. What value does v take in your assignment?"). Effective = flip c_d in the
  three clauses; null = flip the leaves h_k in the same clauses.
Factors: channel × d ∈ {1, 2, 3, 4, 6} × placement (the edited clauses at random positions in the
first or the last 15% of the list, everything else shuffled) × version {base, effective, null}
= 60 cells; the base hub sign alternates across sets (edit direction balanced). Growth arm (at
d = 2): each d = 2 set also holds base / effective / null "+growth" copies with 40 clauses on 20
fresh variables (a satisfiable random 3-SAT block, disconnected) inserted at random positions
outside the edited region (~50% more prompt tokens): 12 more cells, 72 in E1-S. Lineage: base is
the set's base; every other item of the set is derived from it.

Checked on every set (rejection otherwise): v's component has exactly one independent cycle per
designed equivalence pair (the filler and the growth block are other components); v is backbone with the hub's sign (hard) / free (soft); BP-t at v ties
for t < d and follows the hub (effective: the flipped hub, null: the base) for every t ≥ d up to 8
(the step falls at t = d); on the hard channel UP-k derives v iff k ≥ d; effective and null have
identical token multisets (they differ only in which word carries "not").

**E1-C (periphery-core; primary for thinking).** A random 3-SAT core (n_K = 32 by default,
α ~ U[4.0, 4.2]) is accepted when satisfiable with backbone >= 30% and a BP-uninformative backbone
variable c* (max over BP-t, t = 0..8 and ∞, of |β| < 0.3; the least-biased one is used). The link
v ≡ u ≡ c* (u ≡ ¬c* when needed so the truth alternates across sets) makes truth(v) =
backbone(c*). The periphery is the chain v ≡ p_1 ≡ ... ≡ p_6 with balanced pendant pairs and a hub
at p_d (d ∈ {1, 2, 4, 6}): 4 pendant clauses (±p_d or h_k) whose signs give S ∈ {toward the
truth, neutral (2:2), against}; 4 balancing clauses on fresh degree-1 pairs keep the negation count
equal across S. Chain order O: an ordered section (the hub's 4 pendants, with the hub variable
printed first in each, and the 2d chain links between v and the hub) sits in the middle third of
the list at the same positions in both levels, in the order hub pendants → hub link → ... → v's link
(hub→v) or the reverse (v→hub). The chain pendants, the chain links beyond the hub and the
v ≡ u, u ≡ c* links come after it, so v and p_1..p_d are first mentioned inside the section; the
core and balancing clauses fill the rest, shuffled once per set.
Cells d × O × S = 24; the base item is (hub→v, neutral) and the other five are derived from it.
Checked on every set: truth(v) = backbone(c*) in all six items; no unit clause (UP is silent); C0
POLARITY at v is the same across S (true by construction: v's occurrences never change); for S
toward / against, sign(BP-t at v) follows S for every t ≥ d in {1, 2, 3, 4, 6, 8} and at the fixed
point; and C1 behaves per order (design §2.8): GREEDY in mention order answers the hub's direction
under hub→v, and the same value for every S under v→hub (it fixes v first, from v's tied count).
`check_set` re-reads the BP and C1 conditions from the stored predictions.

Members: E §2.3's table read on the target's value (`mp_a_util.value_members`): EXACT; E BP-t
(E1-S: t = 0, 1, 2, 3, 4, 6, ∞; E1-C: 1, 2, 4, 6, ∞), BP-2-CAUSAL, LOCAL-EXACT-r (E1-S: 1, 3;
E1-C: 1, 2), WP-t, E-in-D (complete; E1-C also b = 0, i.e. the BP-2 value); B1 UP-k; B1∘C0
EQ-CONTRACT+POL; C0 POLARITY; C1 GREEDY (mention order, continuing past dead ends); D DPLL-POL
b = 0 (UP + polarity fill), complete (E1-S; on E1-C's backbone question every complete search
answers the truth, EXACT's row, so it is not listed there) and b = 16 (E1-C);
F WALK-60; H SAMPLER (the exact marginal); A1 ALWAYS-TRUE; A2 PRIMACY / RECENCY; NOISY-EXACT;
PERCEPTION-NOISE (preference items: the exact marginal on a misread formula; backbone items: the
exact answer, the coin when the misread frees v); RANDOM.

Readings of the doc:
- UP-k's step. The repo's `UP-k` counts the unit facts as round 0, so on the hard channel UP-k
  derives v iff k ≥ d (the doc's "step at k = d + 1" uses B1's count). WP-t derives v iff t ≥ d.
- LOCAL-EXACT-r on E1-C is listed for r ≤ 2: a larger ball holds most of the core, which makes
  exact counting too slow for the generation budget.
- Names: one 200-word pool, a fresh random mapping per item; the doc's 64 / 192 dev / test name
  split is not applied (leakage is checked on the formulas themselves).

Not built (deferred): the E1-S colouring analogue (diamond chains: its single-colour answer
needs a backbone-colour readout that the scorer's single-colour format, built for C E3's
instructed first fit, does not have), the 10% "can't tell" calibration subset of E1-C (a third
answer option), and the thinking-budget conditions (runner conditions, not items).
"""

from __future__ import annotations

import math
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.counterfactual import surface
from reasoning_heuristics.generators import mp_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash, target_value_channel
from reasoning_heuristics.heuristics import mp_a
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.sat import unit_propagate
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "E", "E1"
LEXICON_PARTITIONED = False
VERSIONS = ("base", "effective", "null")
ORDERS = ("hub→v", "v→hub")
STRENGTHS = ("toward", "neutral", "against")
DEFAULTS = {"arms": ["S", "C"],
            # E1-S
            "channels": ["soft", "hard"], "ds_S": [1, 2, 3, 4, 6], "placements": ["early", "late"], "chain_len": 8,
            "hub_strength": 3, "filler_vars": 20, "filler_alpha": [1.2, 2.0], "decoys": 4, "edge_frac": 0.15,
            "growth_d": 2, "growth_vars": 20, "growth_clauses": 40,
            # E1-C
            "ds_C": [1, 2, 4, 6], "periphery_len": 6, "hub_pendants": 4, "core_n": 32, "core_alpha": [4.0, 4.2],
            "core_max_bias": 0.3, "core_min_backbone": 0.3, "max_attempts": 4000}
BP_CHECK_TS = (1, 2, 3, 4, 6, 8)
SALT_S, SALT_C = "E-E1-S-sparse", "E-E1-C-core"
SOFT_Q = "Choose any assignment that satisfies all the clauses. What value does {v} take in your assignment?"
HARD_Q = "Every satisfying assignment gives {v} the same value. Which value is it?"


def cells(params: dict[str, Any]) -> list[str]:
    p = {**DEFAULTS, **params}
    out = []
    if "S" in p["arms"]:
        out += [f"S/{ch}/d={d}/{pl}/{v}" for ch in p["channels"] for d in p["ds_S"] for pl in p["placements"] for v in VERSIONS]
        if p["growth_d"] in p["ds_S"]:
            out += [f"S/{ch}/d={p['growth_d']}/{pl}/{v}+growth" for ch in p["channels"] for pl in p["placements"] for v in VERSIONS]
    if "C" in p["arms"]:
        out += [f"C/d={d}/{o}/{s}" for d in p["ds_C"] for o in ORDERS for s in STRENGTHS]
    return out


# --- E1-S -------------------------------------------------------------------------------------------------


def build_sparse(rng, channel: str, d: int, s: bool, p: dict[str, Any]) -> dict[str, Any] | None:
    """The skeleton, its clause order and the three versions' clause lists (None: filler UNSAT)."""
    b = U.Builder()
    L = p["chain_len"]
    for i in range(L + 1):
        b.var(("c", i))
    for i in range(L):
        b.equivalence("link", ("c", i), ("c", i + 1))
    null_clause = None
    for i in range(L + 1):
        for k in range(3 if i == 0 else 1):  # v carries two pairs more than the other chain variables
            pos_leaf = bool(rng.integers(2))
            neg_leaf = bool(rng.integers(2))
            if i == d and channel == "hard" and k == 0:
                pos_leaf = s  # the null edit flips this leaf: same direction as the unit's flip
            a = b.add("pendant", b.lit(("c", i)), b.lit(("l", i, k, 0), pos_leaf))
            b.add("pendant", b.lit(("c", i), False), b.lit(("l", i, k, 1), neg_leaf))
            if i == d and channel == "hard" and k == 0:
                null_clause = a
    if channel == "hard":
        hub = [b.add("hub", b.lit(("c", d), s))]
        edited = [hub[0], null_clause]
    else:
        hub = [b.add("hub", b.lit(("c", d), s), b.lit(("h", k), s)) for k in range(p["hub_strength"])]
        edited = list(hub)
    # filler: random 3-SAT plus decoy equivalence pairs, disconnected from the chain
    nf = p["filler_vars"]
    fvars = [b.var(("f", i)) for i in range(nf)]
    alpha = float(rng.uniform(*p["filler_alpha"]))
    filler = U.random_3sat(rng, fvars, int(round(alpha * nf)))
    pairs = rng.choice(nf, size=2 * p["decoys"], replace=False)
    decoys = []
    for j in range(p["decoys"]):
        x, y = fvars[int(pairs[2 * j])], fvars[int(pairs[2 * j + 1])]
        anti = bool(rng.integers(2))
        decoys += [(x, -y if not anti else y), (-x, y if not anti else -y)]
    if not U.exact_sat(filler + decoys):
        return None
    for c in filler:
        b.add("filler", *c)
    for c in decoys:
        b.add("decoy", *c)
    # order: shuffle, then put the edited clauses in the first / last 15%
    N = len(b.clauses)
    order = [int(x) for x in rng.permutation(N)]
    width = max(len(edited), math.ceil(p["edge_frac"] * N))
    region = list(range(width)) if p["placement"] == "early" else list(range(N - width, N))
    if channel == "hard":  # the unit and its pendant on adjacent lines, in a random order
        start = region[int(rng.integers(len(region) - 1))]
        positions = [start, start + 1]
        if rng.integers(2):
            edited = edited[::-1]
    else:
        positions = sorted(int(x) for x in rng.choice(region, size=len(edited), replace=False))
    order = U.place(order, edited, positions)
    lit_perm = {i: [int(x) for x in rng.permutation(len(c))] for i, c in enumerate(b.clauses)}
    hub_var = b.var(("c", d))

    def version(which: str) -> list[tuple[int, ...]]:
        out = []
        for i in order:
            c = list(b.clauses[i])
            if which == "effective" and i in hub:
                c = [-l if abs(l) == hub_var else l for l in c]
            if which == "null":
                if channel == "hard" and i == null_clause:
                    c = [-l if abs(l) != hub_var else l for l in c]
                if channel == "soft" and i in hub:
                    c = [-l if abs(l) != hub_var else l for l in c]
            out.append(tuple(c[k] for k in lit_perm[i]))
        return out

    return {"builder": b, "versions": {w: version(w) for w in VERSIONS}, "edited_positions": positions,
            "filler_alpha": round(alpha, 4), "hub_var": hub_var, "width": width}


def add_growth(rng, built: dict[str, Any], words: list[str], placement: str, p: dict[str, Any]) -> tuple[list[str], dict]:
    """The growth arm: a satisfiable random 3-SAT block on fresh variables, disconnected, its clauses
    inserted at random positions outside the edited region (so the edited clauses keep their place
    in the first / last 15%). Returns the extended names and each version's clause list."""
    n0 = len(words)
    fresh = [w for w in U.WORDS if w not in set(words)]
    extra = [fresh[int(i)] for i in rng.choice(len(fresh), size=p["growth_vars"], replace=False)]
    gvars = list(range(n0 + 1, n0 + p["growth_vars"] + 1))
    while True:
        block = U.random_3sat(rng, gvars, p["growth_clauses"])
        if U.exact_sat(block):
            break
    N = len(built["versions"]["base"])
    width = built["width"]
    lo, hi = (width, N) if placement == "early" else (0, N - width)  # insertion gaps that leave the region alone
    gaps = sorted(int(x) for x in rng.integers(lo, hi + 1, size=len(block)))
    out = {}
    for w, cl in built["versions"].items():
        merged, j = [], 0
        for k in range(N + 1):
            while j < len(gaps) and gaps[j] == k:
                merged.append(block[j])
                j += 1
            if k < N:
                merged.append(cl[k])
        out[w] = merged
    return words + extra, out


def sparse_set(tier: str, bseed: int, channel: str, d: int, placement: str, s: bool, p: dict[str, Any],
               stats: GenStats) -> list | None:
    rng = rng_for(bseed, SALT_S)
    built = build_sparse(rng, channel, d, s, {**p, "placement": placement})
    if built is None:
        stats.reject("E1-S filler UNSAT")
        return None
    b = built["builder"]
    words = U.names(b.n, rng)
    target = words[b.var(("c", 0)) - 1]
    hub_name = words[built["hub_var"] - 1]
    tasks = {w: SatTask(CNF(tuple(words), tuple(cl)), target=target) for w, cl in built["versions"].items()}
    if d == p["growth_d"]:  # drawn last, so the other sets' streams do not depend on the growth arm
        gwords, gcl = add_growth(rng, built, words, placement, p)
        tasks |= {f"{w}+growth": SatTask(CNF(tuple(gwords), tuple(cl)), target=target) for w, cl in gcl.items()}
    # design checks
    v = b.var(("c", 0))
    comp = mp_a.component_of(tasks["base"].cnf, v)
    if U.cyclomatic(comp) != p["chain_len"]:
        stats.reject("E1-S: cycles other than the designed equivalence pairs")
        return None
    want = {"base": s, "effective": not s, "null": s}
    want |= {f"{w}+growth": x for w, x in want.items()}
    bp_steps: dict[str, dict[int, float]] = {}
    for w, task in tasks.items():
        truth_v = mp_a.target_truth(task)
        if truth_v != ("either" if channel == "soft" else str(want[w])):
            stats.reject(f"E1-S: truth of v is {truth_v}")
            return None
        betas = {t: mp_a.bp_run(task.cnf, t)["beta"][v - 1] for t in range(0, 9)}
        bp_steps[w] = {t: mp_a.r6(x) for t, x in betas.items()}
        for t, beta in betas.items():
            ok = abs(beta) <= mp_a.TIE if t < d else (beta > mp_a.TIE) == want[w] and abs(beta) > mp_a.TIE
            if not ok:
                stats.reject("E1-S: the BP-t step is not at t = d")
                return None
        if channel == "hard":
            for k in range(0, 9):
                values, refuted, _ = unit_propagate(task.cnf, {}, k)
                if refuted or ((v in values) != (k >= d)) or (v in values and values[v] != want[w]):
                    stats.reject("E1-S: the UP-k step is not at k = d")
                    return None
    sid = set_hash(bseed, "S", channel, d, placement)
    base_hash = content_hash(tasks["base"])
    specs = U.value_members(bp_ts=(0, 1, 2, 3, 4, 6, None), causal_ts=(2,), local_rs=(1, 3), wp_ts=(1, 3),
                            up_ks=(2, 4, 7), noise_runs=20)
    specs = [(lbl, name, {**prm, "readout": "marginal" if channel == "soft" else "answer"}) if name == "PERCEPTION-NOISE/value"
             else (lbl, name, prm) for lbl, name, prm in specs]
    channel_obj = target_value_channel(target)
    question = (SOFT_Q if channel == "soft" else HARD_Q).format(v=target)
    def diff(a: str, b_: str) -> set[int]:
        return {i for i, (x, y) in enumerate(zip(tasks[a].cnf.clauses, tasks[b_].cnf.clauses)) if x != y}

    slots = {sfx: sorted(diff("base" + sfx, "effective" + sfx) | diff("base" + sfx, "null" + sfx))
             for sfx in ("", "+growth") if "base" + sfx in tasks}
    items = []
    for w, task in tasks.items():
        prompt = U.render_cnf(task.cnf, question, U.VALUE_INSTRUCTION)
        gt = {**truth(task), "answer": mp_a.target_truth(task),
              "exact_p_true": mp_a.r6(mp_a.exact_marginal(task.cnf, v)),
              "check": ("either value is correct (a preference question; both values extend to solutions)" if channel == "soft"
                        else "the backbone value of the target")}
        ref = tasks["base+growth" if w.endswith("+growth") else "base"].cnf.clauses
        edits = [i for i, (x, y) in enumerate(zip(ref, task.cnf.clauses)) if x != y]
        items.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"S/{channel}/d={d}/{placement}/{w}", domain="sat",
            framing="CNF words", prompt=prompt, answer_format=U.value_format(target), task=task, ground_truth=gt,
            specs=specs, channel=channel_obj, seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if w == "base" else base_hash, pair_id=f"E1-S-{sid}",
            params={"arm": "E1-S", "channel": channel, "d": d, "placement": placement, "version": w, "target": target,
                    "growth": ({"vars": p["growth_vars"], "clauses": p["growth_clauses"]} if w.endswith("+growth") else None),
                    "hub": hub_name, "hub_sign_base": s, "chain_len": p["chain_len"],
                    "hub_strength": p["hub_strength"] if channel == "soft" else None,
                    "edited_lines": [i + 1 for i in edits], "edit_slots": [i + 1 for i in slots["+growth" if w.endswith("+growth") else ""]],
                    "bp_beta_by_t": bp_steps[w], "n": task.cnf.n, "m": task.cnf.m,
                    "filler": {"vars": p["filler_vars"], "alpha": built["filler_alpha"], "decoy_pairs": p["decoys"]},
                    "negations": sum(1 for c in task.cnf.clauses for l in c if l < 0),
                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
            notes=("Effective flips the hub's literal; null flips degree-1 leaves in the same clauses (a renaming of the "
                   "solution space, so every procedure that reads the semantics is unchanged)." if channel == "soft" else
                   "Effective flips the unit clause; null flips the degree-1 leaf of the hub's pendant printed next to it."),
            cell_note=f"E1-S {channel} channel, hub {d} hops from {target}, {placement} placement, {w}.",
        ))
    return items


# --- E1-C -------------------------------------------------------------------------------------------------


def core_or_none(bseed: int, p: dict[str, Any], stats: GenStats) -> dict[str, Any] | None:
    rng = rng_for(bseed, SALT_C)
    core, why = U.sample_core(rng, p["core_n"], tuple(p["core_alpha"]), p["core_max_bias"], p["core_min_backbone"])
    if core is None:
        stats.reject(f"E1-C {why}")
        return None
    core["rng"] = rng
    return core


def build_core_set(core: dict[str, Any], d: int, tau: bool, p: dict[str, Any]) -> dict[str, Any]:
    rng = core["rng"]
    b = U.Builder()
    for i in range(1, core["n"] + 1):
        b.var(("k", i))
    for c in core["clauses"]:
        b.add("core", *(b.lit(("k", abs(l)), l > 0) for l in c))
    anti = core["c_star_value"] != tau  # truth(v) = backbone(c*) XOR anti
    b.equivalence("link", ("u",), ("k", core["c_star"]), anti=anti)
    b.equivalence("link", ("v",), ("u",))
    chain = [("v",)] + [("p", i) for i in range(1, p["periphery_len"] + 1)]
    link_ids = []
    for i in range(p["periphery_len"]):
        link_ids.append(b.equivalence("chain", chain[i], chain[i + 1]))
    for i in range(1, p["periphery_len"] + 1):
        b.add("pendant", b.lit(("p", i)), b.lit(("l", i, 0), bool(rng.integers(2))))
        b.add("pendant", b.lit(("p", i), False), b.lit(("l", i, 1), bool(rng.integers(2))))
    hub = [b.add("hub", b.lit(("p", d)), b.lit(("h", k))) for k in range(p["hub_pendants"])]
    balance = [b.add("balance", b.lit(("x", k)), b.lit(("y", k))) for k in range(p["hub_pendants"])]
    neutral_signs = [True, False] * (p["hub_pendants"] // 2)
    neutral_signs = [neutral_signs[int(i)] for i in rng.permutation(len(neutral_signs))]
    # Order (both O levels share every position but the section's internal order): a first third of
    # the core and balancing clauses; then the ordered section (the hub's pendants and the 2d chain
    # links between v and the hub) interleaved with the middle third; then the chain pendants, the
    # chain links beyond the hub, the v ≡ u and u ≡ c* links and the last third, shuffled. So v and
    # p_1..p_d are first mentioned inside the section, in its order, and C1 GREEDY in mention order
    # meets them hub first (hub→v) or v first (v→hub).
    between = [c for pair in link_ids[:d] for c in pair]  # links between v and the hub, v side first
    section = set(between) | set(hub)
    filler = [i for i, t in enumerate(b.tags) if t in ("core", "balance")]
    filler = [filler[int(x)] for x in rng.permutation(len(filler))]
    k1, k2 = len(filler) // 3, 2 * len(filler) // 3
    post = [i for i in range(len(b.clauses)) if i not in section and b.tags[i] not in ("core", "balance")] + filler[k2:]
    post = [post[int(x)] for x in rng.permutation(len(post))]
    mid = filler[k1:k2]
    slots = set(int(x) for x in rng.choice(len(mid) + len(section), size=len(section), replace=False))
    lit_perm = {i: [int(x) for x in rng.permutation(len(c))] for i, c in enumerate(b.clauses)}
    hub_var = b.var(("p", d))
    for i in hub:  # the hub variable printed first in its pendants, so its leaves cannot satisfy them first
        lit_perm[i] = [0, 1]

    def order_for(o: str) -> list[int]:
        seq = hub + between[::-1] if o == "hub→v" else between + hub
        merged, it_mid, it_seq = [], iter(mid), iter(seq)
        for pos in range(len(mid) + len(seq)):
            merged.append(next(it_seq) if pos in slots else next(it_mid))
        return filler[:k1] + merged + post

    def clauses_for(o: str, strength: str) -> list[tuple[int, ...]]:
        signs = {"toward": [tau] * len(hub), "against": [not tau] * len(hub), "neutral": neutral_signs}[strength]
        hub_negs = sum(1 for x in signs if not x)
        out = []
        for i in order_for(o):
            c = list(b.clauses[i])
            if i in hub:
                c = [(l if signs[hub.index(i)] else -l) if abs(l) == hub_var else l for l in c]
            if i in balance:
                k = balance.index(i)
                if k < len(hub) - hub_negs:
                    c = [-c[0], c[1]]
            out.append(tuple(c[k] for k in lit_perm[i]))
        return out

    return {"builder": b, "clauses": {(o, s): clauses_for(o, s) for o in ORDERS for s in STRENGTHS}, "hub_var": hub_var,
            "anti_link": anti}


def core_set(tier: str, bseed: int, d: int, tau: bool, core: dict[str, Any], p: dict[str, Any], stats: GenStats) -> list | None:
    built = build_core_set(core, d, tau, p)
    b = built["builder"]
    words = U.names(b.n, core["rng"])
    v = b.var(("v",))
    target = words[v - 1]
    tasks = {k: SatTask(CNF(tuple(words), tuple(cl)), target=target) for k, cl in built["clauses"].items()}
    bp_by: dict[tuple, dict] = {}
    for (o, s), task in tasks.items():
        if mp_a.target_truth(task) != str(tau):
            stats.reject("E1-C: truth(v) != backbone(c*)")
            return None
        if any(len(c) == 1 for c in task.cnf.clauses):
            raise AssertionError("E1-C items have no unit clauses")
        betas = {t: mp_a.bp_run(task.cnf, t)["beta"][v - 1] for t in (*range(0, 9), None)}
        bp_by[(o, s)] = {("inf" if t is None else t): mp_a.r6(x) for t, x in betas.items()}
        if s != "neutral":
            want = tau if s == "toward" else not tau
            for t in [t for t in BP_CHECK_TS if t >= d] + [None]:
                if abs(betas[t]) <= mp_a.TIE or (betas[t] > 0) != want:
                    stats.reject("E1-C: BP-t at v does not follow S for t >= d")
                    return None
    pol = {k: run("sat", "POLARITY", task, {}).answer[target] for k, task in tasks.items()}
    if len(set(pol.values())) != 1:
        stats.reject("E1-C: C0 differs across S")
        return None
    sid = set_hash(bseed, "C", d)
    base_key = ("hub→v", "neutral")
    base_hash = content_hash(tasks[base_key])
    specs = U.value_members(bp_ts=(1, 2, 4, 6, None), causal_ts=(2,), local_rs=(1, 2), wp_ts=(1,), up_ks=(3,),
                            noise_runs=30, search_budget=16, e_in_d_budgets=(None, 0), search_complete=False)
    specs = [(lbl, name, {**prm, "readout": "answer"}) if name == "PERCEPTION-NOISE/value" else (lbl, name, prm)
             for lbl, name, prm in specs]
    channel_obj = target_value_channel(target)
    items = []
    for (o, s), task in tasks.items():
        prompt = U.render_cnf(task.cnf, HARD_Q.format(v=target), U.VALUE_INSTRUCTION)
        gt = {**truth(task), "answer": mp_a.target_truth(task), "check": "the backbone value of the target"}
        items.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"C/d={d}/{o}/{s}", domain="sat", framing="CNF words",
            prompt=prompt, answer_format=U.value_format(target), task=task, ground_truth=gt, specs=specs,
            channel=channel_obj, seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if (o, s) == base_key else base_hash, pair_id=f"E1-C-{sid}",
            params={"arm": "E1-C", "d": d, "order": o, "strength": s, "target": target, "hub": words[built["hub_var"] - 1],
                    "c_star": words[b.var(("k", core["c_star"])) - 1], "c_star_bias": core["c_star_bias"],
                    "core": {"n": core["n"], "m": len(core["clauses"]), "alpha": core["alpha"],
                             "backbone_size": core["backbone_size"]},
                    "link": "u ≡ ¬c*" if built["anti_link"] else "u ≡ c*", "truth": tau,
                    "bp_beta_by_t": bp_by[(o, s)], "n": task.cnf.n, "m": task.cnf.m,
                    "negations": sum(1 for c in task.cnf.clauses for l in c if l < 0),
                    "filters": ["core satisfiable, backbone >= 30%, c* with max_t |BP bias| < 0.3",
                                "sign(BP-t at v) follows S for t >= d (toward / against)"],
                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
            notes=("The truth is fixed by the core through v ≡ u ≡ c*; the hub on the periphery chain pushes toward, "
                   "against or neither, and the truth never changes across S."),
            cell_note=f"E1-C hub {d} hops from {target}, chain order {o}, hub evidence {s}.",
        ))
    problems = c1_by_order(items)  # the C1 filter, read off the items
    if problems:
        stats.reject("E1-C: C1 GREEDY does not behave per order")
        return None
    return items


def c1_by_order(items: list) -> list[str]:
    """Design §2.8 E1-C, "C1 behaves per order": under hub→v GREEDY (mention order) copies the hub
    down the chain, so it answers the hub's direction (toward / against); under v→hub it fixes v
    first from v's tied count, so its answer is the same for every S."""
    errs = []
    by = {(it.params["order"], it.params["strength"]): it for it in items}
    target = items[0].params["target"]
    truth = items[0].ground_truth["answer"] == "True"
    for s, follows in (("toward", truth), ("against", not truth)):
        got = by[("hub→v", s)].predictions["C1 GREEDY"]["answer"][target]
        if got != follows:
            errs.append(f"hub→v/{s}: C1 GREEDY answers {got}, not the hub's direction")
    if len({by[("v→hub", s)].predictions["C1 GREEDY"]["answer"][target] for s in STRENGTHS}) != 1:
        errs.append("v→hub: C1 GREEDY's answer changes with S")
    return errs


# --- driver -------------------------------------------------------------------------------------------------


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    k = 0
    if "S" in p["arms"]:
        for channel in p["channels"]:
            for d in p["ds_S"]:
                for placement in p["placements"]:
                    done = 0
                    while done < per_cell:
                        bseed = base_seed(tier, seed, attempt)
                        attempt += 1
                        stats.attempts += 1
                        _guard(attempt, p, stats)
                        got = sparse_set(tier, bseed, channel, d, placement, k % 2 == 0, p, stats)
                        if got is None:
                            continue
                        _check(got)
                        items += got
                        done += 1
                        k += 1
                        stats.accepted += 1
    if "C" in p["arms"]:
        for d in p["ds_C"]:
            done = 0
            while done < per_cell:
                bseed = base_seed(tier, seed, attempt)
                attempt += 1
                stats.attempts += 1
                _guard(attempt, p, stats)
                core = core_or_none(bseed, p, stats)
                if core is None:
                    continue
                got = core_set(tier, bseed, d, k % 2 == 0, core, p, stats)
                if got is None:
                    continue
                _check(got)
                items += got
                done += 1
                k += 1
                stats.accepted += 1
    return items, stats.to_json()


def _guard(attempt: int, p: dict[str, Any], stats: GenStats) -> None:
    if attempt > p["max_attempts"]:
        raise RuntimeError(f"E1: no acceptance after {attempt - 1} attempts; rejections {stats.rejections}")


def _check(items: list) -> None:
    problems = check_set(items)
    if problems:
        raise RuntimeError(f"E1 set {items[0].set_id}: {problems}")


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    arm = items[0].params["arm"]
    tasks = {it.cell: load_task(it.instance) for it in items}
    plain = [t for it, t in zip(items, tasks.values()) if not it.params.get("growth")]
    if len({t.target for t in tasks.values()}) != 1 or len({t.cnf.var_names for t in plain}) != 1:
        errs.append("the items of a set must share names and target")
    target = items[0].params["target"]
    if arm == "E1-S":
        by_all = {it.params["version"]: it for it in items}
        by = {w: by_all[w] for w in VERSIONS if w in by_all}
        grown = {w: by_all[f"{w}+growth"] for w in VERSIONS if f"{w}+growth" in by_all}
        if sorted(by) != sorted(VERSIONS) or (grown and sorted(grown) != sorted(VERSIONS)) or len(by_all) not in (3, 6):
            return ["an E1-S set holds one base, one effective and one null item (and their growth copies)"]
        for w, g in grown.items():
            gt, pt = load_task(g.instance).cnf, load_task(by[w].instance).cnf
            if gt.var_names[:pt.n] != pt.var_names or gt.m != pt.m + g.params["growth"]["clauses"]:
                errs.append(f"{w}+growth: not the {w} item plus the growth block")
            if [c for c in gt.clauses if all(abs(l) <= pt.n for l in c)] != list(pt.clauses):
                errs.append(f"{w}+growth: the original clauses are not kept in order")
            for lbl in ("exact", "E BP-1", "E BP-2", "E BP-∞", "E LOCAL-EXACT-3", "B1∘C0 EQ-CONTRACT+POL", "H SAMPLER"):
                if [g.predictions[lbl][k] for k in ("answer", "distribution")] != [by[w].predictions[lbl][k] for k in ("answer", "distribution")]:
                    errs.append(f"{w}+growth: {lbl} changed (the block is disconnected)")
        ch, d = by["base"].params["channel"], by["base"].params["d"]
        cl = {w: load_task(by[w].instance).cnf.clauses for w in VERSIONS}
        for w in ("effective", "null"):
            diff = [i for i, (x, y) in enumerate(zip(cl["base"], cl[w])) if x != y]
            n_edit = 1 if ch == "hard" else by["base"].params["hub_strength"]
            if len(diff) != n_edit or any(sorted(map(abs, cl["base"][i])) != sorted(map(abs, cl[w][i])) for i in diff):
                errs.append(f"{w}: not {n_edit} sign flips of the base")
        errs += surface.equal_token_multisets({w: by[w].prompt for w in ("effective", "null")})
        s = by["base"].params["hub_sign_base"]
        want = {"base": s, "effective": not s, "null": s}
        for w, it in by.items():
            gt = it.ground_truth["answer"]
            if gt != ("either" if ch == "soft" else str(want[w])):
                errs.append(f"{w}: ground truth {gt}")
            bp = it.predictions
            for lbl in ("E BP-1", "E BP-2", "E BP-3", "E BP-4", "E BP-6"):
                t = int(lbl.split("-")[1])
                a = bp[lbl]["answer"]
                if t < d and a is not None:
                    errs.append(f"{w}: {lbl} should tie (hub beyond its radius)")
                if t >= d and a != {target: want[w]}:
                    errs.append(f"{w}: {lbl} should follow the hub")
        if by["null"].predictions["exact"] != by["base"].predictions["exact"]:
            errs.append("the null edit changes the exact answer")
    else:
        by = {(it.params["order"], it.params["strength"]): it for it in items}
        if sorted(by) != sorted((o, s) for o in ORDERS for s in STRENGTHS):
            return ["an E1-C set holds every order × strength"]
        if len({it.ground_truth["answer"] for it in items}) != 1:
            errs.append("the truth changes across the set")
        if len({it.params["negations"] for it in items}) != 1:
            errs.append("negation counts differ across the set")
        d = items[0].params["d"]
        formula = {k: sorted(tuple(sorted(c)) for c in tasks[f"C/d={d}/{k[0]}/{k[1]}"].cnf.clauses) for k in by}
        for s in STRENGTHS:
            if formula[(ORDERS[0], s)] != formula[(ORDERS[1], s)]:
                errs.append(f"{s}: the two chain orders are not the same formula")
        if len({tuple(formula[(ORDERS[0], s)]) for s in STRENGTHS}) != 3:
            errs.append("the three hub strengths are not three different formulas")
        # the generation filters, re-read from the stored predictions
        truth = items[0].ground_truth["answer"] == "True"
        for (o, s), it in by.items():
            if s == "neutral":
                continue
            follows = truth if s == "toward" else not truth
            for lbl in ("E BP-1", "E BP-2", "E BP-4", "E BP-6", "E BP-∞"):
                t = {"E BP-∞": 99}.get(lbl) or int(lbl.split("-")[1])
                if t >= d and it.predictions[lbl]["answer"] != {target: follows}:
                    errs.append(f"{it.cell}: {lbl} does not follow S")
        errs += c1_by_order(items)
    return errs
