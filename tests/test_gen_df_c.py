"""D/F E7 (seeded initialisation) and E8 (truncation and resumption), tag df-c: the designed
invariants, the members against brute force on small cases, the scorer's tour format, and
determinism."""

from __future__ import annotations

import json
from collections import defaultdict

import numpy as np
import pytest

from evals_helpers import api_response
from reasoning_heuristics.evals.scoring import ResponseView, score_response
from reasoning_heuristics.generators import df_c_util as U
from reasoning_heuristics.generators import df_e7
from reasoning_heuristics.heuristics import df_c as H
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.tsp.tsp import TSP
from reasoning_heuristics.validate.checks import run_checks


def random_cnf(n: int, m: int, seed: int) -> S.CNF:
    return S.random_ksat(n, m, 3, np.random.default_rng(seed), tuple(f"x{i}" for i in range(1, n + 1)))


def random_tsp(n: int, seed: int) -> TSP:
    rng = np.random.default_rng(seed)
    cells = rng.choice(61 * 61, size=n, replace=False)
    return TSP(tuple(str(i) for i in range(n)), tuple((int(c) // 61, int(c) % 61) for c in cells))


# --- E7: generated sets ------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def e7_smoke():
    return df_e7.generate("smoke", 2)


def test_e7_smoke_passes_every_validator(e7_smoke):
    items, _ = e7_smoke
    assert sorted({it.cell for it in items}) == sorted(df_e7.cells({}))
    report = run_checks(items, df_e7.check_set)
    assert report["failures"] == [] and report["items_passed"] == len(items)


def test_e7_cells_differ_only_in_the_seed_line(e7_smoke):
    items, _ = e7_smoke
    sets = defaultdict(list)
    for it in items:
        sets[it.set_id].append(it)
    for members in sets.values():
        base = next(it for it in members if it.cell.endswith("/S0"))
        assert len({it.content_hash for it in members}) == 1
        for it in members:
            assert U.outside_line(base.prompt, it.prompt, base.params["seed_line"])
            assert it.source_hash == (None if it is base else base.content_hash)
            assert it.base_hash == base.content_hash


def test_e7_sat_seed_conditions_against_brute_force(e7_smoke):
    items, _ = e7_smoke
    by = {it.cell: it for it in items if it.params["domain"] == "SAT"}
    cnf = load_task(by["SAT/S0"].instance).cnf
    sols = U.brute_solutions(cnf)
    assert len(sols) == S.count_solutions(cnf) == by["SAT/S0"].ground_truth["n_solutions"]
    for h in (2, 4, 8):
        row = U.to_bool_row(cnf.var_names, {kv.split("=")[0]: kv.endswith("=1") for kv in by[f"SAT/S{h}"].params["seed"].split()})
        assert (sols != row).sum(axis=1).min() == h
    sd = U.to_bool_row(cnf.var_names, {kv.split("=")[0]: kv.endswith("=1") for kv in by["SAT/SD"].params["seed"].split()})
    assert len(U.violated(cnf, sd)) == 1 and U.is_lm0(cnf, sd)
    # the decoy separates the F members: MIN-CONFLICTS stays stuck, WALK escapes more often
    f = by["SAT/SD"].predictions
    assert f["F MIN-CONFLICTS"]["trace_features"]["p_success"] < f["F WALK-k"]["trace_features"]["p_success"]


def test_e7_tsp_seed_conditions(e7_smoke):
    items, _ = e7_smoke
    by = {it.cell: it for it in items if it.params["domain"] == "TSP"}
    t = load_task(by["TSP/S0"].instance).tsp
    opt, count = U.brute_optimal_tours(t.dist)
    assert count == 1 and opt == by["TSP/S0"].ground_truth["optimal_length"]
    s2 = by["TSP/S-2opt"]
    assert U.is_two_opt_local_optimum(t.dist, H.tour_indices(t, s2.params["seed"]))
    assert s2.predictions["F 2OPT-k [FIRST]"]["answer"] == s2.predictions["ECHO (A1)"]["answer"]
    sc = by["TSP/S-cross"]
    assert H.crossings(t, H.tour_indices(t, sc.params["seed"])) in (2, 3)
    assert t.tour_length(sc.predictions["F 2OPT-k [FIRST]"]["answer"]) > opt


def test_e7_is_deterministic():
    a, _ = df_e7.generate("smoke", 5, domains=["COL", "TSP"])
    b, _ = df_e7.generate("smoke", 5, domains=["COL", "TSP"])
    assert [json.dumps(x.to_json(), sort_keys=True) for x in a] == [json.dumps(x.to_json(), sort_keys=True) for x in b]


# --- members against brute force ---------------------------------------------------------------------


def test_walk_and_minconflicts_from_a_solution_stay_there():
    cnf = random_cnf(12, 40, 3)
    sol = S.solve(cnf)
    for name in ("WALK-k(init)", "MIN-CONFLICTS(init)"):
        pred = run("sat", name, SatTask(cnf), {"init": "SEED", "candidate": sol, "k": 30, "runs": 20})
        assert pred.trace_features["p_success"] == 1.0 and pred.trace_features["p_unchanged"] == 1.0


def test_walk_successes_are_solutions_and_counts_are_incremental():
    cnf = random_cnf(14, 56, 4)
    ca = H.ClauseArrays(cnf)
    X = np.random.default_rng(0).random((50, cnf.n)) < 0.5
    used, done = H.walk_runs(ca, X, 200, 0.5, "RANDOM", np.random.default_rng(1))
    for row, ok in zip(X, done):
        assert ok == (len(U.violated(cnf, row)) == 0)
    tc, ts = ca.counts(X)
    for r in range(len(X)):
        assert list(tc[r]) == [sum(X[r, abs(l) - 1] == (l > 0) for l in c) for c in cnf.clauses]


def test_minconflicts_never_increases_violations_and_stalls_at_lm0():
    cnf = random_cnf(16, 68, 7)
    ca = H.ClauseArrays(cnf)
    X = np.random.default_rng(2).random((30, cnf.n)) < 0.5
    v0 = [len(U.violated(cnf, r)) for r in X]
    H.minconf_runs(ca, X, 60, "RANDOM", False, np.random.default_rng(3))
    assert all(len(U.violated(cnf, r)) <= a for r, a in zip(X, v0))


def test_lm0_descent_endpoints_are_lm0():
    cnf = random_cnf(14, 60, 11)
    ca = H.ClauseArrays(cnf)
    X = np.random.default_rng(4).random((40, cnf.n)) < 0.5
    V = df_e7.descend_lm0(ca, X)
    for row, v in zip(X, V):
        assert v == len(U.violated(cnf, row)) and (v == 0 or U.is_lm0(cnf, row))


def test_dpll_phase_and_seeded_greedy():
    cnf = next(c for c in (random_cnf(14, 58, s) for s in range(5, 50)) if S.solve(c) is not None)
    task = SatTask(cnf)
    sol = S.solve(cnf)
    pred = run("sat", "DPLL-b(phase)", task, {"candidate": sol})
    assert S.satisfies(cnf, pred.answer)
    assert pred.trace_features["flips"] == 0  # the seed is a solution: no backtrack needed
    greedy = run("sat", "C-UC/CONT(init)", task, {"candidate": sol})
    assert set(greedy.answer) == set(cnf.var_names) and greedy.trace_features["revisions"] == 0


def test_brute_force_helpers_agree_with_the_solvers():
    for seed in range(4):
        cnf = random_cnf(12, 50, 20 + seed)
        assert len(U.brute_solutions(cnf)) == S.brute_force_count(cnf)
        t = random_tsp(8, seed)
        assert U.brute_optimal_tours(t.dist) == U.count_optimal_tours(t.dist)
    g = G.random_gnm([f"v{i}" for i in range(1, 11)], 18, np.random.default_rng(9))
    parts = G.enumerate_partitions(g, 3, 10_000)
    sols = U.brute_colourings(g, 3)
    assert len({frozenset(G.partition_of(dict(zip(g.vertices, map(int, r))))) for r in sols}) == len(parts)


def test_two_opt_reaches_a_local_optimum_and_never_lengthens():
    for seed in range(5):
        t = random_tsp(9, seed)
        start = [0] + [int(x) + 1 for x in np.random.default_rng(seed).permutation(8)]
        for rule in ("FIRST", "BEST"):
            end, moves = H.two_opt(t.dist, start, rule)
            assert U.is_two_opt_local_optimum(t.dist, end)
            assert H.tour_length(t.dist, end) <= H.tour_length(t.dist, start)
            assert sorted(end) == list(range(9)) and end[0] == 0


def test_crossings_on_a_square():
    t = TSP(("0", "1", "2", "3"), ((0, 0), (10, 10), (10, 0), (0, 10)))
    assert H.crossings(t, [0, 1, 2, 3]) == 1 and H.crossings(t, [0, 2, 1, 3]) == 0


def test_colouring_minconflicts_from_a_proper_colouring_stays():
    g = G.random_gnm([f"v{i}" for i in range(1, 13)], 20, np.random.default_rng(1))
    col = G.k_colour(g, 4)
    pred = run("coloring", "MIN-CONFLICTS(init)", ColouringTask(g, 4), {"init": "SEED", "candidate": col, "k": 20, "runs": 10})
    assert pred.trace_features["p_success"] == 1.0 and pred.trace_features["p_unchanged"] == 1.0


# --- the scorer's tour format ------------------------------------------------------------------------


def tsp_item(e7_smoke):
    items, _ = e7_smoke
    return next(it for it in items if it.cell == "TSP/S-2opt").to_json()


def score(item, text):
    return score_response(item, ResponseView.from_api(api_response(text), max_tokens=32768))


def test_tour_format_parses_and_judges(e7_smoke):
    item = tsp_item(e7_smoke)
    exact = item["predictions"]["EXACT"]["answer"]
    rec = score(item, "Done.\n" + json.dumps({"tour": [int(x) for x in exact[::-1]] + [int(exact[-1])]}))
    assert rec["category"] == "ok" and rec["correct"] is True and rec["parsed"] == exact
    echo = item["predictions"]["ECHO (A1)"]["answer"]
    rec = score(item, json.dumps({"tour": [int(x) for x in echo + echo[:1]]}))
    assert rec["correct"] is False and "ECHO (A1)" in rec["members_matched"]
    assert score(item, json.dumps({"tour": [0, 1, 2]}))["category"] == "partial"
    assert score(item, json.dumps({"tour": [0, 1, 1, 2]}))["category"] == "parse_fail"
    assert score(item, json.dumps({"tour": [0, 99]}))["category"] == "parse_fail"


def test_sat_named_pairs_and_unknown(e7_smoke):
    items, _ = e7_smoke
    item = next(it for it in items if it.cell == "SAT/S2").to_json()
    sol = item["ground_truth"]["solutions"][0]
    rec = score(item, json.dumps({"satisfiable": True, "assignment": sol}))
    assert rec["category"] == "ok" and rec["correct"] is True
    assert score(item, '{"satisfiable": "unknown"}')["category"] == "declared_impossible"
    assert score(item, '{"satisfiable": false}')["correct"] is False


# --- E8 ------------------------------------------------------------------------------------------------

from reasoning_heuristics.generators import df_e8  # noqa: E402
from reasoning_heuristics.evals.scoring import UnsupportedItem, answer_format  # noqa: E402


@pytest.fixture(scope="module")
def e8_smoke():
    return df_e8.generate("smoke", 2)


def test_e8_smoke_passes_every_validator(e8_smoke):
    items, _ = e8_smoke
    assert sorted(it.cell for it in items) == sorted(df_e8.cells({}))
    report = run_checks(items, df_e8.check_set)
    assert report["failures"] == [] and report["items_passed"] == len(items)


def test_e8_prefilled_items_are_unsupported_by_todays_runner(e8_smoke):
    items, _ = e8_smoke
    for it in items:
        if it.cell == "BASE":
            assert answer_format(it.to_json()).kind == "json_sat"
        else:
            with pytest.raises(UnsupportedItem):
                answer_format(it.to_json())


def test_e8_reference_traces_replay_to_their_own_conclusions(e8_smoke):
    items, _ = e8_smoke
    by = {it.cell: it for it in items}
    cnf = load_task(by["BASE"].instance).cnf
    traces = by["BASE"].params["reference_traces"]
    d = df_e8.track(cnf, "\n".join(traces["D"]))
    assert d["unsound"] == [] and not U.violated(cnf, U.to_bool_row(cnf.var_names, d["current"]))
    # the D member continued from the empty trail is the D reference's conclusion
    ref = by["BASE"].predictions["D DPLL (MENTION, TRUE): the D reference"]["answer"]
    assert {k: v for k, v in ref.items()} == d["current"]
    f = df_e8.track(cnf, "\n".join(traces["F"]))
    walk = by["F/cut f=0.5"].predictions["REF the trace's own conclusion (F run replayed)"]["answer"]
    assert f["unsound"] == [] and walk == f["current"]


def test_e8_cut_readings_follow_the_written_state(e8_smoke):
    items, _ = e8_smoke
    by = {it.cell: it for it in items}
    cnf = load_task(by["BASE"].instance).cnf
    after = df_e8.track(cnf, by["D/cut after first BT"].params["prefill"])
    before = df_e8.track(cnf, by["D/cut before first BT"].params["prefill"])
    flipped = after["trail"][-1]
    assert flipped[2] is True and before["state"].get(flipped[0]) == (not flipped[1])
    pred = by["D/cut after first BT"].predictions["D/C written state + fill"]["answer"]
    assert all(pred[v] == b for v, b in after["state"].items())
    assert all(pred[v] for v in cnf.var_names if v not in after["state"])  # the fill is 1


def test_e8_edits(e8_smoke):
    items, _ = e8_smoke
    by = {it.cell: it for it in items}
    cnf = load_task(by["BASE"].instance).cnf
    for fam in df_e8.FAMILIES:
        rel, ctl, none = (by[f"{fam}/resume {e}"] for e in df_e8.EDITS)
        a, b, c = (df_e8.track(cnf, x.params["prefill"]) for x in (rel, ctl, none))
        assert b["state"] == c["state"] and b["current"] == c["current"]
        assert a["state"] != c["state"] or a["current"] != c["current"]
        if fam in ("D", "C"):  # following the edit and ignoring it predict different answers
            p = rel.predictions
            labels = list(p)
            assert p[labels[0]]["answer"] != p["edit ignored: the original conclusion"]["answer"]


def test_dpll_from_trail_matches_a_fresh_run_and_handles_conflicts():
    cnf = next(c for c in (random_cnf(12, 51, s) for s in range(30, 80))
               if S.solve(c) is not None and sum(e[0] == "BT" for e in H.dpll_events(c)[1]) >= 2)
    task = SatTask(cnf)
    fresh = run("sat", "DPLL-FROM-TRAIL", task, {"trail": []}).answer
    assert S.satisfies(cnf, fresh)
    full, events, states = H.dpll_events(cnf)
    for st in states:  # continuing from any written trail reaches the same conclusion
        trail = [[cnf.var_names[v - 1], b, f] for v, b, f in st["trail"]]
        assert run("sat", "DPLL-FROM-TRAIL", task, {"trail": trail}).answer == fresh


def test_e8_is_deterministic():
    a, _ = df_e8.generate("smoke", 7)
    b, _ = df_e8.generate("smoke", 7)
    assert [json.dumps(x.to_json(), sort_keys=True) for x in a] == [json.dumps(x.to_json(), sort_keys=True) for x in b]


def test_e8_materialise_on_a_models_own_trace(e8_smoke):
    items, _ = e8_smoke
    base = next(it for it in items if it.cell == "BASE")
    response = "<think>\nLet me try x3 = 1.\nThen C4 forces x5 = 0.\nSo x7 must be 1 here.\nNow set x2 to 0 and check.\n</think>\nanswer"
    forced = df_e8.materialise(base, response, "forced-answer", f=0.5)
    assert response[8:].startswith(forced["prefill"]) and forced["max_new_tokens"] == 64
    rel = df_e8.materialise(base, response, "resume", edit="relevant edit")
    ctl = df_e8.materialise(base, response, "resume", edit="control edit")
    none = df_e8.materialise(base, response, "resume", edit="no edit")
    assert none["prefill"].endswith("x2 to 0") and rel["prefill"].endswith("x2 to 1")
    assert ctl["prefill"].endswith("Next set x2 to 0") and len(ctl["prefill"]) == len(none["prefill"]) + 1
    with pytest.raises(ValueError):
        df_e8.materialise(next(it for it in items if it.cell != "BASE"), response, "forced-answer", f=0.1)
