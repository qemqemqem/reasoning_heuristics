"""Members added for C E4 (item-level co-failure on 3-SAT): witness-channel forms of members the
zoo defines at the decision level, and UC-DET's -INFEAS convention.

- `UC-DET-INFEAS` (C2): C §1.3's UC-DET loop (a unit clause first in π_C, else the first free
  variable in π_L set T), run with C §1.2's -INFEAS convention: a falsified clause does not stop
  it, it completes the assignment. Unit clauses are looked for among the open clauses only. With
  no falsified clause along the way it equals UC-DET (the zoo's `UC`, which is -ABORT).
- `WALK-WITNESS` (F): the zoo's `WALK` (WalkSAT/SKC, same parameters and seeded runs) on a
  witness channel. A successful run ends in a satisfying assignment, so its success mass is
  "_exact" (spread over the solutions like EXACT); a failed run answers the default UNSAT. The
  zoo's WALK puts the success mass on the bare decision "SAT", which a witness channel scores as
  an unlisted invalid answer.
- `NOISY-EXACT-WITNESS` (nuisance): the exact witness survives L = m clause reads with
  probability (1 - p)^L, else the answer is other: the colouring NOISY-EXACT's slip model on SAT
  witnesses (the zoo's SAT NOISY-EXACT flips a decision, which a witness channel cannot read).
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics.heuristics.base import Prediction, member, run
from reasoning_heuristics.heuristics.sat import _finish, _start, clause_state, effective_cnf, resolve_var_order
from reasoning_heuristics.heuristics.tasks import SatTask
from reasoning_heuristics.problems.sat import cnf as S

D = "sat"


@member("UC-DET-INFEAS", "C2", D, "next commitment comes from a unit clause given the state ('forced'); else the first free "
                                  "variable set true; a falsified clause is noted and the pass continues to a full assignment")
def uc_det_infeas(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    values = _start(task, cnf)
    listing = resolve_var_order(task, cnf, {"order": "MENTION"})
    trace: dict[str, Any] = {"commit_order": [], "forced": [], "revisions": 0}
    while len(values) < cnf.n:
        states = [clause_state(c, values) for c in cnf.clauses]
        dead = [i for i, (s, _) in enumerate(states) if s == "falsified"]
        if dead and "dead_end" not in trace:
            trace["dead_end"] = f"C{dead[0] + 1}"
        unit = next(((i, lits) for i, (s, lits) in enumerate(states) if s == "open" and len(lits) == 1), None)
        if unit is not None:
            lit = unit[1][0]
            values[abs(lit)] = lit > 0
            trace["forced"].append(f"C{unit[0] + 1}")
            trace["commit_order"].append(cnf.var_names[abs(lit) - 1])
        else:
            v = next(v for v in listing if v not in values)
            values[v] = True
            trace["commit_order"].append(cnf.var_names[v - 1])
    if "dead_end" not in trace:
        dead = S.falsified_clauses(cnf, S.to_assignment(cnf, values))
        if dead:
            trace["dead_end"] = f"C{dead[0] + 1}"
    return _finish(cnf, values, trace)


@member("WALK-WITNESS", "F", D, "a full candidate, then repeated local flips of variables in violated clauses; never certifies "
                                 "UNSAT", deterministic=False)
def walk_witness(task: SatTask, params: dict[str, Any]) -> Prediction:
    inner = run(D, "WALK", task, params)
    rate = inner.trace_features["success_rate"]
    dist = {k: v for k, v in (("_exact", rate), ("UNSAT", 1 - rate)) if v > 0}
    return Prediction(None, {**inner.trace_features, "success": "a satisfying assignment (spread like EXACT)"}, dist)


@member("NOISY-EXACT-WITNESS", "nuisance", D, "systematic search with sporadic evaluation slips; errors symmetric",
        deterministic=False)
def noisy_exact_witness(task: SatTask, params: dict[str, Any]) -> Prediction:
    cnf = effective_cnf(task)
    if S.solve(cnf, task.fixed_dict()) is None:
        raise ValueError("NOISY-EXACT-WITNESS is defined on satisfiable items (the exact answer is a witness)")
    p = params.get("p", 0.01)
    L = params.get("L", cnf.m)
    q = (1 - p) ** L
    return Prediction(None, {"p": p, "L": L, "P(exact)": round(q, 4)}, {"_exact": q, "_other": 1 - q})
