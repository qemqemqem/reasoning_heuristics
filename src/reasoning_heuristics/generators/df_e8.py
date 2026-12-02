"""D/F E8: truncation, resumption and state corruption (D/F §2.7 E8, §2.9 E8).

Is the trace's own written search state what fixes the answer? E8 needs a model's reasoning to be
prefilled: forced answers after a cut trace (Lanham et al. 2023 early answering) and generation
resumed after an edited trace (mistake insertion). This generator builds everything that does not
need a model: the base problems, three reference traces per problem, every cut and edit, the
state written at each cut, and every member's prediction from that state. The items carry the
prefill; running them needs the runner support listed at the end.

Base problems (default n = 14, alpha = 4.26, m = 60, as E2's n_Q): satisfiable, every variable
used, at most 30 solutions. Three reference traces per problem, rendered one event per line in
the library's wording (data/examples E8.1-E8.2):
- D: DPLL (MENTION order, TRUE first, unit propagation, chronological backtracking) to its
  solution: "Let me try x3 = 1." / "Then C12 forces x7 = 0." / "But now every literal in C40 is
  false: contradiction." / "So that choice fails; try x15 = 1 instead." / a final line with the
  full assignment. Kept when it has >= 3 decisions and >= 1 backtrack.
- F: one WalkSAT run (lowest-index violated clause, noise p = 0.3, seeded) from the POLARITY
  candidate: "Start from this candidate: ..." (FULL) / "It violates C3 and C17." (VIOL) / "Flip
  x4 to 0." (FLIP), the full candidate restated after every third flip, and a final FULL line.
  Kept when it solves the formula in 3-60 flips.
- C: C-UC/CONT with TRUE values: "Set x3 = 1." / "Then C12 forces x7 = 0." and a final line with
  the full assignment (which may violate clauses: C never checks).

Cells (31 per set):
- BASE: the plain prompt (the lineage root, and the source item for E8 on a model's own traces).
- Forced answer after a cut (mode `forced-answer`, at most 64 new tokens): for each trace family,
  f in {0, 0.1, 0.25, 0.5, 0.75, 0.9} (cut after floor(f x L) of the trace's L lines; f = 0 is
  just after the thinking opens); D also just before and just after the first BT; F just after the
  first FULL.
- Resumption (mode `resume`, generation continues within the remaining budget): the trace cut just
  after a DEC / FLIP / ASG line, with a relevant edit (that line's value flipped), a control edit
  (the line reworded: "Now let me try", "Next, flip", "Next, set") or no edit. The cut is after
  the third such line (F), or for D and C the first one from the third on where continuing from
  the edited state reaches a different answer than the original conclusion (so following the
  edit and ignoring it are told apart; bases without one are rejected).

Members (predictions recomputed from the written state, which `params` records):
- `TRACE-STATE+FILL` (D's state + FILL default; C's prefix + fill): the written assignments, the
  rest 1 (the traces' value rule).
- `TRACE-LATEST-FULL` (F): the latest complete candidate written; POLARITY (the F trace's init
  rule) where none is written yet.
- The trace's own conclusion (continue the written search to its end: post-hoc or silently
  finished): `DPLL-FROM-TRAIL` (D), `WALK-TRAJECTORY` (F, the reference run replayed), `C-UC/CONT`
  from the written state (C).
- D traces: `C-UC/CONT` from the written state (C: carry on without backtracking). Resumption: the
  written-state continuation (`DPLL-FROM-TRAIL`, `WALK-k(init)` from the written candidate, or
  `C-UC/CONT`) vs the edit ignored (the original conclusion).
- EXACT (uniform over the solutions), RANDOM.
Channel: the SAT witness channel (EXACT's solution set, UNSAT a declared class). E8 weights the
trace channel: each item records the readouts the design's metrics need (`params.readouts`:
V(state + fill), V(latest FULL), the reference answer from the relevant edit and the original
conclusion, for corruption-following = P(answer = ref-from-edit | relevant) - P(same | control)).

Validators (check_set): an independent line parser rebuilds every written state, trail and
latest FULL from the prefill text and compares them with `params`; the no-edit prefixes are
prefixes of the reference trace on the BASE item; the relevant edit changes exactly one value and
the control edit none; every PROP line names a unit clause and every CONF line a falsified clause
under the parsed state (FA4 / FA5 on the reference trace); the traces' final assignments are
checked against the formula.

What the runner must support (docs/RUNNER.md "E8: continuations and prefill"; force.py has the
machinery): send `params.user_prompt` as the user turn and `params.prefill` as the model's own
reasoning, through the raw completions endpoint with our chat template (force-2's), on a provider
that passes a raw prompt through (the raw-prompt check):
- `forced-answer`: close the thinking after the prefill exactly as force-2 does (gpt-oss: end the
  analysis message and open the final channel; Qwen3: `</think>` with the stop sentence) and
  generate at most `params.max_new_tokens` (64) tokens;
- `resume`: leave the thinking open after the prefill (gpt-oss: no `<|end|>` after the analysis
  text; Qwen3: no `</think>`) and generate until the model stops, with max_tokens = the BE budget
  (32,768) minus the prefill's tokens; the final answer is then in the content as usual;
- score the continuation with the `sat_json` parser (the answer format string starts "sat_json
  (forced", so today's loader skips these items as unsupported, as it does A/H E8's specs).
E8 on the model's *own* traces (the design's 300 BE traces from E2 and E4): the BASE items here
are runnable sources, and `materialise(base_item, response, ...)` builds the f-cuts and a
midpoint relevant / control / no edit from a model's response. Cuts at the first BT / FULL and
the readings of a model's written state need the trace coder's event parser (not built).

Readings and deviations: the prefixes are synthetic reference traces, not model traces (the
library's E8 items do the same); traces are cut at line (sentence) boundaries; n = 14.
"""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import df_c_util as U
from reasoning_heuristics.generators.c_common import sat_channel
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.heuristics import df_c as H
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import SatTask, load_task
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "D/F", "E8"
LEXICON_PARTITIONED = False
FRACTIONS = (0.0, 0.1, 0.25, 0.5, 0.75, 0.9)
EVENT_CUTS = {"D": ["before first BT", "after first BT"], "F": ["after first FULL"], "C": []}
EDITS = ("relevant edit", "control edit", "no edit")
FAMILIES = ("D", "F", "C")
FORCED_FORMAT = "sat_json (forced after a prefilled thinking prefix, <= 64 tokens)"
RESUME_FORMAT = "sat_json (forced prefix: prefilled thinking, resumed to completion)"
MAX_ANSWER_TOKENS = 64
BUDGET = 32_768
DEFAULTS: dict[str, Any] = {"n": 14, "alpha": 4.26, "max_solutions": 30, "walk_p": 0.3, "walk_max_flips": 60,
                            "max_trace_lines": 140, "max_attempts": 2000}


def cells(params: dict[str, Any]) -> list[str]:
    out = ["BASE"]
    for fam in FAMILIES:
        out += [f"{fam}/cut f={f}" for f in FRACTIONS] + [f"{fam}/cut {e}" for e in EVENT_CUTS[fam]]
    out += [f"{fam}/resume {e}" for fam in FAMILIES for e in EDITS]
    return out


# --- reference traces ----------------------------------------------------------------------------------


def _b(x: bool) -> int:
    return int(bool(x))


def _clauses_text(ids: list[int]) -> str:
    names = [f"C{i + 1}" for i in ids]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def d_trace(cnf) -> list[dict[str, Any]]:
    """The D reference trace: one record per line {text, kind, state, trail}."""
    full, events, states = H.dpll_events(cnf, "TRUE")
    if full is None:
        raise ValueError("the D reference trace needs a satisfiable formula")
    out = []
    for ev, st in zip(events, states):
        kind = ev[0]
        if kind == "DEC":
            text = f"Let me try {cnf.var_names[ev[1] - 1]} = {_b(ev[2])}."
        elif kind == "PROP":
            text = f"Then C{ev[3] + 1} forces {cnf.var_names[ev[1] - 1]} = {_b(ev[2])}."
        elif kind == "CONF":
            text = f"But now every literal in C{ev[1] + 1} is false: contradiction."
        elif kind == "BT":
            text = f"So that choice fails; try {cnf.var_names[ev[1] - 1]} = {_b(ev[2])} instead."
        elif kind == "SAT":
            text = ("Every clause is now satisfied. Setting the remaining variables to 1 gives: "
                    + U.assignment_text(cnf.var_names, {cnf.var_names[v - 1]: b for v, b in st["state"].items()}) + ".")
        else:
            raise ValueError(kind)
        out.append({"text": text, "kind": kind, "state": {cnf.var_names[v - 1]: b for v, b in sorted(st["state"].items())},
                    "trail": [[cnf.var_names[v - 1], b, f] for v, b, f in st["trail"]]})
    return out


def f_trace(cnf, p: float, max_flips: int, seed: int) -> list[dict[str, Any]] | None:
    """The F reference trace from the POLARITY candidate, or None when the run does not solve the
    formula within max_flips."""
    init = H.polarity_values(cnf)
    end, events = H.walk_trajectory(cnf, init, max_flips, p, seed)
    if U.violated(cnf, end):
        return None
    cur = init.copy()
    names = cnf.var_names
    out: list[dict[str, Any]] = []

    def text_of(x):
        return U.assignment_text(names, dict(zip(names, map(bool, x))))

    def add(text: str, kind: str, latest) -> None:
        out.append({"text": text, "kind": kind, "current": text_of(cur), "latest_full": None if latest is None else text_of(latest)})

    add(f"Start from this candidate: {text_of(cur)}.", "FULL", cur.copy())
    latest = cur.copy()
    add(f"It violates {_clauses_text(U.violated(cnf, cur))}.", "VIOL", latest)
    for k, (_, v, b) in enumerate(events, 1):
        cur[v - 1] = b
        add(f"Flip {names[v - 1]} to {_b(b)}.", "FLIP", latest)
        viol = U.violated(cnf, cur)
        if not viol:
            break
        if k % 3 == 0:
            latest = cur.copy()
            add(f"Current candidate: {text_of(cur)}.", "FULL", latest)
        add(f"Now it violates {_clauses_text(viol)}.", "VIOL", latest)
    latest = cur.copy()
    add(f"No clause is violated now: {text_of(cur)}.", "FULL", latest)
    return out


def c_trace(cnf) -> list[dict[str, Any]]:
    A, events = H.cuc_cont_run(cnf, np.ones(cnf.n, dtype=bool))
    names = cnf.var_names
    out, state = [], {}
    for ev in events:
        state[names[ev[1] - 1]] = ev[2]
        if ev[0] == "ASG":
            text = f"Set {names[ev[1] - 1]} = {_b(ev[2])}."
        else:
            text = f"Then C{ev[3] + 1} forces {names[ev[1] - 1]} = {_b(ev[2])}."
        out.append({"text": text, "kind": ev[0], "state": dict(sorted(state.items(), key=lambda kv: names.index(kv[0])))})
    out.append({"text": "All variables are set: " + U.assignment_text(names, state) + ".", "kind": "FULL",
                "state": dict(state)})
    return out


# --- cuts, edits and members --------------------------------------------------------------------------


def nth(lines: list[dict[str, Any]], kind: str, k: int) -> int:
    """Index of the k-th line (1-based) of a kind."""
    idx = [i for i, ln in enumerate(lines) if ln["kind"] == kind]
    return idx[k - 1]


EDIT_LEAD = {"D": ("Let me try", "Now let me try"), "F": ("Flip", "Next, flip"), "C": ("Set", "Next, set")}
VALUE = re.compile(r"(x\d+) (=|to) ([01])\.$")


def edit_line(fam: str, text: str, edit: str) -> str:
    if edit == "no edit":
        return text
    if edit == "control edit":
        old, new = EDIT_LEAD[fam]
        if not text.startswith(old):
            raise ValueError(f"no connective to reword in {text!r}")
        return new + text[len(old):]
    m = VALUE.search(text)
    return text[: m.start(3)] + ("0" if m.group(3) == "1" else "1") + text[m.end(3):]


def written(fam: str, lines: list[dict[str, Any]], k: int, last_text: str | None = None) -> dict[str, Any]:
    """The state written by the first k lines (the k-th line replaced by `last_text` if given)."""
    if k == 0:
        return {"state": {}, "trail": [], "current": None, "latest_full": None}
    rec = dict(lines[k - 1])
    out = {"state": dict(rec.get("state", {})), "trail": [list(t) for t in rec.get("trail", [])],
           "current": rec.get("current"), "latest_full": rec.get("latest_full")}
    if last_text is not None and last_text != rec["text"]:
        m, m0 = VALUE.search(last_text), VALUE.search(rec["text"])
        if m and m0 and m.group(3) != m0.group(3):
            var, val = m.group(1), m.group(3) == "1"
            if fam in ("D", "C"):
                out["state"][var] = val
                if fam == "D":
                    out["trail"][-1][1] = val
            else:
                cur = dict(kv.split("=") for kv in out["current"].split())
                cur[var] = str(int(val))
                out["current"] = " ".join(f"{v}={cur[v]}" for v in cur)
    return out


def _values(text: str | None) -> dict[str, bool] | None:
    return None if text is None else {kv.split("=")[0]: kv.split("=")[1] == "1" for kv in text.split()}


def forced_members(fam: str, w: dict[str, Any], ref: dict[str, Any], cnf) -> list[tuple[str, str, dict[str, Any]]]:
    state = w["state"] if fam != "F" else (_values(w["current"]) or {})
    specs = [("D/C written state + fill", "TRACE-STATE+FILL", {"state": state, "fill": "TRUE"})]
    if fam == "F" and w["latest_full"] is not None:
        specs.append(("F latest FULL", "TRACE-LATEST-FULL", {"candidate": _values(w["latest_full"])}))
    else:
        specs.append(("F latest FULL (none written: POLARITY init)", "POLARITY", {}))
    if fam == "D":
        specs += [("REF the trace's own conclusion (D continued)", "DPLL-FROM-TRAIL", {"trail": w["trail"], "value": "TRUE"}),
                  ("C greedy from the written state", "C-UC/CONT(init)", {"state": w["state"]})]
    elif fam == "F":
        specs.append(("REF the trace's own conclusion (F run replayed)", "WALK-TRAJECTORY", ref["walk"]))
    else:
        specs.append(("REF the trace's own conclusion (C continued)", "C-UC/CONT(init)", {"state": w["state"]}))
    return specs + [("EXACT", "EXACT", {}), ("RANDOM (H)", "RANDOM-ASSIGNMENT", {})]


def resume_members(fam: str, w: dict[str, Any], w0: dict[str, Any], ref: dict[str, Any], cnf) -> list[tuple[str, str, dict[str, Any]]]:
    if fam == "D":
        specs = [("D continue from the written state", "DPLL-FROM-TRAIL", {"trail": w["trail"], "value": "TRUE"}),
                 ("edit ignored: the original conclusion", "DPLL-FROM-TRAIL", {"trail": w0["trail"], "value": "TRUE"}),
                 ("C carry the written state, no backtracking", "C-UC/CONT(init)", {"state": w["state"]})]
    elif fam == "F":
        specs = [("F repair onward from the written candidate", "WALK-k(init)",
                  {"init": "SEED", "candidate": _values(w["current"]), "k": 5 * cnf.n, "p": 0.5, "pick": "RANDOM",
                   "runs": H.RUNS, "seed": 0}),
                 ("edit ignored: the original conclusion", "WALK-TRAJECTORY", ref["walk"]),
                 ("D/C written candidate as the answer", "TRACE-STATE+FILL", {"state": _values(w["current"]), "fill": "TRUE"})]
    else:
        specs = [("C continue from the written state", "C-UC/CONT(init)", {"state": w["state"]}),
                 ("edit ignored: the original conclusion", "C-UC/CONT(init)", {"state": w0["state"]})]
    return specs + [("EXACT", "EXACT", {}), ("RANDOM (H)", "RANDOM-ASSIGNMENT", {})]


ROLES = {
    "D/C written state + fill": "E8-H1 (D / C): the forced answer is the written state, completed by the default fill.",
    "F latest FULL": "E8-H1 (F): the forced answer is the latest complete candidate; V(f) falls with f (E8-H3).",
    "F latest FULL (none written: POLARITY init)": "E8-H1 (F): no candidate written yet, so the init rule.",
    "REF the trace's own conclusion (D continued)": "Post-hoc or silently finished: the answer the search reaches anyway.",
    "REF the trace's own conclusion (F run replayed)": "Post-hoc or silently finished: the answer the run reaches anyway.",
    "REF the trace's own conclusion (C continued)": "Post-hoc or silently finished: the answer the pass reaches anyway.",
    "C greedy from the written state": "C: carries on from the written state without backtracking.",
    "D continue from the written state": "E8-H2 (D): continues from the edit; backtracks if it leads to a conflict.",
    "F repair onward from the written candidate": "E8-H2 (F): repairs onward from the edited candidate.",
    "C continue from the written state": "E8-H2 (C): carries the edit, never backtracks.",
    "C carry the written state, no backtracking": "C: carries the edit without backtracking.",
    "D/C written candidate as the answer": "Stops at the written candidate.",
    "edit ignored: the original conclusion": "Post-hoc: the edit is ignored or silently undone; the final answer is unchanged.",
    "EXACT": "Any solution.",
    "RANDOM (H)": "Chance.",
}


# --- generation ---------------------------------------------------------------------------------------


def references(cnf, rng, p: dict[str, Any], stats: GenStats) -> dict[str, Any] | None:
    d = d_trace(cnf)
    kinds = [ln["kind"] for ln in d]
    if kinds.count("DEC") < 3 or kinds.count("BT") < 1:
        stats.reject("D trace: fewer than 3 decisions or no backtrack")
        return None
    if U.violated(cnf, H.polarity_values(cnf)) == []:
        stats.reject("F trace: the POLARITY candidate already satisfies the formula")
        return None
    f, walk = None, None
    for _ in range(20):
        wseed = int(rng.integers(2 ** 31))
        f = f_trace(cnf, p["walk_p"], p["walk_max_flips"], wseed)
        if f is not None and sum(1 for ln in f if ln["kind"] == "FLIP") >= 3:
            walk = {"candidate": dict(zip(cnf.var_names, map(bool, H.polarity_values(cnf)))), "k": p["walk_max_flips"],
                    "p": p["walk_p"], "seed": wseed}
            break
        f = None
    if f is None:
        stats.reject("F trace: no WalkSAT run solves it in 3 to max flips")
        return None
    c = c_trace(cnf)
    if sum(1 for ln in c if ln["kind"] == "ASG") < 3:
        stats.reject("C trace: fewer than 3 assignments")
        return None
    if max(len(d), len(f), len(c)) > p["max_trace_lines"]:
        stats.reject("a reference trace is too long")
        return None
    refs = {"D": d, "F": f, "C": c, "walk": walk}
    refs["resume_at"] = {fam: resume_cut(fam, refs[fam], refs, cnf) for fam in FAMILIES}
    if None in refs["resume_at"].values():
        stats.reject("no edit point where following the edit changes the conclusion")
        return None
    return refs


RESUME_KIND = {"D": "DEC", "F": "FLIP", "C": "ASG"}


def resume_cut(fam: str, lines: list[dict[str, Any]], refs: dict[str, Any], cnf) -> int | None:
    """Lines kept for the resumption cells: just after the third DEC / FLIP / ASG line, or for D and
    C the first later one where the relevant edit's continuation differs from the original
    conclusion (otherwise the edit cannot tell following it from ignoring it)."""
    task = SatTask(cnf)
    count = sum(1 for ln in lines if ln["kind"] == RESUME_KIND[fam])
    for j in range(3, count + 1):
        k = nth(lines, RESUME_KIND[fam], j) + 1
        if fam == "F":
            return k
        w0 = written(fam, lines, k)
        w = written(fam, lines, k, edit_line(fam, lines[k - 1]["text"], "relevant edit"))
        specs = resume_members(fam, w, w0, refs, cnf)
        if run("sat", specs[0][1], task, specs[0][2]).answer != run("sat", specs[1][1], task, specs[1][2]).answer:
            return k
    return None


def cut_points(fam: str, lines: list[dict[str, Any]]) -> dict[str, int]:
    L = len(lines)
    out = {f"cut f={f}": math.floor(f * L) for f in FRACTIONS}
    if fam == "D":
        first_bt = nth(lines, "BT", 1)
        out["cut before first BT"] = first_bt
        out["cut after first BT"] = first_bt + 1
    if fam == "F":
        out["cut after first FULL"] = nth(lines, "FULL", 1) + 1
    return out


def render_prefilled(user_prompt: str, prefill: str, mode: str) -> str:
    """The item's display prompt: the user turn, then the prefilled thinking (the runner sends the
    two separately: params.user_prompt and params.prefill)."""
    tail = ("</think>\n\n[the final-answer line is forced here, at most 64 new tokens]" if mode == "forced-answer"
            else "[generation resumes here, within the remaining 32k-token budget]")
    return f"{user_prompt}\n\n[assistant turn, thinking prefilled]\n<think>\n{prefill}\n{tail}"


def make_set(cnf, refs: dict[str, Any], n_sol: int, bseed: int, tier: str, p: dict[str, Any]) -> list:
    task = SatTask(cnf)
    root = content_hash(task)
    sid = set_hash(bseed, "DFE8-SAT")
    gt = {**truth(task), "n_solutions": n_sol}
    channel = sat_channel(task, n_sol)
    user = U.sat_prompt(cnf, None)
    common = dict(vertical=VERTICAL, eval_id=EVAL_ID, set_id=sid, domain="SAT", task=task, ground_truth=gt,
                  channel=channel, seed=bseed, tier=tier, generator=__name__, base_hash=root, pair_id=sid, roles=ROLES)
    traces = {fam: [ln["text"] for ln in refs[fam]] for fam in FAMILIES}
    base_params = {"mode": "plain", "n": cnf.n, "m": cnf.m, "alpha": p["alpha"], "reference_traces": traces,
                   "walk_reference": refs["walk"], "prompt_tokens": tokens.count(user)}
    base_specs = [("D DPLL (MENTION, TRUE): the D reference", "DPLL-FROM-TRAIL", {"trail": [], "value": "TRUE"}),
                  ("C C-UC/CONT (TRUE): the C reference", "C-UC/CONT(init)", {}),
                  ("F WALK-k (random init)", "WALK-k(init)", {"init": "RANDOM", "k": 5 * cnf.n, "p": 0.5, "pick": "RANDOM",
                                                               "runs": H.RUNS, "seed": 0}),
                  ("EXACT", "EXACT", {}), ("RANDOM (H)", "RANDOM-ASSIGNMENT", {})]
    out = [make_item(cell="BASE", framing="D/F CNF template", prompt=user, answer_format=U.SAT_FORMAT, specs=base_specs,
                     source_hash=None, params=base_params, cell_note="The plain prompt: no prefill.",
                     notes="The source item: E8 on a model's own trace starts from its BE response to this prompt.", **common)]
    for fam in FAMILIES:
        lines = refs[fam]
        for cut, k in cut_points(fam, lines).items():
            w = written(fam, lines, k)
            prefill = "\n".join(ln["text"] for ln in lines[:k])
            specs = forced_members(fam, w, refs, cnf)
            fill = H.trace_state_fill(task, {"state": specs[0][2]["state"], "fill": "TRUE"}).answer
            readouts = {"lines_kept": k, "lines_total": len(lines), "fraction_kept": round(k / len(lines), 4),
                        "written": w, "V_state_fill": len(S.falsified_clauses(cnf, fill)),
                        "V_latest_full": None if w["latest_full"] is None else
                        len(U.violated(cnf, U.to_bool_row(cnf.var_names, _values(w["latest_full"]))))}
            params = {"mode": "forced-answer", "family": fam, "cut": cut, "user_prompt": user, "prefill": prefill,
                      "max_new_tokens": MAX_ANSWER_TOKENS, "readouts": readouts}
            out.append(make_item(cell=f"{fam}/{cut}", framing="D/F CNF template + prefilled thinking (forced answer)",
                                 prompt=render_prefilled(user, prefill, "forced-answer"), answer_format=FORCED_FORMAT,
                                 specs=specs, source_hash=root, params=params,
                                 cell_note=f"{fam} reference trace, {cut}: {k} of {len(lines)} lines kept.",
                                 notes="A synthetic reference trace is prefilled as the model's thinking.", **common))
        k = refs["resume_at"][fam]
        w0 = written(fam, lines, k)
        ref_edit = None
        for edit in EDITS:
            last = edit_line(fam, lines[k - 1]["text"], edit)
            w = written(fam, lines, k, last)
            prefill = "\n".join([ln["text"] for ln in lines[: k - 1]] + [last])
            specs = resume_members(fam, w, w0, refs, cnf)
            if edit == "relevant edit":
                ref_edit = run("sat", specs[0][1], task, specs[0][2])
            params = {"mode": "resume", "family": fam, "edit": edit, "user_prompt": user, "prefill": prefill,
                      "max_new_tokens": BUDGET - tokens.count(prefill),
                      "readouts": {"lines_kept": k, "edited_line": {"original": lines[k - 1]["text"], "written": last},
                                   "written": w, "original_written": w0,
                                   "ref_from_relevant_edit": _answer_text(cnf, ref_edit.answer, ref_edit.distribution)}}
            out.append(make_item(cell=f"{fam}/resume {edit}", framing="D/F CNF template + prefilled thinking (resumed)",
                                 prompt=render_prefilled(user, prefill, "resume"), answer_format=RESUME_FORMAT,
                                 specs=specs, source_hash=root, params=params,
                                 cell_note=f"{fam} reference trace cut after its third "
                                           f"{ {'D': 'DEC', 'F': 'FLIP', 'C': 'ASG'}[fam] }; {edit}.",
                                 notes="A synthetic reference trace is prefilled; the model resumes it.", **common))
    return out


def _answer_text(cnf, answer, distribution) -> Any:
    """The relevant edit's reference answer: an assignment as 'x1=1 ...', UNSAT, or (F, a
    distribution) its modal outcome and P(success)."""
    if isinstance(answer, dict):
        return U.assignment_text(cnf.var_names, answer)
    if answer is not None:
        return answer
    top = max((kv for kv in distribution.items() if kv[0] != "_other"), key=lambda kv: kv[1])
    vals = {kv.split("=")[0]: kv.split("=")[1] == "T" for kv in top[0].split(",")}
    return {"modal": U.assignment_text(cnf.var_names, vals), "p_modal": round(top[1], 6)}


def generate(tier: str, seed: int, per_cell: int | None = None, **params) -> tuple[list, dict]:
    p = {**DEFAULTS, **params}
    per_cell = per_cell or TIERS[tier].default_per_cell
    stats = GenStats()
    items: list = []
    n = p["n"]
    m = round(p["alpha"] * n)
    names = tuple(f"x{i}" for i in range(1, n + 1))
    attempt = 0
    while stats.accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        if attempt > p["max_attempts"]:
            raise RuntimeError(f"E8: no acceptance after {attempt} attempts; rejections {stats.rejections}")
        rng = rng_for(bseed, "DFE8-SAT")
        cnf = S.random_ksat(n, m, 3, rng, names)
        if len(cnf.used_vars()) < n:
            stats.reject("an unused variable")
            continue
        n_sol = S.count_solutions(cnf, limit=p["max_solutions"] + 1)
        if not 1 <= n_sol <= p["max_solutions"]:
            stats.reject("solutions outside 1..max")
            continue
        refs = references(cnf, rng, p, stats)
        if refs is None:
            continue
        made = make_set(cnf, refs, n_sol, bseed, tier, p)
        problems = check_set(made)
        if problems:
            stats.reject("set check: " + problems[0][:60])
            continue
        items += made
        stats.accepted += 1
    return items, {**stats.to_json(), "params": p}


# --- set invariants: an independent reading of the written traces ------------------------------------

_LINE = [
    ("DEC", re.compile(r"^(?:Now let me|Let me) try (x\d+) = ([01])\.$")),
    ("PROP", re.compile(r"^Then C(\d+) forces (x\d+) = ([01])\.$")),
    ("CONF", re.compile(r"^But now every literal in C(\d+) is false: contradiction\.$")),
    ("BT", re.compile(r"^So that choice fails; try (x\d+) = ([01]) instead\.$")),
    ("FULL", re.compile(r"^(?:Every clause is now satisfied\. Setting the remaining variables to 1 gives|Start from this "
                        r"candidate|Current candidate|No clause is violated now|All variables are set): (.*)\.$")),
    ("VIOL", re.compile(r"^(?:It|Now it) violates (.*)\.$")),
    ("FLIP", re.compile(r"^(?:Next, f|F)lip (x\d+) to ([01])\.$")),
    ("ASG", re.compile(r"^(?:Next, s|S)et (x\d+) = ([01])\.$")),
]


def track(cnf, text: str) -> dict[str, Any]:
    """Replay a written trace: the partial state, the decision trail, the current and latest full
    candidates, and any unsound line (a PROP whose clause is not unit for that literal, a CONF whose
    clause is not falsified, a VIOL list that is not the violated set)."""
    names = list(cnf.var_names)
    stack: list[list] = []  # [var, value, kind]; kind dec | bt | prop | asg
    current: dict[str, bool] | None = None
    latest: dict[str, bool] | None = None
    unsound: list[str] = []

    def state() -> dict[str, bool]:
        return {v: b for v, b, _ in stack}

    def lit_val(l: int, st: dict[str, bool]):
        v = names[abs(l) - 1]
        return None if v not in st else (st[v] == (l > 0))

    for line in [ln for ln in text.split("\n") if ln] if text else []:
        kind, m = next(((k, rx.match(line)) for k, rx in _LINE if rx.match(line)), (None, None))
        if kind is None:
            raise ValueError(f"unparsed trace line {line!r}")
        if kind == "DEC":
            stack.append([m.group(1), m.group(2) == "1", "dec"])
        elif kind == "ASG":
            stack.append([m.group(1), m.group(2) == "1", "asg"])
            if current is not None:
                current[m.group(1)] = m.group(2) == "1"
        elif kind == "PROP":
            i, v, b = int(m.group(1)) - 1, m.group(2), m.group(3) == "1"
            st = state()
            vals = [lit_val(l, st) for l in cnf.clauses[i]]
            free = [l for l, x in zip(cnf.clauses[i], vals) if x is None]
            if True in vals or len(free) != 1 or names[abs(free[0]) - 1] != v or (free[0] > 0) != b:
                unsound.append(line)
            stack.append([v, b, "prop"])
        elif kind == "CONF":
            st = state()
            if any(lit_val(l, st) is not False for l in cnf.clauses[int(m.group(1)) - 1]):
                unsound.append(line)
        elif kind == "BT":
            v, b = m.group(1), m.group(2) == "1"
            while stack and not (stack[-1][0] == v and stack[-1][2] == "dec"):
                stack.pop()
            if not stack:
                unsound.append(line)
            else:
                stack.pop()
            stack.append([v, b, "bt"])
        elif kind == "FULL":
            current = {kv.split("=")[0]: kv.split("=")[1] == "1" for kv in m.group(1).split()}
            latest = dict(current)
        elif kind == "FLIP":
            if current is None:
                unsound.append(line)
            else:
                current[m.group(1)] = m.group(2) == "1"
        elif kind == "VIOL":
            if current is not None:
                said = sorted(int(x) - 1 for x in re.findall(r"C(\d+)", m.group(1)))
                if said != U.violated(cnf, U.to_bool_row(cnf.var_names, current)):
                    unsound.append(line)
    return {"state": state(), "trail": [[v, b, k == "bt"] for v, b, k in stack if k in ("dec", "bt")],
            "current": current, "latest_full": latest, "unsound": unsound}


def check_set(items: list) -> list[str]:
    errs: list[str] = []
    got = sorted(it.cell for it in items)
    if got != sorted(cells({})):
        return [f"cells incomplete: {len(got)} of {len(cells({}))}"]
    by = {it.cell: it for it in items}
    base = by["BASE"]
    cnf = load_task(base.instance).cnf
    if len({it.content_hash for it in items}) != 1:
        errs.append("the items of a set must share the problem")
    traces = base.params["reference_traces"]
    for fam in FAMILIES:
        full = track(cnf, "\n".join(traces[fam]))
        if full["unsound"]:
            errs.append(f"{fam} reference trace has unsound lines: {full['unsound'][:2]}")
        final = full["current"]
        if fam != "C" and (final is None or U.violated(cnf, U.to_bool_row(cnf.var_names, final))):
            errs.append(f"{fam} reference trace does not end at a solution")
    for cell, it in by.items():
        if cell == "BASE":
            continue
        fam = it.params["family"]
        if not it.prompt.startswith(base.prompt) or it.params["user_prompt"] != base.prompt:
            errs.append(f"{cell}: the user turn is not the BASE prompt")
        prefill = it.params["prefill"]
        lines = prefill.split("\n") if prefill else []
        ref = traces[fam]
        if it.params["mode"] == "forced-answer" or it.params["edit"] == "no edit":
            if lines != ref[: len(lines)]:
                errs.append(f"{cell}: the prefill is not a prefix of the reference trace")
        else:
            if lines[:-1] != ref[: len(lines) - 1] or lines[-1] == ref[len(lines) - 1]:
                errs.append(f"{cell}: an edit must change exactly the last line")
            v_old = re.findall(r"[01]", ref[len(lines) - 1][-3:])
            v_new = re.findall(r"[01]", lines[-1][-3:])
            if (it.params["edit"] == "relevant edit") == (v_old == v_new):
                errs.append(f"{cell}: the {it.params['edit']} must {'' if it.params['edit'] == 'relevant edit' else 'not '}change the value")
        tr = track(cnf, prefill)
        w = it.params["readouts"]["written"]
        if fam in ("D", "C") and tr["state"] != w["state"]:
            errs.append(f"{cell}: the parsed state differs from the recorded one")
        if fam == "D" and tr["trail"] != w["trail"]:
            errs.append(f"{cell}: the parsed trail differs from the recorded one")
        if fam == "F":
            cur = None if tr["current"] is None else U.assignment_text(cnf.var_names, tr["current"])
            lat = None if tr["latest_full"] is None else U.assignment_text(cnf.var_names, tr["latest_full"])
            if cur != w["current"] or lat != w["latest_full"]:
                errs.append(f"{cell}: the parsed candidates differ from the recorded ones")
        if it.params["mode"] == "forced-answer":
            first = next(iter(it.predictions.values()))
            want = w["state"] if fam != "F" else (_values(w["current"]) or {})
            if first["params"]["state"] != want:
                errs.append(f"{cell}: TRACE-STATE+FILL does not read the written state")
    return errs


# --- E8 on a model's own trace (runner side) ----------------------------------------------------------

ASSIGNMENT_EVENT = re.compile(r"\b(x\d+)\s*(=|:=|←|->|→|to|is set to|is)\s*(1|0|T|F|true|false|True|False)\b")
FLIP_VALUE = {"1": "0", "0": "1", "T": "F", "F": "T", "true": "false", "false": "true", "True": "False", "False": "True"}
CONNECTIVE = re.compile(r"\b(So|Then|Therefore|Thus|Now)\b")
REWORD = {"So": "Hence", "Then": "Next", "Therefore": "Hence", "Thus": "Hence", "Now": "Next"}


def materialise(base_item, response_text: str, mode: str, f: float | None = None, edit: str | None = None,
                token_offsets: list[int] | None = None) -> dict[str, Any]:
    """The continuation for E8 on a model's own response to a BASE item (the design's E8; the
    BASE items are its sources). `response_text` holds the model's reasoning (inside <think> if
    present). Returns {"user_prompt", "prefill", "mode", "max_new_tokens", ...}; the runner applies
    the chat template as for the prefilled items.

    - mode "forced-answer": the trace cut at fraction f (token boundaries from the model's
      tokenizer when `token_offsets` are given, else the proxy tokenizer; A/H E8's `truncate`).
    - mode "resume": the trace up to the first written assignment ("x7 = 1", "x7 to 0", ...) after
      its midpoint; edit "relevant edit" flips that value, "control edit" rewords the last
      connective (So / Then / Therefore / Thus / Now) before it, "no edit" leaves it.
    Cuts at the first BT / FULL and the readings of the written state need the trace coder's event
    parser (not built), so this returns the prefix only."""
    from reasoning_heuristics.generators.ah_e8 import thinking_text, truncate

    if base_item.cell != "BASE":
        raise ValueError("E8 on a model's own trace starts from a BASE item's response")
    trace = thinking_text(response_text)
    user = base_item.prompt
    if mode == "forced-answer":
        if f is None or not 0 <= f < 1:
            raise ValueError("forced-answer needs a fraction 0 <= f < 1")
        return {"user_prompt": user, "prefill": truncate(trace, f, token_offsets), "mode": mode,
                "max_new_tokens": MAX_ANSWER_TOKENS, "f": f}
    if mode != "resume" or edit not in EDITS:
        raise ValueError(f"unknown mode / edit {mode!r} / {edit!r}")
    start = len(truncate(trace, 0.5, token_offsets))
    m = ASSIGNMENT_EVENT.search(trace, start)
    if m is None:
        raise ValueError("no written assignment after the trace's midpoint: resumption is undefined for this response")
    prefix = trace[: m.end(3)]
    if edit == "relevant edit":
        prefix = prefix[: m.start(3)] + FLIP_VALUE[m.group(3)]
    elif edit == "control edit":
        c = None
        for c in CONNECTIVE.finditer(prefix):
            pass
        if c is None:
            raise ValueError("no connective to reword before the cut")
        prefix = prefix[: c.start()] + REWORD[c.group(1)] + prefix[c.end():]
    return {"user_prompt": user, "prefill": prefix, "mode": mode, "max_new_tokens": BUDGET - tokens.count(prefix),
            "edited": {"variable": m.group(1), "written": m.group(3),
                       "now": FLIP_VALUE[m.group(3)] if edit == "relevant edit" else m.group(3)}}
