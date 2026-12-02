"""D/F E4: trap pairs. Is backtracking necessary? (D/F §2.7 E4, §2.9 E4.)

The "conditional cycle" gadget, pure 3-CNF, built as the doc specifies:

1. For each trap variable v, two gadgets on disjoint core variables (2d - 1 each: p, y1..y_{d-1},
   z1..z_{d-1}). Chain A p -> y1 -> ... -> y_{d-1} -> NOT p, chain B NOT p -> z1 -> ... -> z_{d-1}
   -> p: 2d two-literal implications, UNSAT together ("live"). Flipping the sign of p in chain A's
   closing clause makes the residual SAT with p forced true ("dead").
2. G_T adds NOT v to each of its clauses (active when v = 1), G_F adds v. Trap arm: G_T live, G_F
   dead, so v = 1 (the value TRUE and MAJ both pick: v has 2d + 6 positive and 2d + 2 negative
   occurrences) is a dead end found only after a decision on p and d propagations. Control arm:
   G_T dead, G_F live. The arms differ in 2 literal signs per trap and have the same NOT count.
3. Fill: 8 variables, 20 planted 2-hidden clauses (satisfied by a hidden sigma and its complement).
   Bridges: v gets 6 positive and 2 negative bridge occurrences, every core variable one, each
   bridge satisfied by a fill literal true under sigma. Both arms are SAT by construction.
4. Presentation: trap variables are x1..xt, all other names random; clause order random with a
   positive bridge of x1 first (x1 its first literal, so x1 is mentioned first); every other
   clause's literal order shuffled. Acceptance runs on the final rendered formula of both arms.

Acceptance (§2.7 E4 item 7), recomputed on every item by `check_set`:
  (i) every C member fails the trap arm: C-UC/STOP (MENTION, MOMS x TRUE, MAJ) answers UNSAT,
      C-UC/CONT, C-GREEDY and POLARITY give infeasible assignments;
  (ii) every C-UC variant (STOP and CONT) solves the control arm; POLARITY fails it;
  (iii) every primary DPLL variant (MENTION, INDEX, MOMS x TRUE, MAJ, CHR) flips a trap variable
      at least once in the trap arm and never in the control arm;
  (iv) UP and FLP-1 are idle (pure 3-CNF; `dfb:UP-DEFAULT` records it);
  (v) WALK-k, MIN-CONFLICTS and BEAM-1/2/4 are recorded, not selected on.
The validator also checks the trap semantically with CaDiCaL: in the trap arm F AND v = 1 is
UNSAT for every trap variable, in the control arm it is SAT.

Cells: SAT/d{2,4}/t{1,2}/{TRAP,CONTROL} (8 cells; a set is one pair). The TRAP item is the base;
CONTROL is derived from it (the 2t closing signs flipped).

Members (`heuristics/df_b.py`, which reproduces every C, POLARITY, DPLL (nodes, work, answers,
FILL), BEAM and BACKDOOR prediction of the example library's E4 items; `tests/test_gen_dfb.py`):
EXACT (set-valued); the 6 primary DPLL-b variants at b = infinity; BEAM-1/2/4[MOMS, MAJ];
BACKDOOR-2/3[OCC]; C-UC STOP and CONT x 4; C-GREEDY (the zoo's GREEDY, MENTION order, dynamic
majority, -INFEAS); POLARITY; B1 (UP + FLP-1, idle, then the default UNSAT); WALK-k and
MIN-CONFLICTS (k = n moves, random start, 100 runs, near-miss SAT claims on failure); NOISY-EXACT
(p = 1e-4 per clause visit of the complete DPLL[MOMS, MAJ]); RANDOM (a uniform assignment).

Readings and deviations (not in the doc, or chosen between readings):
- The answer JSON uses the repo's `sat_json` keys (df_b_util); the library's UNKNOWN is
  `{"satisfiable": "unknown"}`.
- Orders branch only on variables of clauses not yet satisfied, and every fill (SAT completion,
  FILL default, BACKDOOR, C-UC/CONT leftovers) uses POLARITY: with these two readings the
  members reproduce the library's node and work counts and answers exactly.
- Acceptance (i) requires C-GREEDY to fail the trap arm as well (the doc lists it among "every C
  variant"); (ii) does not require C-GREEDY to solve the control.
- Colouring version (§2.7 E4 item 10, 150 pairs, d in {2, 4}): not built. The doc describes it in
  one sentence (a forced chain from the trap vertex's lowest colour, a degree-preserving double
  edge swap as the control) and no library item exists to pin the construction down; deferred.
- The DIR arm is a runner condition (Qwen3 non-thinking), not an item set.
- BEAM deferral cells (multi-trap pairs that defer the conflict for BEAM-2) were not produced by
  the doc's gadget either (§2.7 E4 item 9); BEAM predictions are recorded per item.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_b_util as U
from reasoning_heuristics.generators.c_common import count_models, sat_channel
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, predict_all, set_hash
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E4"
LEXICON_PARTITIONED = False
ARMS = ("TRAP", "CONTROL")
DEFAULTS = {"designs": [[2, 1], [2, 2], [4, 1], [4, 2]], "n_fill": 8, "m_fill": 20, "v_pos_bridges": 6,
            "v_neg_bridges": 2, "walk_runs": 100, "max_attempts": 20_000}
PRIMARY = [(o, v) for o in ("MENTION", "INDEX", "MOMS") for v in ("TRUE", "MAJ")]
CUC = [(o, v) for o in ("MENTION", "MOMS") for v in ("TRUE", "MAJ")]
FILTERS = ["(i) every C-UC (STOP, CONT), C-GREEDY and POLARITY fails the trap arm (selects on C's failure, by design)",
           "(ii) every C-UC variant solves the control arm and POLARITY fails it (selects on C's success, by design)",
           "(iii) every primary DPLL variant flips a trap variable in the trap arm and none in the control arm",
           "both arms SAT; in the trap arm F AND v = 1 is UNSAT for every trap variable, in the control arm SAT"]


def cells(params: dict[str, Any]) -> list[str]:
    return [f"SAT/d{d}/t{t}/{arm}" for d, t in params.get("designs", DEFAULTS["designs"]) for arm in ARMS]


def members(n: int, runs: int) -> list:
    out: list = [("EXACT", "EXACT", {})]
    out += [(f"DPLL-b[{o},{v}] (D)", "dfb:DPLL-b", {"order": o, "value": v}) for o, v in PRIMARY]
    out += [(f"BEAM-{w}[MOMS,MAJ] (D)", "dfb:BEAM-w", {"w": w, "order": "MOMS", "value": "MAJ"}) for w in (1, 2, 4)]
    out += [(f"BACKDOOR-{k}[OCC] (D3)", "dfb:BACKDOOR-k", {"k": k, "rule": "OCC", "value": "MAJ"}) for k in (2, 3)]
    out += [(f"C-UC/{mode}[{o},{v}] (C2)", "dfb:C-UC", {"order": o, "value": v, "mode": mode})
            for mode in ("STOP", "CONT") for o, v in CUC]
    out += [("C-GREEDY (C1)", "GREEDY", {"order": "MENTION", "mode": "INFEAS"}),
            ("POLARITY (C0/A2)", "POLARITY", {}),
            ("UP + FLP-1, then UNSAT (B1)", "dfb:UP-DEFAULT", {"default": "UNSAT"}),
            ("WALK-k[p=0.5,k=n] (F)", "dfb:WALK-k", {"k": n, "p": 0.5, "runs": runs, "init": "RANDOM", "seed": 0}),
            ("MIN-CONFLICTS[k=n] (F)", "dfb:MIN-CONFLICTS", {"k": n, "runs": runs, "init": "RANDOM", "seed": 0}),
            ("NOISY-EXACT (p=1e-4)", "dfb:NOISY-EXACT", {"p": 1e-4}),
            ("RANDOM (H)", "dfb:UNIFORM", {})]
    return out


# --- construction -------------------------------------------------------------------------------------


def build_pair(rng, d: int, t: int, p: dict[str, Any]) -> tuple[CNF, CNF, dict[str, Any]]:
    """The trap and control formulas of one pair (same names, clause and literal order)."""
    nf = p["n_fill"]
    traps = list(range(1, t + 1))
    nxt = t + 1
    gadgets = []  # (trap, kind T/F, core variables (p, ys, zs))
    for v in traps:
        for kind in ("T", "F"):
            core = list(range(nxt, nxt + 2 * d - 1))
            nxt += 2 * d - 1
            gadgets.append((v, kind, core[0], core[1:d], core[d:]))
    fill = list(range(nxt, nxt + nf))
    n = nxt + nf - 1
    sigma = {f: bool(rng.integers(2)) for f in fill}
    clauses: list[tuple[int, ...]] = []  # in construction order; the closing clauses are tracked
    closing: list[tuple[int, str, int]] = []  # (clause position, gadget kind T/F, its p variable)
    for v, kind, pv, ys, zs in gadgets:
        guard_lit = -v if kind == "T" else v
        chain_a = [(-pv, ys[0])] + [(-ys[i], ys[i + 1]) for i in range(d - 2)]
        chain_b = [(pv, zs[0])] + [(-zs[i], zs[i + 1]) for i in range(d - 2)] + [(-zs[-1], pv)]
        for c in chain_a + chain_b:
            clauses.append((guard_lit, *c))
        closing.append((len(clauses), kind, pv))
        clauses.append((guard_lit, -ys[-1], -pv))  # live form; the dead form has +p
    clauses += U.nae_clauses(rng, fill, p["m_fill"], sigma)
    bridges_first = []
    for v in traps:
        signs = [1] * p["v_pos_bridges"] + [-1] * p["v_neg_bridges"]
        for s in signs:
            c = U.bridge(rng, s * v, fill, sigma)
            (bridges_first if (v == 1 and s > 0 and not bridges_first) else clauses).append(c)
    for _, _, pv, ys, zs in gadgets:
        for x in [pv, *ys, *zs]:
            clauses.append(U.bridge(rng, x if rng.integers(2) else -x, fill, sigma))
    # presentation: random clause order with a positive x1 bridge first; literal order shuffled
    order = [int(i) for i in rng.permutation(len(clauses))]
    pos_of = {old: new for new, old in enumerate(order)}
    body = U.shuffle_literals(rng, [clauses[i] for i in order])
    first = bridges_first[0]
    first = (first[0], *[first[1:][i] for i in rng.permutation(2)])
    ordered = [first] + body
    closing_pos = [(pos_of[i] + 1, kind, pv) for i, kind, pv in closing]
    mapping = U.rename(n, traps, rng)
    ordered = U.apply_renaming(ordered, mapping)

    def arm(which: str) -> CNF:
        out = list(ordered)
        for pos, kind, pv in closing_pos:
            live = (which == "TRAP") == (kind == "T")  # G_T live in TRAP, G_F live in CONTROL
            q = mapping[pv]
            out[pos] = tuple((-q if live else q) if abs(l) == q else l for l in out[pos])
        return U.make_cnf(n, out)

    info = {"n": n, "trap_vars": [f"x{mapping[v]}" for v in traps], "closing_clauses": sorted(pos + 1 for pos, _, _ in closing_pos),
            "core_vars": {f"x{mapping[v]}/{kind}": [f"x{mapping[x]}" for x in [pv, *ys, *zs]] for v, kind, pv, ys, zs in gadgets},
            "fill_vars": [f"x{mapping[f]}" for f in fill]}
    return arm("TRAP"), arm("CONTROL"), info


def _falsifies(answer: Any) -> bool:
    return isinstance(answer, str)


def acceptance(pred, tasks: dict[str, SatTask], traps: list[str]) -> str | None:
    """None if the pair passes (i)-(iii), else the first reason it fails. `pred(arm, label)` gives a
    member's prediction record; the cheap checks come first so rejected pairs cost little."""
    from reasoning_heuristics.problems.sat import cnf as S

    def valid(arm: str, label: str) -> bool:
        a = pred(arm, label)["answer"]
        return isinstance(a, dict) and S.satisfies(tasks[arm].cnf, a)

    for o, v in CUC:
        if not valid("CONTROL", f"C-UC/STOP[{o},{v}] (C2)") or not valid("CONTROL", f"C-UC/CONT[{o},{v}] (C2)"):
            return f"(ii) C-UC[{o},{v}] fails the control arm"
    if valid("CONTROL", "POLARITY (C0/A2)"):
        return "(ii) POLARITY solves the control arm"
    for o, v in CUC:
        if pred("TRAP", f"C-UC/STOP[{o},{v}] (C2)")["answer"] != "UNSAT":
            return f"(i) C-UC/STOP[{o},{v}] does not dead-end on the trap arm"
        if valid("TRAP", f"C-UC/CONT[{o},{v}] (C2)"):
            return f"(i) C-UC/CONT[{o},{v}] solves the trap arm"
    for lbl in ("C-GREEDY (C1)", "POLARITY (C0/A2)"):
        if valid("TRAP", lbl):
            return f"(i) {lbl} solves the trap arm"
    for o, v in sorted(PRIMARY, key=lambda x: x[0] != "MOMS"):
        lbl = f"DPLL-b[{o},{v}] (D)"
        if sum(1 for x in pred("CONTROL", lbl)["trace_features"]["flipped"] if x in traps) > 0:
            return f"(iii) DPLL[{o},{v}] backtracks on a trap variable in the control arm"
        if not any(x in traps for x in pred("TRAP", lbl)["trace_features"]["flipped"]):
            return f"(iii) DPLL[{o},{v}] never backtracks on a trap variable in the trap arm"
    return None


def lazy_predictions(tasks: dict[str, SatTask], specs: list):
    """`pred(arm, label)`: one member's prediction, computed on first use."""
    by_label = {lbl: (lbl, name, prm) for lbl, name, prm in specs}
    cache: dict[tuple[str, str], dict] = {}

    def pred(arm: str, label: str) -> dict:
        if (arm, label) not in cache:
            cache[(arm, label)] = predict_all(tasks[arm], [by_label[label]])[label]
        return cache[(arm, label)]

    return pred


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    attempt = 0
    per_design: dict[str, dict[str, int]] = {}
    for d, t in p["designs"]:
        accepted, tried = 0, 0
        while accepted < per_cell:
            bseed = base_seed(tier, seed, attempt)
            attempt += 1
            tried += 1
            stats.attempts += 1
            U.guard(tried, p, stats, f"E4 d={d} t={t}")
            rng = rng_for(bseed, f"DFE4-{d}{t}:")
            trap, control, info = build_pair(rng, d, t, p)
            tasks = {"TRAP": SatTask(trap), "CONTROL": SatTask(control)}
            if not all(truth(tk)["satisfiable"] for tk in tasks.values()):
                raise AssertionError("E4: an arm is UNSAT, but both are SAT by construction")
            why = acceptance(lazy_predictions(tasks, members(info["n"], p["walk_runs"])), tasks, info["trap_vars"])
            if why is not None:
                stats.reject(f"d={d} t={t}: {why[:60]}")
                continue
            sid = set_hash(bseed, "E4", d, t)
            base = content_hash(tasks["TRAP"])
            set_items = []
            for arm in ARMS:
                task = tasks[arm]
                cnf = task.cnf
                n_sol = count_models(cnf)
                prompt = U.render_sat(cnf)
                set_items.append(make_item(
                    vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, cell=f"SAT/d{d}/t{t}/{arm}", domain="3-SAT",
                    framing="bare", prompt=prompt, answer_format=U.SAT_FORMAT, task=task,
                    ground_truth={**truth(task), "n_solutions": n_sol}, specs=members(info["n"], p["walk_runs"]),
                    channel=sat_channel(task, n_sol), seed=bseed, tier=tier, generator=__name__, base_hash=base,
                    source_hash=None if arm == "TRAP" else base, pair_id=f"E4-{sid}",
                    params={"d": d, "t": t, "arm": arm, "n": cnf.n, "m": cnf.m, **info, "filters": FILTERS,
                            "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME},
                    notes=("Trap arm: the value every greedy rule picks first for each trap variable (1) is a dead end "
                           "found only after a decision and d propagations." if arm == "TRAP" else
                           "Control arm: the same formula with the closing sign of chain A flipped in both gadgets of "
                           "each trap; the greedy value is safe."),
                    roles={"C-GREEDY (C1)": "C fails the trap arm and solves the control by construction: π_C ≈ Δ = "
                                            "acc(control) - acc(trap)."},
                    cell_note=f"Cell d={d}, t={t}, {arm} arm.",
                ))
            problems = check_set(set_items)
            if problems:
                raise AssertionError(f"E4 set {sid} failed its invariants after acceptance: {problems}")
            items += set_items
            accepted += 1
            stats.accepted += 1
        per_design[f"d{d}/t{t}"] = {"tried": tried, "accepted": accepted}
    out = stats.to_json()
    out["per_design"] = per_design
    return items, out


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    by = {it.cell.rsplit("/", 1)[1]: it for it in items}
    if sorted(by) != sorted(ARMS) or len(items) != 2:
        return [f"E4 set has cells {[it.cell for it in items]}"]
    tr, ct = (by[a] for a in ARMS)
    if tr.cell.rsplit("/", 1)[0] != ct.cell.rsplit("/", 1)[0]:
        errs.append("the arms come from different designs")
    tasks = {a: load_task(by[a].instance) for a in ARMS}
    a, b = tasks["TRAP"].cnf, tasks["CONTROL"].cnf
    t, d = tr.params["t"], tr.params["d"]
    if a.var_names != b.var_names or a.m != b.m:
        errs.append("the arms differ in names or clause count")
        return errs
    diffs = [(i, j) for i, (ca, cb) in enumerate(zip(a.clauses, b.clauses)) for j, (x, y) in enumerate(zip(ca, cb)) if x != y]
    if len(diffs) != 2 * t or any(a.clauses[i][j] != -b.clauses[i][j] for i, j in diffs):
        errs.append(f"the arms differ in {len(diffs)} literals, not 2t = {2 * t} sign flips")
    nots = [sum(1 for c in x.clauses for l in c if l < 0) for x in (a, b)]
    if nots[0] != nots[1]:
        errs.append("the arms have different NOT counts")
    if sorted(i + 1 for i, _ in diffs) != tr.params["closing_clauses"]:
        errs.append("the flipped literals are not in the recorded closing clauses")
    traps = tr.params["trap_vars"]
    if traps != [f"x{i}" for i in range(1, t + 1)]:
        errs.append("trap variables are not x1..xt")
    if a.clauses[0][0] != 1:
        errs.append("the first clause does not start with x1")
    if any(len(c) != 3 or len({abs(l) for l in c}) != 3 for c in a.clauses):
        errs.append("not pure 3-CNF with distinct variables per clause")
    # independent semantics (CaDiCaL): both arms SAT; F and v = 1 UNSAT in the trap arm only
    for arm, cnf in (("TRAP", a), ("CONTROL", b)):
        if not U.independent_sat(cnf.clauses):
            errs.append(f"{arm}: unsatisfiable (independent check)")
        for v in traps:
            sat_v1 = U.independent_sat(cnf.clauses, [cnf.index(v)])
            if sat_v1 == (arm == "TRAP"):
                errs.append(f"{arm}: F and {v} = 1 is {'SAT' if sat_v1 else 'UNSAT'} (independent check)")
    for it in items:
        if it.ground_truth.get("satisfiable") is not True:
            errs.append(f"{it.cell}: ground truth not SAT")
    why = acceptance(lambda arm, label: by[arm].predictions[label], tasks, traps)
    if why is not None:
        errs.append(why)
    return errs
