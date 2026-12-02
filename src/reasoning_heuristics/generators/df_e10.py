"""D/F E10: thrashing ladders. Backjumping and learning (D/F §2.7 E10; HEURISTIC_TAXONOMY §6 P3).

Does the model re-try decisions that played no part in a contradiction (chronological
backtracking, CHR), jump back over them (conflict-directed backjumping, CBJ), or also keep what
it learned (nogood learning, LEARN)? A ladder puts j irrelevant decisions in front of one small
contradiction: CHR re-refutes it under every combination of them (about 2^j times), CBJ and
LEARN once.

Construction (one ladder set per base seed):

1. The core K is D/F E5's K_live (`df_e5.good_cluster`): a minimally unsatisfiable 5-variable
   cluster of 11-16 pure 3-clauses, no triple carrying all 8 sign patterns. UP and FLP-1 are idle,
   so refuting it takes at least 2 decisions under every order. K's clause order, literal order
   and the index order of its variables are drawn once and shared by every item of the set.
2. Decoys: j/2 decoy pair gadgets (`df_e_util.pair_gadget`, 3 satellites each, so each decoy
   occurs in 12 clauses), j ∈ {0, 2, 4, 6}. Rungs are nested: rung j uses the first j/2 of the
   set's three pairs. Every decoy assignment extends, no gadget clause is left open once a pair
   is decided, and the gadgets never touch K.
3. Bridges (`df_e_util.bridge_clause`): one per core variable, core variable i joined to pair
   i mod (j/2), each satisfied once its pair is decided whatever the core does. So the formula is
   one connected component (splitting it into independent parts would escape the thrashing
   without any backjumping), yet no bridge propagates into K or is a reason in a core conflict.
   Rung 0 is K alone.
4. Presentation: the decoys are x1..xj (INDEX), mentioned first (the first clause of each pair
   leads the prompt, decoys first), and occur more often than any core variable (OCC, MOMS at
   the root); then K's variables x(j+1)..x(j+5); the satellites take the remaining names at
   random. K's clauses keep their order, the gadget clauses are interleaved among them at random,
   and the bridges go after the first K clauses that mention all five core variables, so K's
   internal mention order is the same at every rung.
5. Arms at each rung:
   - UNSAT: as above.
   - SAT: K with one literal flipped (`df_e5.twin`: 1-3 cluster solutions), everything else
     identical, so the arms are one literal apart.
   - LEARN: a sub-conflict that recurs in different subtrees after a backjump. Pick a core
     variable z. Q = K without its clauses containing NOT z (so Q with z false is unsatisfiable
     and Q with z true is satisfiable), and R = (NOT z OR a OR w1), (NOT z OR a OR NOT w1),
     (NOT z OR NOT a OR w2), (NOT z OR NOT a OR NOT w2), which says z is false through two
     auxiliaries, so neither value of a forces z. a sits in a decoy-like pair gadget (a, a'; 2
     satellites, so a occurs in 12 clauses) placed after the decoys and before z (x(j+1), x(j+2),
     z = x(j+3)). Searching a, a', then z: z = true conflicts at once through R; z = false
     refutes Q with conflict set {z}. CBJ jumps back to a and refutes Q again in a's other
     branch; LEARN records the nogood (z) after the first refutation and propagates it there.
6. Acceptance: under each of the 6 primary variants (H ∈ {MENTION, INDEX, MOMS} × V ∈ {TRUE,
   MAJ}), on the UNSAT and LEARN arms of every rung, N_CHR(j) = 2^j (N_CHR(0) + 2) - 2 and
   N_CBJ(j) = N_CBJ(0) + j, N_LEARN(j) = N_LEARN(0) + j (the ladder is exact); on the LEARN arm
   N_LEARN < N_CBJ; every decoy occurs in more clauses than any core variable (any variable of
   Q and R on the LEARN arm); every bridge has a satellite to use.

Cells: j ∈ {0, 2, 4, 6} × {UNSAT, SAT, LEARN}, 12 items per set. The base is the j = 0 UNSAT item
(K alone); every other item of the set derives from it.

Answer format: D/F E5's `sat_core_json` (an UNSAT answer lists a core of at most 24 clauses),
scored on the witness channel as "UNSAT/valid-core", "UNSAT/invalid-core" or "UNSAT" (no core).
So a budget default UNSAT (no certificate) is told apart from a certified one.

Members: EXACT (set-valued on SAT; dfb:EXACT-CORE's minimal core on UNSAT and LEARN);
`dfe:DPLL-b[MOMS, MAJ, bt]` for bt ∈ {CHR, CBJ, LEARN}, complete (b = infinity) and at the budget
ladder b ∈ {16, 64, 256} nodes with Δ = UNSAT (no core); BEAM-2; C-UC/STOP (two variants; core =
the dead-end clause) and C-UC/CONT; C-GREEDY; POLARITY; B1 (UP + FLP-1, idle); WALK-k (near-miss,
and claiming UNSAT with its stubborn cluster as the core); MIN-CONFLICTS; A-CORE; NOISY-EXACT;
ALWAYS-UNSAT; RANDOM. The designed clusters handed to A-CORE and the F members are the core's
variables (Q and R's on the LEARN arm) and each gadget's.

Recorded per item: the nodes of CHR, CBJ and LEARN under the 6 primary variants and OCC/MAJ, the
CHR/CBJ work, m/n, the decoys, the core variables, K's (or Q's and R's) clause numbers.

Readings and deviations:
- Forced budgets b ∈ {2k, 4k, 8k, 16k} tokens and output tokens against j are run-time measures
  (`evals/force.py`, budget passes); the node ladder b ∈ {16, 64, 256} is the answer-level
  stand-in that the identification engine can fit.
- Rung sizes grow with j (n = 5, 10, 15, 20 on UNSAT; m/n stays in 2.2-3.2 because each pair
  gadget adds 12 clauses on 5 variables). The SAT arm, the same size at each rung, is the
  control: no member's work grows with j there.
- The learning gadget doubles CBJ's refutation of Q, not more (one relevant decision above z).
- `DENSITY` is not listed: a bare SAT claim is not an answer on this witness channel, and m/n is
  recorded instead (2.2-3.2 at every rung, so any one threshold gives one answer on all rungs).
- OCC (secondary) is recorded, not required: once d_a is decided, d_b's open occurrences halve
  and OCC can take a core variable first.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_b_util as U
from reasoning_heuristics.generators import df_e5 as E5
from reasoning_heuristics.generators import df_e_util as X
from reasoning_heuristics.generators.c_common import count_models
from reasoning_heuristics.generators.common import GenStats, SetSpec, content_hash, make_item, set_hash, witness_channel
from reasoning_heuristics.heuristics import df_b as B
from reasoning_heuristics.heuristics import df_e as DE
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E10"
LEXICON_PARTITIONED = False
ARMS = ("UNSAT", "SAT", "LEARN")
DEFAULTS = {"js": [0, 2, 4, 6], "cluster_size": [11, 16], "twin_solutions": [1, 3], "satellites": 3,
            "a_satellites": 2, "budgets": [16, 64, 256], "walk_runs": 50, "max_attempts": 2000}
PRIMARY = [(o, v) for o in ("MENTION", "INDEX", "MOMS") for v in ("TRUE", "MAJ")]
ORDERS = PRIMARY + [("OCC", "MAJ")]
FILTERS = ["K: E5's MU 5-variable cluster (11-16 clauses, no triple with all 8 sign patterns); SAT twin 1-3 solutions",
           "the ladder is exact under the 6 primary variants: N_CHR(j) = 2^j (N_CHR(0) + 2) - 2, N_CBJ and N_LEARN grow by j",
           "LEARN arm: N_LEARN < N_CBJ under the 6 primary variants at every rung",
           "every decoy occurs in more clauses than any core variable"]

# internal variable ids (renamed per item): core local v -> v + 1; decoy pair q -> D + 2q + 1, D + 2q + 2;
# satellites of pair q from SAT0 + 10q; learning gadget: a, a', w1, w2, and a's satellites from ASAT0
D, SAT0, A1, A2, W1, W2, ASAT0 = 1000, 2000, 3001, 3002, 3003, 3004, 3100


def cells(params: dict[str, Any]) -> list[str]:
    js = params.get("js", DEFAULTS["js"])
    return [f"j={j}/{arm}" for j in js for arm in ARMS]


# --- one ladder set -------------------------------------------------------------------------------------


def _bridges(rng, core_vars: list[int], cands: list[list], npairs: int) -> list[tuple[int, ...]] | None:
    out = []
    for i, c in enumerate(core_vars):
        cd = cands[i % npairs]
        if not cd:
            return None
        br = X.bridge_clause(rng, c, cd[int(rng.integers(len(cd)))])
        out.append(tuple(br[int(k)] for k in rng.permutation(3)))
    return out


def _place_bridges(rng, seq: list, prefix_end: int, bridges: list) -> list:
    out = list(seq)
    for br in bridges:
        out.insert(int(rng.integers(prefix_end + 1, len(out) + 1)), ("o", br))
    return out


def _prefix_end(seq: list, core: list[tuple[int, ...]], want: set[int]) -> int:
    """Index in seq of the core clause after which every variable in `want` has been mentioned."""
    seen: set[int] = set()
    for pos, (kind, c) in enumerate(seq):
        if kind == "K":
            seen |= {abs(l) for l in core[c]}
            if want <= seen:
                return pos
    raise AssertionError("the core does not mention every variable it should")


def _rename(clauses: list[tuple[int, ...]], first: list[int], rest: list[int], rng) -> tuple[CNF, dict[int, int]]:
    mapping = {v: i + 1 for i, v in enumerate(first)}
    for i, k in enumerate(rng.permutation(len(rest))):
        mapping[rest[int(k)]] = len(first) + i + 1
    used = {abs(l) for c in clauses for l in c}
    if used != set(mapping):
        raise AssertionError("E10: the renaming does not cover exactly the formula's variables")
    return U.make_cnf(len(mapping), [tuple(mapping[abs(l)] * (1 if l > 0 else -1) for l in c) for c in clauses]), mapping


def build_ladder(rng, p: dict[str, Any]) -> dict[str, Any] | None:
    """Every item's CNF and design information for one set, or None (with the reason) when a draw fails."""
    lo, hi = p["cluster_size"]
    K = E5.good_cluster(rng, (lo, hi))
    t = E5.twin(rng, K, *p["twin_solutions"])
    if t is None:
        return {"reject": "no SAT twin with 1-3 cluster solutions"}
    Kt, (fi, _) = t
    zl = int(rng.integers(5))
    rank = [int(x) for x in rng.permutation(5)]  # local core variable -> its place in the core's index block
    corder = [int(x) for x in rng.permutation(len(K))]
    lorder = [[int(x) for x in rng.permutation(3)] for _ in K]

    def core_clauses(cl: list) -> list[tuple[int, ...]]:
        return [tuple(((v + 1) if s else -(v + 1)) for v, s in (cl[i][k] for k in lorder[i])) for i in corder]

    Kc, Ktc = core_clauses(K), core_clauses(Kt)
    flipped_pos = corder.index(fi)
    core_vars = sorted(range(1, 6), key=lambda v: rank[v - 1])
    z = zl + 1
    Q = [c for c in Kc if -z not in c]
    R = [(-z, A1, W1), (-z, A1, -W1), (-z, -A1, W2), (-z, -A1, -W2)]
    qvars = sorted({abs(l) for c in Q for l in c}, key=lambda v: rank[v - 1])
    js = sorted(p["js"])
    npairs_max = max(js) // 2
    pairs = [X.pair_gadget(rng, D + 2 * q + 1, D + 2 * q + 2, p["satellites"], SAT0 + 10 * q) for q in range(npairs_max)]
    agad = X.pair_gadget(rng, A1, A2, p["a_satellites"], ASAT0)
    out: dict[str, Any] = {"K": K, "Kt": Kt, "zl": zl, "rank": rank, "flipped_pos": flipped_pos, "rungs": {}}
    for j in js:
        npairs = j // 2
        decoys = [D + k + 1 for k in range(j)]
        sats = [x for q in range(npairs) for x in pairs[q][2]]
        # UNSAT and SAT arms share one template (they differ in one literal of K)
        top = [("o", pairs[q][0][0]) for q in range(npairs)]
        others = [("o", c) for c in X.shuffled(rng, [c for q in range(npairs) for c in pairs[q][0][1:]])]
        seq = X.interleave(rng, [("K", i) for i in range(len(Kc))], others)
        if npairs:
            br = _bridges(rng, core_vars, [pairs[q][1] for q in range(npairs)], npairs)
            if br is None:
                return {"reject": "a pair has no satellite a bridge can use"}
            seq = _place_bridges(rng, seq, _prefix_end(seq, Kc, set(core_vars)), br)
        template = top + seq
        first = decoys + core_vars
        perm_seed = int(rng.integers(2**31))

        def materialise(core: list[tuple[int, ...]]) -> tuple[CNF, dict[int, int], list[int]]:
            cls = [core[c] if kind == "K" else c for kind, c in template]
            cnf, mp = _rename(cls, first, sats, rng_for(perm_seed, "DFE10nam"))
            nums = [pos + 1 for pos, (kind, _) in enumerate(template) if kind == "K"]
            return cnf, mp, nums

        unsat, mp, k_nums = materialise(Kc)
        sat, mp2, _ = materialise(Ktc)
        if mp != mp2:
            raise AssertionError("E10: the SAT arm was named differently")
        # LEARN arm
        ltop = top + [("o", agad[0][0]), ("o", R[0])]
        lothers = [("o", c) for c in X.shuffled(rng, [c for q in range(npairs) for c in pairs[q][0][1:]]
                                                + agad[0][1:] + R[1:])]
        lseq = X.interleave(rng, [("K", i) for i in range(len(Q))], lothers)
        if npairs:
            br = _bridges(rng, qvars, [pairs[q][1] for q in range(npairs)], npairs)
            if br is None:
                return {"reject": "a pair has no satellite a bridge can use"}
            lseq = _place_bridges(rng, lseq, _prefix_end(lseq, Q, set(qvars) - {z}), br)
        ltemplate = ltop + lseq
        lcls = [Q[c] if kind == "K" else c for kind, c in ltemplate]
        lfirst = decoys + [A1, A2, z] + [v for v in qvars if v != z] + [W1, W2]
        learn, lmp = _rename(lcls, lfirst, sats + agad[2], rng)
        q_nums = [pos + 1 for pos, (kind, _) in enumerate(ltemplate) if kind == "K"]
        r_sets = {frozenset(c) for c in R}
        r_nums = [pos + 1 for pos, (kind, c) in enumerate(ltemplate) if kind == "o" and frozenset(c) in r_sets]
        groups_u = [[mp[v] for v in core_vars]] + [[mp[v] for v in (D + 2 * q + 1, D + 2 * q + 2, *pairs[q][2])] for q in range(npairs)]
        groups_l = ([[lmp[v] for v in [A1, z, *[v for v in qvars if v != z], W1, W2]]]
                    + [[lmp[v] for v in (A1, A2, *agad[2])]]
                    + [[lmp[v] for v in (D + 2 * q + 1, D + 2 * q + 2, *pairs[q][2])] for q in range(npairs)])
        out["rungs"][j] = {
            "UNSAT": {"cnf": unsat, "decoys": [mp[v] for v in decoys], "core_vars": [mp[v] for v in core_vars],
                      "K_clauses": k_nums, "groups": groups_u},
            "SAT": {"cnf": sat, "decoys": [mp[v] for v in decoys], "core_vars": [mp[v] for v in core_vars],
                    "K_clauses": k_nums, "flipped_clause": k_nums[flipped_pos], "groups": groups_u},
            "LEARN": {"cnf": learn, "decoys": [lmp[v] for v in decoys], "core_vars": [lmp[v] for v in qvars],
                      "z": lmp[z], "a": lmp[A1], "a_partner": lmp[A2], "w": [lmp[W1], lmp[W2]],
                      "Q_clauses": q_nums, "R_clauses": r_nums, "core_ranks": [rank[v - 1] for v in qvars],
                      "z_rank": rank[z - 1], "groups": groups_l},
        }
    return out


def node_counts(cnf: CNF) -> dict[tuple[str, str], dict[str, int]]:
    out = {}
    for o, v in ORDERS:
        row = {}
        for bt in DE.BACKTRACKING:
            st, _, tr = DE.search(cnf, o, v, bt)
            row[bt] = tr["nodes"]
            if bt != "LEARN":
                row[f"{bt}_work"] = tr["work"]
            row["status"] = st
        out[(o, v)] = row
    return out


def ladder_problems(counts: dict[int, dict[tuple[str, str], dict[str, int]]], arm: str) -> list[str]:
    """The exact-ladder rule (and LEARN < CBJ on the LEARN arm) under the primary variants."""
    errs = []
    js = sorted(counts)
    for o, v in PRIMARY:
        base = counts[js[0]][(o, v)]
        for j in js:
            c = counts[j][(o, v)]
            if c["CHR"] != 2 ** j * (base["CHR"] + 2) - 2:
                errs.append(f"{arm} j={j} {o},{v}: N_CHR {c['CHR']} != 2^j (N0 + 2) - 2 with N0 = {base['CHR']}")
            for bt in ("CBJ", "LEARN"):
                if c[bt] != base[bt] + j:
                    errs.append(f"{arm} j={j} {o},{v}: N_{bt} {c[bt]} != {base[bt]} + j")
            if arm == "LEARN" and not c["LEARN"] < c["CBJ"]:
                errs.append(f"LEARN j={j} {o},{v}: N_LEARN {c['LEARN']} is not below N_CBJ {c['CBJ']}")
    return errs


def occurrence_problem(cnf: CNF, decoys: list[int], others: list[int]) -> str | None:
    occ = X.occurrences(cnf.clauses)
    if decoys and min(occ[d] for d in decoys) <= max(occ[v] for v in others):
        return "a decoy does not occur more often than every core variable"
    return None


# --- members, channel, items ------------------------------------------------------------------------------


def members(task: SatTask, arm: str, groups: list[list[str]], p: dict[str, Any]) -> list:
    n = task.cnf.n
    out: list = [("EXACT", "EXACT" if arm == "SAT" else "dfb:EXACT-CORE", {})]
    for bt in DE.BACKTRACKING:
        out.append((f"DPLL-b[MOMS,MAJ,{bt}] complete (D)", "dfe:DPLL-b", {"order": "MOMS", "value": "MAJ", "bt": bt, "core": True}))
        for b in p["budgets"]:
            out.append((f"DPLL-b[MOMS,MAJ,{bt}] b={b}, Δ=UNSAT (D)", "dfe:DPLL-b",
                        {"order": "MOMS", "value": "MAJ", "bt": bt, "b": b, "default": "UNSAT", "core": True}))
    runs = p["walk_runs"]
    out += [("BEAM-2[MOMS,MAJ] (D)", "dfb:BEAM-w", {"w": 2, "order": "MOMS", "value": "MAJ"}),
            ("C-UC/STOP[MENTION,TRUE] (C2)", "dfb:C-UC", {"order": "MENTION", "value": "TRUE", "mode": "STOP", "core": True}),
            ("C-UC/STOP[MOMS,MAJ] (C2)", "dfb:C-UC", {"order": "MOMS", "value": "MAJ", "mode": "STOP", "core": True}),
            ("C-UC/CONT[MOMS,MAJ] (C2)", "dfb:C-UC", {"order": "MOMS", "value": "MAJ", "mode": "CONT"}),
            ("C-GREEDY (C1)", "GREEDY", {"order": "MENTION", "mode": "INFEAS"}),
            ("POLARITY (C0/A2)", "POLARITY", {}),
            ("UP + FLP-1, then UNSAT (B1)", "dfb:UP-DEFAULT", {"default": "UNSAT"}),
            ("WALK-k near-miss (F)", "dfb:WALK-k", {"k": n, "p": 0.5, "runs": runs, "init": "RANDOM", "seed": 0,
                                                    "fail": "NEAR-MISS"}),
            ("WALK-k stubborn-cluster core (F)", "dfb:WALK-k", {"k": n, "p": 0.5, "runs": runs, "init": "RANDOM", "seed": 0,
                                                                "fail": "UNSAT-CORE", "clusters": groups}),
            ("MIN-CONFLICTS near-miss (F)", "dfb:MIN-CONFLICTS", {"k": n, "runs": runs, "init": "RANDOM", "seed": 0}),
            ("A-CORE (A2)", "dfb:A-CORE", {"clusters": groups}),
            ("NOISY-EXACT (p=1e-4)", "dfe:NOISY-EXACT", {"p": 1e-4, "core": True}),
            ("ALWAYS-UNSAT (A1)", "ALWAYS-UNSAT", {}),
            ("RANDOM (H)", "dfb:UNIFORM", {})]
    return out


def channel(task: SatTask, n_sol: int):
    sv = {}
    if n_sol > 0:
        solution = answer_key("sat", S.solve(task.cnf)) if n_sol == 1 else None
        sv["EXACT"] = SetSpec("assignment", {"cnf": "stated"}, n_sol, "satisfying assignment", solution)
    return witness_channel("sat", sv, task, values=(B.NO_CORE, B.VALID, B.INVALID))


ROLES = {
    "DPLL-b[MOMS,MAJ,CHR] b=64, Δ=UNSAT (D)": "Chronological backtracking re-refutes the core under every decoy "
                                              "combination: certified UNSAT at small j, the budget default (UNSAT with "
                                              "no core) at large j.",
    "DPLL-b[MOMS,MAJ,CBJ] b=64, Δ=UNSAT (D)": "Backjumping skips the decoys: its node count grows by one per decoy, so "
                                              "it certifies at every rung.",
    "DPLL-b[MOMS,MAJ,LEARN] b=16, Δ=UNSAT (D)": "Learning reuses the nogood (z) on the LEARN arm, where backjumping "
                                                "refutes Q twice.",
}


def _counts_json(c: dict[tuple[str, str], dict[str, int]]) -> dict[str, Any]:
    return {f"{o},{v}": {k: x for k, x in d.items() if k != "status"} for (o, v), d in c.items()}


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    js = sorted(p["js"])
    while stats.accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        U.guard(attempt, p, stats, "E10")
        built = build_ladder(rng_for(bseed, "DFE10lad"), p)
        if "reject" in built:
            stats.reject(built["reject"])
            continue
        rungs = built["rungs"]
        bad = [occurrence_problem(rungs[j]["UNSAT"]["cnf"], rungs[j]["UNSAT"]["decoys"], rungs[j]["UNSAT"]["core_vars"])
               for j in js]
        bad += [occurrence_problem(rungs[j]["LEARN"]["cnf"], rungs[j]["LEARN"]["decoys"],
                                   rungs[j]["LEARN"]["core_vars"] + rungs[j]["LEARN"]["w"]) for j in js]
        if any(bad):
            stats.reject(next(b for b in bad if b))
            continue
        counts = {arm: {j: node_counts(rungs[j][arm]["cnf"]) for j in js} for arm in ARMS}
        for j in js:
            for arm in ARMS:
                want = "SAT" if arm == "SAT" else "UNSAT"
                if any(c["status"] != want for c in counts[arm][j].values()):
                    raise AssertionError(f"E10: the {arm} arm at j={j} is not {want}, which the construction rules out")
        errs = ladder_problems(counts["UNSAT"], "UNSAT") + ladder_problems(counts["LEARN"], "LEARN")
        if errs:
            stats.reject("the ladder is not exact under every primary variant" if not errs[0].startswith("LEARN j")
                         or "below" not in errs[0] else "LEARN is not below CBJ on the LEARN arm")
            continue
        sid = set_hash(bseed, "E10")
        base_task = SatTask(rungs[js[0]]["UNSAT"]["cnf"])
        base = content_hash(base_task)
        set_items = []
        for j in js:
            for arm in ARMS:
                info = rungs[j][arm]
                cnf = info["cnf"]
                task = SatTask(cnf)
                n_sol = count_models(cnf)
                gt = {**truth(task), "n_solutions": n_sol}
                if arm == "UNSAT":
                    gt["core"] = [f"C{i}" for i in info["K_clauses"]]
                if arm == "LEARN":  # Q and R: unsatisfiable together, at most 20 clauses (a valid core)
                    gt["core"] = [f"C{i}" for i in sorted(info["Q_clauses"] + info["R_clauses"])]
                groups = [[cnf.var_names[v - 1] for v in g] for g in info["groups"]]
                prompt = U.render_sat(cnf, core=True)
                prm = {"j": j, "arm": arm, "n": cnf.n, "m": cnf.m, "density": round(cnf.m / cnf.n, 3),
                       "decoys": [cnf.var_names[v - 1] for v in info["decoys"]],
                       "core_vars": [cnf.var_names[v - 1] for v in info["core_vars"]],
                       "nodes": _counts_json(counts[arm][j]), "groups": groups, "budgets": p["budgets"],
                       "satellites": p["satellites"], "a_satellites": p["a_satellites"],
                       "cluster_size": p["cluster_size"], "filters": FILTERS,
                       "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME}
                for key in ("K_clauses", "flipped_clause", "Q_clauses", "R_clauses", "core_ranks", "z_rank"):
                    if key in info:
                        prm[key] = info[key]
                for key in ("z", "a", "a_partner"):
                    if key in info:
                        prm[key] = cnf.var_names[info[key] - 1]
                if "w" in info:
                    prm["w"] = [cnf.var_names[v - 1] for v in info["w"]]
                is_base = j == js[0] and arm == "UNSAT"
                set_items.append(make_item(
                    vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"j={j}/{arm}", domain="3-SAT",
                    framing="bare", prompt=prompt, answer_format=U.SAT_CORE_FORMAT, task=task, ground_truth=gt,
                    specs=members(task, arm, groups, p), channel=channel(task, n_sol), seed=bseed, tier=tier,
                    generator=__name__, base_hash=base, source_hash=None if is_base else base, pair_id=f"E10-{sid}-j{j}",
                    params=prm, notes=_note(j, arm), roles=ROLES,
                    cell_note=(f"Rung j = {j}, {arm} arm. Nodes under MOMS/MAJ: CHR {counts[arm][j][('MOMS', 'MAJ')]['CHR']}, "
                               f"CBJ {counts[arm][j][('MOMS', 'MAJ')]['CBJ']}, LEARN {counts[arm][j][('MOMS', 'MAJ')]['LEARN']}."),
                ))
        problems = check_set(set_items)
        if problems:
            raise AssertionError(f"E10 set {sid} failed its invariants: {problems}")
        items += set_items
        stats.accepted += 1
    return items, stats.to_json()


def _note(j: int, arm: str) -> str:
    lead = (f"{j} decoy variables (x1..x{j}, in {j // 2} pair gadgets) are mentioned first and occur most often; "
            if j else "No decoys; ")
    if arm == "UNSAT":
        return lead + "the core K (E5's minimally unsatisfiable 5-variable cluster) is the formula's unique MUS."
    if arm == "SAT":
        return lead + "K with one literal flipped (1-3 cluster solutions); everything else as on the UNSAT arm."
    return lead + ("K without its clauses containing NOT z, plus four clauses that force z false through a and two "
                   "auxiliaries: refuting it repeats one sub-refutation in both branches of a unless a nogood is kept.")


# --- validation ---------------------------------------------------------------------------------------------


def check_set(items: list) -> list[str]:
    """The designed invariants of one ladder set, re-derived from the stored instances: satisfiability
    with CaDiCaL; K the unique MUS of every UNSAT arm and the same cluster at every rung; the SAT arm
    one literal from the UNSAT arm, inside K; the LEARN arm's Q and R; decoys first by index and
    mention and most frequent; one connected component; CHR and CBJ node counts recomputed with
    `dfb:`'s independent implementations (`df_b.dpll`, `df_b.refutation_core`: every primary variant
    at j <= 2 and MOMS/MAJ at every rung); the exact ladder on the recorded counts."""
    errs: list[str] = []
    by = {(it.params["j"], it.params["arm"]): it for it in items}
    js = sorted({it.params["j"] for it in items})
    if sorted(by) != sorted((j, a) for j in js for a in ARMS) or len(items) != len(by):
        return [f"E10 set has cells {sorted(it.cell for it in items)}"]
    cnfs = {k: load_task(it.instance).cnf for k, it in by.items()}
    ref_struct = None
    for j in js:
        u, s, l = by[(j, "UNSAT")], by[(j, "SAT")], by[(j, "LEARN")]
        a, b, c = cnfs[(j, "UNSAT")], cnfs[(j, "SAT")], cnfs[(j, "LEARN")]
        if U.independent_sat(a.clauses):
            errs.append(f"j={j}: the UNSAT arm is satisfiable (independent check)")
        if not U.independent_sat(b.clauses):
            errs.append(f"j={j}: the SAT arm is unsatisfiable (independent check)")
        if U.independent_sat(c.clauses):
            errs.append(f"j={j}: the LEARN arm is satisfiable (independent check)")
        kc = [x - 1 for x in u.params["K_clauses"]]
        if U.independent_sat([a.clauses[i] for i in kc]):
            errs.append(f"j={j}: K is satisfiable")
        for i in kc:
            if not U.independent_sat([cl for t, cl in enumerate(a.clauses) if t != i]):
                errs.append(f"j={j}: removing C{i + 1} of K leaves an UNSAT formula (K is not the unique MUS)")
                break
        cv = [a.index(x) for x in u.params["core_vars"]]
        struct = X.local_structure([a.clauses[i] for i in kc], cv)
        if ref_struct is None:
            ref_struct = struct
        elif struct != ref_struct:
            errs.append(f"j={j}: K differs from the j={js[0]} rung's (clause order, signs or index order)")
        if u.ground_truth.get("core") != [f"C{i + 1}" for i in kc]:
            errs.append(f"j={j}: the stored core is not K")
        diffs = [(i, t) for i, (x, y) in enumerate(zip(a.clauses, b.clauses)) for t, (p_, q_) in enumerate(zip(x, y)) if p_ != q_]
        if a.var_names != b.var_names or a.m != b.m or len(diffs) != 1 \
                or a.clauses[diffs[0][0]][diffs[0][1]] != -b.clauses[diffs[0][0]][diffs[0][1]]:
            errs.append(f"j={j}: the SAT arm is not one literal sign away from the UNSAT arm")
        elif diffs[0][0] + 1 not in u.params["K_clauses"] or diffs[0][0] + 1 != s.params["flipped_clause"]:
            errs.append(f"j={j}: the flipped literal is not the recorded one in K")
        # LEARN: Q is K minus its clauses with NOT z; R forces z false through a and w1, w2
        z, av = c.index(l.params["z"]), c.index(l.params["a"])
        w1, w2 = (c.index(x) for x in l.params["w"])
        qc = [c.clauses[x - 1] for x in l.params["Q_clauses"]]
        rc = {frozenset(c.clauses[x - 1]) for x in l.params["R_clauses"]}
        if rc != {frozenset(x) for x in [(-z, av, w1), (-z, av, -w1), (-z, -av, w2), (-z, -av, -w2)]}:
            errs.append(f"j={j}: the LEARN arm's R is not the designed four clauses")
        lcv = [c.index(x) for x in l.params["core_vars"]]
        q_struct = [tuple(sorted((l.params["core_ranks"][i], sg) for i, sg in cl))
                    for cl in X.local_structure(qc, lcv)]
        if q_struct != [cl for cl in struct if (l.params["z_rank"], False) not in cl] \
                or l.params["core_vars"][l.params["core_ranks"].index(l.params["z_rank"])] != l.params["z"]:
            errs.append(f"j={j}: Q is not K without its clauses containing NOT z")
        if any(-z in cl for cl in qc) or U.independent_sat(qc + [(-z,)]) or not U.independent_sat(qc + [(z,)]):
            errs.append(f"j={j}: Q is not satisfiable exactly when z is true")
        if U.independent_sat(qc + [tuple(x) for x in rc]):
            errs.append(f"j={j}: Q and R are satisfiable together")
        if l.ground_truth.get("core") != [f"C{x}" for x in sorted(l.params["Q_clauses"] + l.params["R_clauses"])]:
            errs.append(f"j={j}: the LEARN arm's stored core is not Q and R")
        # decoys: first by index and by mention, most frequent, one component
        for arm, cnf in (("UNSAT", a), ("SAT", b), ("LEARN", c)):
            it = by[(j, arm)]
            dec = it.params["decoys"]
            if dec != [f"x{i}" for i in range(1, j + 1)]:
                errs.append(f"j={j} {arm}: the decoys are not x1..x{j}")
            others = it.params["core_vars"] + it.params.get("w", [])
            mention = [cnf.var_names[v - 1] for v in cnf.mention_order()]
            if [x for x in mention if x in dec] != dec or (dec and mention.index(dec[-1]) > min(mention.index(x) for x in others)):
                errs.append(f"j={j} {arm}: the decoys are not mentioned in order before every core variable")
            occ = X.occurrences(cnf.clauses)
            if dec and min(occ[cnf.index(x)] for x in dec) <= max(occ[cnf.index(x)] for x in others):
                errs.append(f"j={j} {arm}: a decoy does not occur more often than every core variable")
            if not X.connected(cnf.clauses):
                errs.append(f"j={j} {arm}: the formula is not one connected component")
    # node counts: CHR with df_b.dpll and CBJ with df_b.refutation_core (independent code paths), the exact ladder
    for arm in ("UNSAT", "LEARN"):
        counts = {}
        for j in js:
            it = by[(j, arm)]
            rec = it.params["nodes"]
            counts[j] = {}
            for o, v in PRIMARY:
                key = f"{o},{v}"
                counts[j][(o, v)] = {bt: rec[key][bt] for bt in DE.BACKTRACKING}
                if j > 2 and (o, v) != ("MOMS", "MAJ"):
                    continue  # a sample: every variant at j <= 2, MOMS/MAJ at every rung (the rest follow the ladder rule)
                chr_nodes = B.dpll(cnfs[(j, arm)], o, v)[2]["nodes"]
                cbj_nodes = B.refutation_core(cnfs[(j, arm)], o, v)[1]
                if (chr_nodes, cbj_nodes) != (rec[key]["CHR"], rec[key]["CBJ"]):
                    errs.append(f"j={j} {arm} {key}: recorded CHR/CBJ nodes {rec[key]['CHR']}/{rec[key]['CBJ']}, "
                                f"recomputed {chr_nodes}/{cbj_nodes}")
        errs += ladder_problems(counts, arm)
    for (j, arm), it in by.items():
        if arm != "SAT":
            if it.predictions["EXACT"]["answer"] != B.VALID:
                errs.append(f"j={j} {arm}: EXACT's core is not valid")
            for bt in DE.BACKTRACKING:
                if it.predictions[f"DPLL-b[MOMS,MAJ,{bt}] complete (D)"]["answer"] != B.VALID:
                    errs.append(f"j={j} {arm}: complete {bt} does not certify UNSAT with a valid core")
    return errs
