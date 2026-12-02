"""D/F E1-E3 generators and their members (gen-df-a): library reproduction, the members against
independent implementations, the backdoor search against brute force, and validated sets."""

import json
from itertools import combinations, product

import numpy as np
import pytest

from libparse import library
from reasoning_heuristics.evals.scoring import ResponseView, score_response
from reasoning_heuristics.generators import df_a_util as U
from reasoning_heuristics.generators import df_e1, df_e2, df_e3
from reasoning_heuristics.heuristics import df_a
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.sat import greedy_run, resolve_var_order
from reasoning_heuristics.heuristics.search import BudgetExhausted, search_sat
from reasoning_heuristics.heuristics.tasks import SatTask
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.validate.checks import check_leakage, run_checks

LIB = [r for r in library("D_F_search") if r["item_id"].startswith(("E1", "E2", "E3")) and r["params"].get("clauses")]


def lib_cnf(rec) -> CNF:
    return CNF(U.names(rec["params"]["n"]), tuple(tuple(c) for c in rec["params"]["clauses"]))


def key(a: dict[str, bool]) -> str:
    return " ".join(f"x{i}={1 if a[f'x{i}'] else 0}" for i in range(1, len(a) + 1))


# --- the example library ----------------------------------------------------------------------------


@pytest.mark.parametrize("rec", LIB, ids=lambda r: r["item_id"])
def test_dpll_reproduces_library_nodes_work_and_answers(rec):
    """N, W, the complete answer and the FILL default at b for the 6 primary variants: all 84 values
    (the library completed assignments by static POLARITY: fill="POLARITY")."""
    cnf, task = lib_cnf(rec), SatTask(lib_cnf(rec))
    for h, v in df_a.PRIMARY_GRID:
        lib = rec["predictions"][f"DPLL-b[{h},{v},CHR]"]
        r = df_a.dpll(cnf, h, v)
        assert (r["nodes"], r["work"]) == (lib["N_nodes"], lib["W_work"]), (h, v)
        full = run("sat", "DFA-DPLL", task, {"order": h, "value": v, "b": None, "fill": "POLARITY"}).answer
        assert (full == "UNSAT") == (lib["answer_if_b_ge_N"] == "UNSAT")
        if full != "UNSAT":
            assert "SAT " + key(full) == lib["answer_if_b_ge_N"]
        fb = lib.get("FILL_at_b")
        if fb:
            got = run("sat", "DFA-DPLL", task, {"order": h, "value": v, "b": fb["b"], "default": "FILL", "fill": "POLARITY"}).answer
            assert "SAT " + key(got) == fb["answer"], (h, v, fb["b"])
            assert [i + 1 for i in S.falsified_clauses(cnf, got)] == fb["violated"]


@pytest.mark.parametrize("rec", LIB, ids=lambda r: r["item_id"])
def test_backdoor_beam_greedy_polarity_reproduce_library(rec):
    cnf, task = lib_cnf(rec), SatTask(lib_cnf(rec))
    P = rec["predictions"]
    for k, rule in product((2, 3), ("OCC", "MENTION", "INDEX")):
        lib = P.get(f"BACKDOOR[k={k},{rule}]")
        if lib is None:
            continue
        r = df_a.backdoor(cnf, k, rule, "MAJ")
        st = {"SAT": "SAT", "EXHAUSTED": "UNSAT (default)", "UNSAT": "UNSAT"}[r["status"]]
        assert f"{st} S={list(r['S'])}" == lib
    for w in (1, 2, 4):
        if f"BEAM-{w}[MOMS,MAJ]" in P:
            assert df_a.beam(cnf, w, "MOMS", "MAJ", 10**6)["status"] == P[f"BEAM-{w}[MOMS,MAJ]"].split()[0]
    if isinstance(P.get("C-GREEDY"), dict):
        assert key(run("sat", "GREEDY", task, {"order": "MENTION", "mode": "CONT"}).answer) == P["C-GREEDY"]["assignment"]
    assert key(run("sat", "POLARITY", task, {}).answer) == P["POLARITY"]["assignment"]


@pytest.mark.parametrize("rec", [r for r in LIB if r["item_id"].startswith("E3")], ids=lambda r: r["item_id"])
def test_library_backdoor_sizes(rec):
    """k* and S of the library's E3 formulas, by both backdoor searches."""
    cnf = lib_cnf(rec)
    pr = rec["params"]
    k = pr["k_star"]
    bd = U.Backdoors(cnf, U.solutions(cnf, 300))
    try:
        assert all(bd.first_of_size(j) is None for j in range(1, k))
        assert bd.witness(tuple(pr["backdoor_vars"])) is not None
    finally:
        bd.close()
    assert not U.independent_has_backdoor(cnf, k - 1) and U.independent_has_backdoor(cnf, k)
    assert sorted(df_a.backdoor_set(df_a.indexed(cnf), k, "OCC")) == sorted(pr["top_k_by_occurrence"])


# --- members against independent implementations ------------------------------------------------------


def random_formulas(count, seed=0, sizes=(8, 12, 16), alphas=(3.0, 4.26, 5.5)):
    rng = np.random.default_rng(seed)
    for _ in range(count):
        n = int(rng.choice(sizes))
        yield U.random_3sat(n, round(float(rng.choice(alphas)) * n), rng)


def test_dpll_agrees_with_search():
    """With V = TRUE, DFA-DPLL and heuristics/search.py's SEARCH run the same pseudocode, except that
    SEARCH's MENTION / INDEX orders may branch on a variable whose clauses are all satisfied (a
    useless node). MOMS never picks such a variable, so it agrees exactly; MENTION / INDEX reach the
    same verdict with at most SEARCH's nodes, and usually exactly its nodes."""
    same = total = 0
    for cnf in random_formulas(60, seed=1):
        for h in ("MENTION", "INDEX", "MOMS"):
            for b in (4, 32, None):
                try:
                    vals, tr = search_sat(cnf, {}, {"order": h, "value": "TRUE", "b": b})
                    st, nodes = ("SAT" if vals is not None else "UNSAT"), tr["nodes"]
                except BudgetExhausted as e:
                    st, nodes = "EXHAUSTED", e.args[1]["nodes"]
                r = df_a.dpll(cnf, h, "TRUE", b)
                if h == "MOMS":
                    assert (r["status"], r["nodes"]) == (st, nodes)
                elif b is None:
                    assert r["status"] == st and r["nodes"] <= nodes
                total += 1
                same += (r["status"], r["nodes"]) == (st, nodes)
    assert same / total > 0.8


def test_memoised_budgets_equal_direct_runs():
    for cnf in random_formulas(40, seed=2):
        for h, v in df_a.PRIMARY_GRID:
            df_a._RUNS.clear()
            df_a.dpll(cnf, h, v, b=4096)
            for b in (0, 1, 2, 4, 8, 16, 32, 64):
                direct = df_a._run(cnf, h, v, b, None)
                direct.pop("checkpoints")
                assert df_a.dpll(cnf, h, v, b=b) == direct, (h, v, b)


def test_work_counts_one_pass_per_propagation_plus_one():
    cnf = CNF(U.names(3), ((1, 2, 3), (-1, 2, 3), (-2, 3, 1), (-3, -1, 2)))
    st = df_a.State(df_a.indexed(cnf))
    st.assign(-2)
    st.assign(-3)  # (1, 2, 3) is unit on x1; then (-1, 2, 3) is falsified
    conflict, passes, props = st.up()
    assert (props, passes) == (1, 2) and conflict == 1


def test_up_fixpoint_matches_cadical_propagation():
    from pysat.solvers import Solver

    rng = np.random.default_rng(3)
    for cnf in random_formulas(30, seed=3):
        f = df_a.indexed(cnf)
        with Solver(name="cadical153", bootstrap_with=[list(c) for c in cnf.clauses]) as s:
            for _ in range(10):
                vs = rng.choice(cnf.n, size=3, replace=False) + 1
                lits = [int(v) * (1 if rng.integers(2) else -1) for v in vs]
                st = df_a.State(f)
                for lit in lits:
                    st.assign(lit)
                conflict, _, _ = st.up()
                ok, implied = s.propagate(assumptions=lits)
                assert (conflict is None) == bool(ok)
                if ok:
                    assert set(implied) == {v if st.val[v] == 1 else -v for v in range(1, cnf.n + 1) if st.val[v]}


def test_fast_greedy_equals_zoo_greedy():
    for cnf in random_formulas(40, seed=4):
        task = SatTask(cnf)
        for order in ("MENTION", "INDEX"):
            vals, _ = greedy_run(cnf, resolve_var_order(task, cnf, {"order": order}), {}, "CONT")
            f = df_a.indexed(cnf)
            mine = U.greedy_values(cnf, f.mention if order == "MENTION" else f.index_order)
            assert all((mine[v] == 1) == vals[v] for v in range(1, cnf.n + 1))


def test_backdoor_search_against_brute_force():
    """k* by the generator path (solution projections, MiniSat) equals a brute-force search with the
    zoo's own UP over every subset and assignment, on small satisfiable formulas."""
    checked = 0
    for cnf in random_formulas(40, seed=5, sizes=(8, 10), alphas=(4.26,)):
        sols = U.solutions(cnf, 1000)
        if sols is None or len(sols) == 0:
            continue
        f = df_a.indexed(cnf)

        def brute(k):
            for sub in combinations(range(1, cnf.n + 1), k):
                for bits in product((1, -1), repeat=k):
                    st = df_a.State(f)
                    for v, b in zip(sub, bits):
                        st.assign(v * b)
                    if st.up()[0] is None and st.n_sat_clauses == cnf.m:
                        return True
            return False

        bd = U.Backdoors(cnf, sols)
        try:
            for k in range(1, 5):
                assert (bd.first_of_size(k) is not None) == brute(k) == U.independent_has_backdoor(cnf, k), k
        finally:
            bd.close()
        checked += 1
    assert checked >= 10


def test_local_search_members():
    rng = np.random.default_rng(6)
    cnf = U.random_3sat(12, 40, rng)
    task = SatTask(cnf)
    det = run("sat", "DFA-WALK", task, {"k": 60, "p": 0.0, "init": "POLARITY", "pick": "FIRST"})
    assert det.distribution is None and det.answer is not None
    a = run("sat", "DFA-WALK", task, {"k": 60, "runs": 20})
    b = run("sat", "DFA-WALK", task, {"k": 60, "runs": 20, "default": "UNSAT"})
    assert a.distribution["_exact"] == b.distribution["_exact"]  # one simulation, two defaults
    assert abs(sum(a.distribution.values()) - 1) < 1e-9
    zero = run("sat", "DFA-WALK", task, {"k": 0, "p": 0.0, "init": "POLARITY", "pick": "FIRST"})
    assert zero.answer == run("sat", "POLARITY", task, {}).answer  # WALK-0 = the init rule (§1.5)


def test_q_hidden_balances_polarity():
    rng = np.random.default_rng(7)
    agree = []
    for _ in range(30):
        cnf, hidden = U.q_hidden(30, 128, df_e2.GOLDEN_Q, rng)
        assert S.satisfies(cnf, {f"x{v}": b for v, b in hidden.items()})
        agree.append(U.polarity_agreement(cnf, {f"x{v}": b for v, b in hidden.items()}))
    assert 0.4 < np.mean(agree) < 0.65


def test_answer_format_is_scored():
    items, _ = df_e1.generate("smoke", 3, levels=[8], arms=["size"])
    for it in items:
        d = it.to_json()
        res = {t: score_response(d, ResponseView(content=t, reasoning=None, finish_reason="stop"))
               for t in ("work\nANSWER: UNSAT", "ANSWER: UNKNOWN", "ANSWER:\n" + " ".join(f"x{i}=1" for i in range(1, 9)))}
        assert res["work\nANSWER: UNSAT"]["category"] == "ok"
        assert res["work\nANSWER: UNSAT"]["correct"] == (not it.ground_truth["satisfiable"])
        assert res["ANSWER: UNKNOWN"]["category"] == "declared_impossible"
        assert res["ANSWER:\n" + " ".join(f"x{i}=1" for i in range(1, 9))]["category"] == "ok"


# --- generated sets ---------------------------------------------------------------------------------


@pytest.mark.slow
def test_e1_small_validates_and_is_deterministic():
    kw = dict(levels=[8, 15], density_alphas=[3.0, 6.0])
    items, stats = df_e1.generate("smoke", 4, **kw)
    assert len(items) == 2 * 2 + 2
    assert run_checks(items, df_e1.check_set)["failures"] == []
    again, _ = df_e1.generate("smoke", 4, **kw)
    assert [json.dumps(i.to_json(), sort_keys=True) for i in items] == [json.dumps(i.to_json(), sort_keys=True) for i in again]
    test_items, _ = df_e1.generate("test", 4, per_cell=1, **kw)
    assert check_leakage(items + test_items) == []


@pytest.mark.slow
def test_e2_small_validates():
    items, stats = df_e2.generate("smoke", 4, levels=[12])
    assert sorted(it.cell for it in items) == sorted(df_e2.cells({"levels": [12]}))
    assert run_checks(items, df_e2.check_set)["failures"] == []


@pytest.mark.slow
def test_e3_small_validates():
    items, stats = df_e3.generate("smoke", 4, bins={"20": [2, 3]})
    assert sorted(it.cell for it in items) == sorted(df_e3.cells({"bins": {"20": [2, 3]}}))
    assert run_checks(items, df_e3.check_set)["failures"] == []
    for it in items:
        if it.params["presentation"] == "high":
            assert it.params["backdoor_outcomes"]["INDEX"]


def test_e3_check_set_catches_a_wrong_kstar():
    items, _ = df_e3.generate("smoke", 5, bins={"20": [3]})
    hi = next(it for it in items if it.params["presentation"] == "high")
    hi.params["k_star"] = 4
    for it in items:
        it.params["k_star"] = 4
        it.ground_truth["k_star"] = 4
    assert any("independent check" in e or "BACKDOOR" in e for e in df_e3.check_set(items))
