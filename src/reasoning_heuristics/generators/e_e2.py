"""E E2: soft vs hard, second-order evidence (SOFT) (E §2.8 E2, §2.13 E2).

Periphery-core items, SAT rendering, one variable's value asked (the backbone question; single
word, `SatTask.target`, scored on the target-value channel).

Skeleton (one per set; all 24 cells are built on it):
- Core: as E1-C (random 3-SAT, n_K = 32 by default, α ~ U[4.0, 4.2], satisfiable, backbone >= 30%,
  a backbone variable c* with max over BP-t (t = 0..8, ∞) of |β| < 0.3, the least-biased one).
- Link: u ≡ c*, and v ≡ u or v ≡ ¬u; both forms give v one positive and one negative occurrence.
- Local gadget: 4 local 3-clauses on v, each with two fresh satellites; every satellite s has 3
  pendant 2-clauses (σ_s·s or leaf) with a common sign σ_s ~ Bernoulli(½) (cavity marginal 8/9
  toward σ_s).
- 12 balancing clauses on fresh degree-1 pairs keep the negation count equal across all 24 cells.
- 6 decoy satellites (a fresh variable with 3 same-sign pendants), in pairs in 3-clauses on a
  fresh degree-1 variable each, disconnected from v and the core, so the pattern does not mark v.

Factors (cells A × B × D × O = 3 × 2 × 2 × 2 = 24):
- A (v's own polarity in the 4 local clauses): 3+1-, 2+2-, 1+3-;
- B (second-order evidence): pro-T = v's positive local clauses are critical (both satellite
  literals likely false: sign -σ_s) and its negative ones slack (sign σ_s); pro-F the reverse;
- D (truth): the v-u link's sign;
- O (order): sat-first = every satellite pendant before every local clause (satellites first
  mentioned before v); v-first = the local clauses before the pendants. The link clauses (v's
  last mentions) come last in both levels. The other clauses (core, balancing, decoys) keep one
  order; the gadget blocks are interleaved into its first and second halves. v is printed first
  in its local clauses.
The base item is A = 2+2-, B = pro-T, D = T, O = sat-first; the other 23 are derived from it.

Checked on every skeleton (rejected otherwise): truth(v) = D in all 24 cells; sign(BP-0 at v)
follows A (tie when A is tied); sign(BP-t at v) = B for t ∈ {1, 2, 3, 4, 6, 8}; C1 GREEDY in
mention order answers B under sat-first and A under v-first (A tied: either).

Members (read on v's value; `mp_a_util.value_members`): EXACT; E BP-0, BP-1, BP-2, BP-4, BP-∞,
BP-2-CAUSAL, LOCAL-EXACT-1, WP-1, E-in-D (complete, and b = 0: the BP-2 value); B1 UP-3 (silent:
no unit clause); B1∘C0 EQ-CONTRACT+POL; C0 POLARITY; C1 GREEDY; D DPLL-POL b = 0 and b = 16 (a
complete search answers the truth on these backbone items, EXACT's row, so it is not listed);
F WALK-60; H SAMPLER; A1 ALWAYS-TRUE; A2 PRIMACY / RECENCY; NOISY-EXACT; PERCEPTION-NOISE
(exact answer on a misread formula); RANDOM.

Readings of the doc:
- Balancing: the doc lists 12 balancing clauses; here they equalise the negation count across
  the 24 cells exactly (the local clauses carry 0-12 negations depending on A and B).
- Decoys: "6 decoy satellites elsewhere, unrelated to v" are built as two-satellite 3-clauses on a
  fresh variable (disconnected), since attaching them to the core would change its backbone.
- LOCAL-EXACT is listed for r = 1 only: larger balls reach into the core (see E1).

Not built (deferred): the entailment rendering (NL premises, follows / its negation follows /
neither; 480 items in the doc). It needs a three-option answer format and the R-3way readout,
neither of which the scorer or the zoo has yet.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import mp_a_util as U
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash, target_value_channel
from reasoning_heuristics.heuristics import mp_a
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "E", "E2"
LEXICON_PARTITIONED = False
AS = {"3+1-": 3, "2+2-": 2, "1+3-": 1}  # positive local clauses
BS = ("pro-T", "pro-F")
DS = ("T", "F")
OS = ("sat-first", "v-first")
BASE_CELL = ("2+2-", "pro-T", "T", "sat-first")
DEFAULTS = {"core_n": 32, "core_alpha": [4.0, 4.2], "core_max_bias": 0.3, "core_min_backbone": 0.3, "local": 4,
            "pendants": 3, "balancing": 12, "decoys": 6, "max_attempts": 4000}
BP_CHECK_TS = (1, 2, 3, 4, 6, 8)
SALT = "E-E2-soft"
QUESTION = "Every satisfying assignment gives {v} the same value. Which value is it?"


def cells(params: dict[str, Any]) -> list[str]:
    return [cell(a, b, d, o) for a in AS for b in BS for d in DS for o in OS]


def cell(a: str, b: str, d: str, o: str) -> str:
    return f"A={a}/B={b}/D={d}/O={o}"


def build_skeleton(rng, core: dict[str, Any], p: dict[str, Any]) -> dict[str, Any]:
    b = U.Builder()
    for i in range(1, core["n"] + 1):
        b.var(("k", i))
    core_ids = [b.add("core", *(b.lit(("k", abs(l)), l > 0) for l in c)) for c in core["clauses"]]
    v = b.var(("v",))
    u = b.var(("u",))
    sat = [[b.var(("s", j, k)) for k in range(2)] for j in range(p["local"])]
    sigma = {x: bool(rng.integers(2)) for row in sat for x in row}
    pendants = [b.add("pendant", b.lit(("s", j, k), sigma[sat[j][k]]), b.lit(("leaf", j, k, q), bool(rng.integers(2))))
                for j in range(p["local"]) for k in range(2) for q in range(p["pendants"])]
    local = [b.add("local", v, sat[j][0], sat[j][1]) for j in range(p["local"])]  # signs set per cell
    link_uc = b.equivalence("link", ("u",), ("k", core["c_star"]))
    link_vu = b.equivalence("link", ("v",), ("u",))  # sign set per cell (D)
    balance = [b.add("balance", b.lit(("x", k)), b.lit(("y", k))) for k in range(p["balancing"])]
    decoys = []
    for j in range(p["decoys"] // 2):
        ds = [b.var(("dsat", j, k)) for k in range(2)]
        for x in ds:
            sx = bool(rng.integers(2))
            decoys += [b.add("decoy", x if sx else -x, b.lit(("dleaf", x, q), bool(rng.integers(2)))) for q in range(p["pendants"])]
        decoys.append(b.add("decoy", b.lit(("dw", j), bool(rng.integers(2))), *(x if rng.integers(2) else -x for x in ds)))
    filler = core_ids + balance + decoys
    filler = [filler[int(i)] for i in rng.permutation(len(filler))]
    half = len(filler) // 2
    F1, F2 = filler[:half], filler[half:]
    slots = {}
    for o in OS:
        first, second = (pendants, local) if o == "sat-first" else (local, pendants)
        slots[o] = (sorted(int(x) for x in rng.choice(len(F1) + len(first), size=len(first), replace=False)),
                    sorted(int(x) for x in rng.choice(len(F2) + len(second), size=len(second), replace=False)))
    pend_perm = [pendants[int(i)] for i in rng.permutation(len(pendants))]
    local_perm = [local[int(i)] for i in rng.permutation(len(local))]
    links = [link_uc[int(i)] for i in rng.permutation(2)] + [link_vu[int(i)] for i in rng.permutation(2)]
    lit_perm = {i: [int(x) for x in rng.permutation(len(c))] for i, c in enumerate(b.clauses)}
    for i in local:  # v first in its local clauses
        lit_perm[i] = [0] + [1 + int(x) for x in rng.permutation(2)]

    def interleave(base: list[int], block: list[int], pos: list[int]) -> list[int]:
        out, ib, ik = [], iter(base), iter(block)
        want = set(pos)
        for k in range(len(base) + len(block)):
            out.append(next(ik) if k in want else next(ib))
        return out

    def order(o: str) -> list[int]:
        first, second = (pend_perm, local_perm) if o == "sat-first" else (local_perm, pend_perm)
        return interleave(F1, first, slots[o][0]) + interleave(F2, second, slots[o][1]) + links

    backbone_u = core["c_star_value"]  # u ≡ c*

    def clauses(a: str, bb: str, dd: str, o: str) -> list[tuple[int, ...]]:
        n_pos = AS[a]
        truth_v = dd == "T"
        anti = truth_v != backbone_u  # v ≡ ¬u when the truth must differ from u's backbone value
        signs: dict[int, tuple[int, ...]] = {}
        negs = 0
        for j, i in enumerate(local):
            positive = j < n_pos
            critical = positive if bb == "pro-T" else not positive
            lits = [v if positive else -v]
            for x in sat[j]:
                pos_lit = (not sigma[x]) if critical else sigma[x]  # critical: the likely-false literal
                lits.append(x if pos_lit else -x)
            negs += sum(1 for l in lits if l < 0)
            signs[i] = tuple(lits)
        vu = {link_vu[0]: (v, u) if anti else (v, -u), link_vu[1]: (-v, -u) if anti else (-v, u)}
        out = []
        for i in order(o):
            c = signs.get(i) or vu.get(i) or b.clauses[i]
            c = list(c)
            if i in balance and balance.index(i) < p["balancing"] - negs:
                c = [-c[0], c[1]]
            out.append(tuple(c[k] for k in lit_perm[i]))
        return out

    return {"builder": b, "clauses": clauses, "v": v}


def skeleton_set(tier: str, bseed: int, p: dict[str, Any], stats: GenStats) -> list | None:
    rng = rng_for(bseed, SALT)
    core, why = U.sample_core(rng, p["core_n"], tuple(p["core_alpha"]), p["core_max_bias"], p["core_min_backbone"])
    if core is None:
        stats.reject(f"E2 {why}")
        return None
    sk = build_skeleton(rng, core, p)
    b = sk["builder"]
    words = U.names(b.n, rng)
    v = sk["v"]
    target = words[v - 1]
    tasks, bp = {}, {}
    for key in [(a, bb, dd, o) for a in AS for bb in BS for dd in DS for o in OS]:
        a, bb, dd, o = key
        task = SatTask(CNF(tuple(words), tuple(sk["clauses"](*key))), target=target)
        if mp_a.target_truth(task) != ("True" if dd == "T" else "False"):
            stats.reject("E2: truth(v) != D")
            return None
        betas = {t: mp_a.bp_run(task.cnf, t)["beta"][v - 1] for t in (*range(0, 9), None)}
        want_b = bb == "pro-T"
        b0 = betas[0]
        if (a == "2+2-" and abs(b0) > mp_a.TIE) or (a != "2+2-" and (abs(b0) <= mp_a.TIE or (b0 > 0) != (AS[a] > 2))):
            stats.reject("E2: sign(BP-0) does not follow A")
            return None
        if any(abs(betas[t]) <= mp_a.TIE or (betas[t] > 0) != want_b for t in BP_CHECK_TS):
            stats.reject("E2: sign(BP-t) != B for some t >= 1")
            return None
        tasks[key] = task
        bp[key] = {("inf" if t is None else t): mp_a.r6(x) for t, x in betas.items()}
    sid = set_hash(bseed, "E2")
    base_hash = content_hash(tasks[BASE_CELL])
    specs = U.value_members(bp_ts=(0, 1, 2, 4, None), causal_ts=(2,), local_rs=(1,), wp_ts=(1,), up_ks=(3,),
                            noise_runs=30, search_budget=16, e_in_d_budgets=(None, 0), search_complete=False)
    specs = [(lbl, name, {**prm, "readout": "answer"}) if name == "PERCEPTION-NOISE/value" else (lbl, name, prm)
             for lbl, name, prm in specs]
    channel = target_value_channel(target)
    items = []
    for key, task in tasks.items():
        a, bb, dd, o = key
        prompt = U.render_cnf(task.cnf, QUESTION.format(v=target), U.VALUE_INSTRUCTION)
        gt = {**truth(task), "answer": mp_a.target_truth(task), "check": "the backbone value of the target"}
        items.append(make_item(
            vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=cell(*key), domain="sat", framing="CNF words",
            prompt=prompt, answer_format=U.value_format(target), task=task, ground_truth=gt, specs=specs,
            channel=channel, seed=bseed, tier=tier, generator=__name__, base_hash=base_hash,
            source_hash=None if key == BASE_CELL else base_hash, pair_id=f"E2-{sid}",
            params={"A": a, "B": bb, "D": dd, "O": o, "target": target, "link_var": words[b.var(("u",)) - 1],
                    "c_star": words[b.var(("k", core["c_star"])) - 1],
                    "c_star_bias": core["c_star_bias"],
                    "core": {"n": core["n"], "m": len(core["clauses"]), "alpha": core["alpha"], "backbone_size": core["backbone_size"]},
                    "satellites": [words[b.var(("s", j, k)) - 1] for j in range(p["local"]) for k in range(2)],
                    "bp_beta_by_t": bp[key], "n": task.cnf.n, "m": task.cnf.m,
                    "negations": sum(1 for c in task.cnf.clauses for l in c if l < 0),
                    "filters": ["core satisfiable, backbone >= 30%, c* with max_t |BP bias| < 0.3",
                                "sign(BP-0) = A, sign(BP-t) = B for t in 1..8, C1 GREEDY = B (sat-first) / A (v-first)"],
                    "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
            notes=("v's own polarity (A), its neighbours' tendencies (B) and the truth (D) are set independently; O moves "
                   "the satellite pendants before or after v's local clauses."),
            cell_note=f"E2 cell A = {a}, B = {bb}, D = {dd}, O = {o}.",
        ))
        greedy = items[-1].predictions["C1 GREEDY"]["answer"][target]  # the C1 filter, read off the item
        if o == "sat-first" and greedy != (bb == "pro-T"):
            stats.reject("E2: C1 GREEDY does not follow B under sat-first")
            return None
        if o == "v-first" and a != "2+2-" and greedy != (AS[a] > 2):
            stats.reject("E2: C1 GREEDY does not follow A under v-first")
            return None
    return items


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    while stats.accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        if attempt > p["max_attempts"]:
            raise RuntimeError(f"E2: no acceptance after {attempt - 1} attempts; rejections {stats.rejections}")
        got = skeleton_set(tier, bseed, p, stats)
        if got is None:
            continue
        problems = check_set(got)
        if problems:
            raise RuntimeError(f"E2 set {got[0].set_id}: {problems}")
        items += got
        stats.accepted += 1
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {(it.params["A"], it.params["B"], it.params["D"], it.params["O"]): it for it in items}
    if len(by) != 24:
        return ["an E2 set holds all 24 cells"]
    tasks = {k: load_task(it.instance) for k, it in by.items()}
    if len({t.cnf.var_names for t in tasks.values()}) != 1 or len({t.target for t in tasks.values()}) != 1:
        errs.append("the cells of a set must share names and target")
    if len({it.params["negations"] for it in items}) != 1:
        errs.append("negation counts differ across the cells")
    for (a, bb, dd, o), it in by.items():
        if it.ground_truth["answer"] != ("True" if dd == "T" else "False"):
            errs.append(f"{it.cell}: truth is not D")
        twin = tasks[(a, bb, dd, "v-first" if o == "sat-first" else "sat-first")]
        if sorted(map(sorted, tasks[(a, bb, dd, o)].cnf.clauses)) != sorted(map(sorted, twin.cnf.clauses)):
            errs.append(f"{it.cell}: the two orders are not the same formula")
        # the generation filters, re-read from the stored predictions
        target = it.params["target"]
        pr = it.predictions
        want_b = bb == "pro-T"
        if any(pr[lbl]["answer"] != {target: want_b} for lbl in ("E BP-1", "E BP-2", "E BP-4")):
            errs.append(f"{it.cell}: BP-t (t >= 1) does not follow B")
        bp0 = pr["E BP-0"]["answer"]
        if (a == "2+2-" and bp0 is not None) or (a != "2+2-" and bp0 != {target: AS[a] > 2}):
            errs.append(f"{it.cell}: BP-0 does not follow A")
        greedy = pr["C1 GREEDY"]["answer"][target]
        if (o == "sat-first" and greedy != want_b) or (o == "v-first" and a != "2+2-" and greedy != (AS[a] > 2)):
            errs.append(f"{it.cell}: C1 GREEDY does not follow B (sat-first) / A (v-first)")
        cnf = tasks[(a, bb, dd, o)].cnf
        last = {cnf.name(l) for c in cnf.clauses[-4:] for l in c}
        if last != {it.params["target"], it.params["link_var"], it.params["c_star"]}:
            errs.append(f"{it.cell}: the link clauses are not the last four")
    return errs
