"""E E4-E6 generators (tag mp-b) and their message-passing members: the E §1.3 unit tests,
reproduction of the E library's computed numbers, the designed set invariants, and determinism."""

import itertools
import json
import re
from pathlib import Path

import numpy as np
import pytest

from reasoning_heuristics.generators import e_e4, e_e5, e_e6
from reasoning_heuristics.generators import mp_b_util as U
from reasoning_heuristics.heuristics import mp_b as M
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.sat import unit_propagate
from reasoning_heuristics.heuristics.tasks import SatTask
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.validate.checks import check_leakage, run_checks

LIB = [json.loads(l) for l in (Path(__file__).resolve().parents[1] / "data/examples/E_message_passing.jsonl").open()]


def lib(item_id):
    return next(r for r in LIB if r["item_id"] == item_id)


def cnf_from_e_prompt(prompt: str) -> CNF:
    rows = re.findall(r"^\d+\. \((.*)\)$", prompt, flags=re.M)
    lits = [[x.strip() for x in r.split(" or ")] for r in rows]
    names = sorted({x.removeprefix("not ") for c in lits for x in c})
    ix = {n: i + 1 for i, n in enumerate(names)}
    return CNF(tuple(names), tuple(tuple(-ix[x[4:]] if x.startswith("not ") else ix[x] for x in c) for c in lits))


def brute_marginals(cnf: CNF) -> np.ndarray:
    sols = [bits for bits in itertools.product([False, True], repeat=cnf.n)
            if all(any(bits[abs(l) - 1] == (l > 0) for l in c) for c in cnf.clauses)]
    return np.array(sols, dtype=float).mean(axis=0)


# --- E §1.3 unit tests ---------------------------------------------------------------------------------


def test_bp_inf_is_exact_on_trees():
    rng = np.random.default_rng(3)
    for n in (6, 9, 12):
        cnf = U.named(U.tree_clauses(n, rng), [f"v{i:02d}" for i in range(n)])
        assert U.is_forest(cnf)
        if S.solve(cnf) is None:
            continue
        r = M.bp(M.factor_graph(cnf), None)
        assert r["converged"]
        assert np.allclose(r["p_true"], brute_marginals(cnf), atol=1e-9)


def test_bp_t_reproduces_the_library_tree_columns():
    """E5/tree-like: the library's BP-0, BP-1, BP-2, BP-inf and exact columns (3 decimals)."""
    rec = lib("E5/tree-like")
    cnf = cnf_from_e_prompt(rec["prompt"])
    want = {"ring": (0.429, 0.484, 0.64, 0.64), "plum": (0.333, 0.478, 0.596, 0.596), "mint": (0.571, 0.494, 0.494, 0.494),
            "snow": (0.429, 0.429, 0.416, 0.416), "lake": (0.571, 0.571, 0.581, 0.607)}
    fg = M.factor_graph(cnf)
    for k, t in enumerate((0, 1, 2, None)):
        p = M.bp(fg, t)["p_true"]
        for v, cols in want.items():
            assert round(float(p[cnf.index(v) - 1]), 3) == cols[k], (v, t)


def test_bp0_is_weighted_polarity():
    rng = np.random.default_rng(5)
    cnf = U.named(U.random_clauses(10, 25, [2, 3, 3], rng), [f"v{i:02d}" for i in range(10)])
    p = M.bp(M.factor_graph(cnf), 0)["p_true"]
    for v in range(1, cnf.n + 1):
        wt = np.prod([1 - 2.0 ** (1 - len(c)) for c in cnf.clauses if -v in c])  # weight of True
        wf = np.prod([1 - 2.0 ** (1 - len(c)) for c in cnf.clauses if v in c])
        assert p[v - 1] == pytest.approx(wt / (wt + wf), abs=1e-12)


def test_bp_identical_on_a_formula_and_its_two_lift():
    rng = np.random.default_rng(11)
    n = 8
    while True:
        f = U.random_clauses(n, 20, [2, 3, 3], rng)
        lifted, _ = U.two_lift(f, n, rng)
        base = U.named(f, [f"v{i:02d}" for i in range(n)])
        lift = U.named(lifted, [f"v{i:02d}" for i in range(2 * n)])
        if M.bp(M.factor_graph(base), None)["converged"]:
            break
    for t in (0, 1, 2, 3, 6, None):
        pb, pl = M.bp(M.factor_graph(base), t)["p_true"], M.bp(M.factor_graph(lift), t)["p_true"]
        assert np.allclose(pl[:n], pb, atol=1e-9) and np.allclose(pl[n:], pb, atol=1e-9), t


def test_wp_derives_what_up_derives_on_conflict_free_formulas():
    rng = np.random.default_rng(2)
    checked = 0
    for _ in range(200):
        n = 10
        clauses = U.random_clauses(n, 12, [1, 2, 2, 3], rng)
        cnf = U.named(clauses, [f"v{i:02d}" for i in range(n)])
        values, refuted, _ = unit_propagate(cnf, {}, None)
        if refuted:
            continue
        w = M.wp(M.factor_graph(cnf))
        if w["contradiction"].any():
            continue
        derived = {v: (w["H"][v - 1] > 0) for v in range(1, n + 1) if w["H"][v - 1] != 0}
        assert derived == values
        checked += 1
    assert checked > 20


def test_decimation_never_returns_an_invalid_assignment():
    rng = np.random.default_rng(8)
    for alpha in (3.0, 4.2):
        cnf = U.named(U.random_clauses(20, int(alpha * 20), [3], rng), [f"v{i:02d}" for i in range(20)])
        for name, p in (("BP-DEC", {"rule": "MAX", "t": None}), ("BP-DEC", {"rule": "OUT", "t": 2}), ("SP-DEC", {})):
            a = run("sat", name, SatTask(cnf), p).answer
            assert a == "UNSAT" or S.satisfies(cnf, a)
            if S.solve(cnf) is None:
                assert a == "UNSAT"


def test_walk_fast_matches_walk_run():
    from reasoning_heuristics.heuristics.sat import walk_run

    rng = np.random.default_rng(4)
    for k in range(30):
        n = 16
        cnf = U.named(U.random_clauses(n, int(4.3 * n), [3], rng), [f"v{i:02d}" for i in range(n)])
        start = {v: bool(rng.integers(2)) for v in range(1, n + 1)}
        pick = "FIRST" if k % 3 == 0 else "RANDOM"
        a = M.walk_fast(cnf, start, 120, 0.5, pick, np.random.default_rng(k))
        b, _ = walk_run(cnf, start, 120, 0.5, pick, np.random.default_rng(k))
        assert a == b


def test_e4_library_alpha_3_profile():
    """E4/alpha3.0 (n = 12): violated clauses of BP-inf+round, BP-DEC-MAX, GREEDY; UC and GUC dead-end."""
    rec = lib("E4/alpha3.0")
    cnf = cnf_from_e_prompt(rec["prompt"])
    task = SatTask(cnf, (), cnf.var_names)
    for name, p, want in (("BP+ROUND", {"t": None}, 0), ("BP-DEC", {"rule": "MAX", "t": None}, 0),
                          ("GREEDY", {"order": "MENTION", "mode": "ABORT"}, 0)):
        a = run("sat", name, task, p).answer
        assert len(S.falsified_clauses(cnf, a)) == want, name
    assert run("sat", "UC", task, {}).answer == "UNSAT" and run("sat", "GUC", task, {}).answer == "UNSAT"


def test_e6_library_teacher_forced_deltas():
    """E6 library example: the stand-in free run, path classes and Δ per theory (3 decimals)."""
    rec = lib("E6/E6a-free")
    cnf = cnf_from_e_prompt(rec["prompt"])
    stand_in = json.loads(rec["predictions"]["free_run_stand_in"])
    assert run("sat", "BP-DEC", SatTask(cnf, (), cnf.var_names), {"rule": "OUT", "t": None}).answer == stand_in
    rows = {r["variable"]: r for r in e_e6.teacher_forced_deltas(cnf, "bowl", False, stand_in)}
    want = lib("E6/E6a-forced-flip")["predictions"]["per_later_variable"]
    for v, w in want.items():
        assert rows[v]["dist"] == w["dist"] and rows[v]["path"] == w["path_status"], v
        for th in ("BP-DEC-OUT-1", "BP-DEC-OUT-2", "BP-DEC-OUT-inf", "exact-conditional"):
            assert round(rows[v]["delta"][th], 3) == w[th], (v, th)
        assert rows[v]["delta"]["GREEDY (myopic)"] == w["GREEDY(myopic)"]


# --- generated sets ------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def smoke_sets():
    return {mod: mod.generate("smoke", 3, **params)
            for mod, params in ((e_e4, {"ns": [16], "alphas": [3.5, 4.4]}), (e_e5, {"tree_ns": [12], "loopy_ns": [12],
                                                                                   "lift_n": 8}), (e_e6, {"n": 14}))}


@pytest.mark.parametrize("mod", [e_e4, e_e5, e_e6], ids=lambda m: m.EVAL_ID)
def test_smoke_sets_validate(mod, smoke_sets):
    items, stats = smoke_sets[mod]
    rep = run_checks(items, mod.check_set)
    assert rep["failures"] == [], rep["failures"][:5]
    assert {it.cell for it in items} == set(mod.cells({"ns": [16], "alphas": [3.5, 4.4]}))


@pytest.mark.parametrize("mod", [e_e4, e_e5, e_e6], ids=lambda m: m.EVAL_ID)
def test_check_set_catches_a_broken_invariant(mod, smoke_sets):
    items, _ = smoke_sets[mod]
    sets = {}
    for it in items:
        sets.setdefault(it.set_id, []).append(it)
    group = max(sets.values(), key=len)
    broken = [it.__class__(**{**it.__dict__}) for it in group]
    if mod is e_e4:
        broken[0].params = {**broken[0].params, "failure_profile": {}}
    elif mod is e_e5:
        broken[0].ground_truth = {**broken[0].ground_truth,
                                  "exact_marginals": {k: 0.5 for k in broken[0].ground_truth["exact_marginals"]}}
    else:
        flip = next(it for it in broken if it.params["design_cell"] == "FLIP")
        flip.params = {**flip.params, "teacher_forced": flip.params["teacher_forced"][1:]}
    assert mod.check_set(broken)


def test_e4_pairs_differ_in_one_literal(smoke_sets):
    items, _ = smoke_sets[e_e4]
    pairs = [it for it in items if it.cell.endswith("/UNSAT")]
    assert pairs and all(it.ground_truth["satisfiable"] is False and it.params["flip"] for it in pairs)


def test_e5_lift_targets_and_token_match(smoke_sets):
    items, _ = smoke_sets[e_e5]
    lift = {it.cell: it for it in items if it.cell.startswith("LIFT")}
    a, b = lift["LIFT/F+G"], lift["LIFT/F~"]
    assert len(a.params["targets"]) >= 2 and a.params["prompt_tokens"] == b.params["prompt_tokens"]
    assert b.source_hash == a.content_hash


def test_e6_blocked_paths_have_no_exact_shift(smoke_sets):
    items, _ = smoke_sets[e_e6]
    flip = next(it for it in items if it.cell == "FLIP")
    rows = flip.params["teacher_forced"]
    assert all(r["delta"]["exact-conditional"] == 0 for r in rows if r["path"] == "blocked")
    assert all(r["delta"]["BP+round (one pass)"] == 0 for r in rows)
    assert flip.answer_format == e_e6.FORCED_FORMAT and flip.instance["fixed"] == [[flip.params["x1"], not flip.params["as_written"]]]


@pytest.mark.parametrize("mod,params", [(e_e4, {"ns": [16], "alphas": [4.4]}), (e_e5, {"tree_ns": [12], "loopy_ns": [12], "lift_n": 8}),
                                        (e_e6, {"n": 14})], ids=lambda x: getattr(x, "EVAL_ID", ""))
def test_deterministic(mod, params):
    a, _ = mod.generate("smoke", 7, **params)
    b, _ = mod.generate("smoke", 7, **params)
    assert [x.to_json() for x in a] == [x.to_json() for x in b]


def test_dev_and_test_names_are_disjoint():
    assert not set(U.DEV_POOL) & set(U.TEST_POOL) and len(U.DEV_POOL) == 64 and len(U.TEST_POOL) == 192
    items, _ = e_e6.generate("test", 1, per_cell=1, n=14)
    assert all(v in U.TEST_POOL for it in items for v in it.instance["cnf"]["var_names"])
    dev, _ = e_e6.generate("smoke", 1, n=14)
    assert check_leakage(dev + items) == []


def test_object_form_answers_parse_and_score(smoke_sets):
    """The prompts ask for the assignment as a JSON object in alphabetical order: it parses (sat_json),
    and a member's answer written that way lands in that member's outcome class."""
    from reasoning_heuristics.evals.scoring import ResponseView, score_response

    items, _ = smoke_sets[e_e4]
    it = next(x for x in items if x.cell.endswith("/SAT")).to_json()
    label, pred = next((k, p) for k, p in it["predictions"].items() if k == "E BP-DEC-MAX-2")
    names = it["instance"]["cnf"]["var_names"]
    if isinstance(pred["answer"], dict):
        body = json.dumps({"satisfiable": True, "assignment": {v: pred["answer"][v] for v in names}})
    else:
        body = json.dumps({"satisfiable": False, "assignment": None})
    view = ResponseView(content="Working...\n" + body, reasoning=None, finish_reason="stop")
    rec = score_response(it, view)
    assert rec["category"] == "ok" and label in rec["members_matched"], rec
