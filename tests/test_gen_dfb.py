"""D/F E4-E6 generators (tag df-b): the members reproduce the example library, ground truth matches
brute force, and generated sets validate and regenerate identically."""

import itertools
import re

import numpy as np
import pytest

from libparse import library
from reasoning_heuristics.generators import df_e4
from reasoning_heuristics.heuristics import df_b as B
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import SatTask
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.validate.checks import check_leakage, run_checks

DF_LIB = library("D_F_search")


def cnf_from_df_prompt(prompt: str) -> CNF:
    rows = re.findall(r"^C(\d+): \((.*)\)$", prompt, re.M)
    n = max(int(x) for _, c in rows for x in re.findall(r"x(\d+)", c))
    clauses = []
    for _, c in rows:
        lits = []
        for part in c.split(" OR "):
            v = int(part.replace("NOT ", "")[1:])
            lits.append(-v if part.startswith("NOT ") else v)
        clauses.append(tuple(lits))
    return CNF(tuple(f"x{i}" for i in range(1, n + 1)), tuple(clauses))


def bits(a) -> str:
    return " ".join(f"{k}={int(v)}" for k, v in a.items())


def brute_force_solutions(cnf: CNF) -> int:
    return sum(1 for vals in itertools.product((False, True), repeat=cnf.n)
               if all(any((l > 0) == vals[abs(l) - 1] for l in c) for c in cnf.clauses))


# --- the members reproduce the example library's E4 predictions -------------------------------------------


@pytest.mark.parametrize("rec", [r for r in DF_LIB if r["item_id"].startswith("E4.")], ids=lambda r: r["item_id"])
def test_e4_members_reproduce_library(rec):
    cnf = cnf_from_df_prompt(rec["prompt"])
    t = SatTask(cnf)
    P = rec["predictions"]
    assert bits(run("sat", "GREEDY", t, {"order": "MENTION", "mode": "INFEAS"}).answer) == P["C-GREEDY"]["assignment"]
    assert bits(run("sat", "POLARITY", t, {}).answer) == P["POLARITY"]["assignment"]
    for variant, lib in P["C-UC"].items():
        o, v = variant.split(",")
        stop = run("sat", "dfb:C-UC", t, {"order": o, "value": v, "mode": "STOP"})
        got = "SAT" if isinstance(stop.answer, dict) else f"UNSAT (dead end at {stop.trace_features['dead_end']})"
        assert got == lib["stop"], variant
        assert bits(run("sat", "dfb:C-UC", t, {"order": o, "value": v, "mode": "CONT"}).answer) == lib["cont"], variant
    for key, lib in P.items():
        m = re.match(r"DPLL-b\[(\w+),(\w+),CHR\]", key)
        if m:
            prm = {"order": m.group(1), "value": m.group(2)}
            r = run("sat", "dfb:DPLL-b", t, prm)
            assert (r.trace_features["nodes"], r.trace_features["work"]) == (lib["N_nodes"], lib["W_work"]), key
            assert "SAT " + bits(r.answer) == lib["answer_if_b_ge_N"], key
            fb = lib["FILL_at_b"]
            r2 = run("sat", "dfb:DPLL-b", t, {**prm, "b": fb["b"], "default": "FILL"})
            assert "SAT " + bits(r2.answer) == fb["answer"], key
            assert [int(c[1:]) for c in r2.trace_features["falsified"]] == fb["violated"], key
        m = re.match(r"BEAM-(\d)\[MOMS,MAJ\]", key)
        if m:
            r = run("sat", "dfb:BEAM-w", t, {"w": int(m.group(1))})
            assert ("SAT" if isinstance(r.answer, dict) else r.answer) == lib, key
        m = re.match(r"BACKDOOR\[k=(\d),(OCC|MENTION)\]", key)
        if m:
            r = run("sat", "dfb:BACKDOOR-k", t, {"k": int(m.group(1)), "rule": m.group(2)})
            got = "SAT" if isinstance(r.answer, dict) else "UNSAT (default)" if r.trace_features.get("default") else "UNSAT"
            assert f"{got} S=[{', '.join(x[1:] for x in r.trace_features['S'])}]" == lib, key


# --- members against brute force ------------------------------------------------------------------------


def random_cnf(seed: int, n: int, m: int) -> CNF:
    return S.random_ksat(n, m, 3, np.random.default_rng(seed), tuple(f"x{i}" for i in range(1, n + 1)))


@pytest.mark.parametrize("seed", range(12))
def test_dpll_and_core_match_brute_force(seed):
    cnf = random_cnf(seed, 9, 40 + seed)
    sat = brute_force_solutions(cnf) > 0
    for order in ("MENTION", "INDEX", "OCC", "MOMS"):
        for value in ("TRUE", "MAJ", "FIRST-SIGN"):
            status, vals, tr = B.dpll(cnf, order, value)
            assert (status == "SAT") == sat
            if sat:
                assert S.satisfies(cnf, S.to_assignment(cnf, vals))
    core, _ = B.refutation_core(cnf)
    assert (core is None) == sat
    if not sat:  # the refutation's clauses are unsatisfiable on their own
        sub = cnf.with_clauses([cnf.clauses[i] for i in core])
        assert brute_force_solutions(sub) == 0


@pytest.mark.parametrize("seed", range(6))
def test_beam_and_backdoor_never_claim_a_false_solution(seed):
    cnf = random_cnf(100 + seed, 10, 42)
    t = SatTask(cnf)
    for w in (1, 2, 4):
        a = run("sat", "dfb:BEAM-w", t, {"w": w}).answer
        assert a == "UNSAT" or S.satisfies(cnf, a)
    for k in (0, 2, 3):
        a = run("sat", "dfb:BACKDOOR-k", t, {"k": k}).answer
        assert a == "UNSAT" or S.satisfies(cnf, a)
    big = run("sat", "dfb:BEAM-w", t, {"w": 2 ** 10}).answer  # exhaustive breadth-first search is exact
    assert (big != "UNSAT") == (brute_force_solutions(cnf) > 0)


# --- E4 --------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def e4_smoke():
    return df_e4.generate("smoke", 3)


def test_e4_smoke_validates_and_regenerates(e4_smoke):
    items, stats = e4_smoke
    assert {it.cell for it in items} == set(df_e4.cells({}))
    assert run_checks(items, df_e4.check_set)["failures"] == []
    again, _ = df_e4.generate("smoke", 3)
    assert [it.content_hash for it in again] == [it.content_hash for it in items]
    assert [it.presentation_hash for it in again] == [it.presentation_hash for it in items]
    test_items, _ = df_e4.generate("test", 3, per_cell=1, designs=[[2, 1]])
    assert check_leakage(items + test_items) == []


def test_e4_truth_and_trap_semantics_by_brute_force(e4_smoke):
    items, _ = e4_smoke
    checked = 0
    for it in items:
        cnf = CNF.from_json(it.instance["cnf"])
        if cnf.n > 16:  # the CaDiCaL check in check_set covers the larger designs
            continue
        checked += 1
        assert it.ground_truth["n_solutions"] == S.brute_force_count(cnf)
        for v in it.params["trap_vars"]:  # the trap: v = 1 extends to no solution in the trap arm only
            assert (S.brute_force_count(cnf, {v: True}) == 0) == (it.params["arm"] == "TRAP")
    assert checked == 2  # the d = 2, t = 1 pair (n = 15)


def test_e4_check_set_catches_a_broken_pair(e4_smoke):
    items, _ = e4_smoke
    pair = [it for it in items if it.cell.startswith("SAT/d2/t1/")]
    assert df_e4.check_set(pair) == []
    assert df_e4.check_set(pair[:1])  # a lone arm is not a set


# --- E5 --------------------------------------------------------------------------------------------------

from reasoning_heuristics.generators import df_e5  # noqa: E402


@pytest.fixture(scope="module")
def e5_smoke():
    return df_e5.generate("smoke", 2)


def test_e5_smoke_validates_and_regenerates(e5_smoke):
    items, stats = e5_smoke
    assert {it.cell for it in items} == set(df_e5.cells({}))
    assert run_checks(items, df_e5.check_set)["failures"] == []
    again, _ = df_e5.generate("smoke", 2)
    assert [it.presentation_hash for it in again] == [it.presentation_hash for it in items]


def test_e5_core_semantics_by_brute_force(e5_smoke):
    """K_live is unsatisfiable and minimal (brute force over its 5 variables), and the UNSAT arm's
    truth matches an independent DPLL; the SAT arm's solution count matches brute force."""
    items, _ = e5_smoke
    for it in items:
        cnf = CNF.from_json(it.instance["cnf"])
        if it.params["arm"] == "UNSAT":
            live = [cnf.clauses[int(c[1:]) - 1] for c in it.ground_truth["core"]]
            assert S.dpll_solve(cnf) is None
            assert S.dpll_solve(cnf.with_clauses(live)) is None
            for i in range(len(live)):
                assert S.dpll_solve(cnf.with_clauses(live[:i] + live[i + 1:])) is not None
            assert it.predictions["EXACT"]["answer"] == B.VALID
        else:  # the validators' own model counter (DPLL with unit propagation, no MiniSat)
            from reasoning_heuristics.validate.independent import _count_models

            assert it.ground_truth["n_solutions"] == _count_models(cnf.n, [list(c) for c in cnf.clauses])


def test_e5_cluster_construction_is_minimal_unsatisfiable():
    rng = np.random.default_rng(7)
    for _ in range(20):
        k = df_e5.mu_cluster(rng)
        assert df_e5.cluster_solutions(k) == []
        assert all(df_e5.cluster_solutions(k[:i] + k[i + 1:]) for i in range(len(k)))
        t = df_e5.twin(rng, k, 1, 3)
        if t is not None:
            assert 1 <= len(df_e5.cluster_solutions(t[0])) <= 3


def test_core_valid_rule():
    cnf = CNF(("x1", "x2"), ((1, 2), (-1, 2), (1, -2), (-1, -2), (1, 2)))
    assert B.core_valid(cnf, [0, 1, 2, 3])
    assert not B.core_valid(cnf, [0, 1, 2])  # satisfiable subset
    assert not B.core_valid(cnf, [0, 1, 2, 3, 3])  # repeated clause
    assert not B.core_valid(cnf, [0, 1, 2, 9])  # not a clause of the formula
    big = CNF(tuple(f"x{i}" for i in range(1, 4)), tuple([(1,), (-1,)] + [(2, 3)] * 30))
    assert B.core_valid(big, [0, 1]) and not B.core_valid(big, list(range(25)))  # at most 24 clauses


def test_scorer_reads_cores_and_violated_lists(e5_smoke):
    from reasoning_heuristics.evals.scoring import ItemContext, ResponseView, score_response

    items, _ = e5_smoke
    u = next(it.to_json() for it in items if it.params["arm"] == "UNSAT")
    s = next(it.to_json() for it in items if it.params["arm"] == "SAT")
    core = u["ground_truth"]["core"]

    def score(item, text):
        return score_response(item, ResponseView(content=text, reasoning=None, finish_reason="stop"), ItemContext(item))

    r = score(u, "...\n" + '{"satisfiable": false, "core": ' + str(core).replace("'", '"') + "}")
    assert (r["category"], r["parsed"], r["correct"], r["valid"]) == ("ok", B.VALID, True, True)
    assert r["outcome_class"] != "answer = other"
    r = score(u, '{"satisfiable": false, "core": [' + ", ".join(c[1:] for c in core[:-1]) + "]}")
    assert (r["parsed"], r["valid"]) == (B.INVALID, False)
    r = score(u, '{"satisfiable": false}')
    assert (r["parsed"], r["correct"], r["valid"]) == ("UNSAT", True, None)
    r = score(s, '{"satisfiable": false, "core": ' + str(core).replace("'", '"') + "}")
    assert (r["parsed"], r["correct"]) == (B.INVALID, False)
    r = score(u, '{"satisfiable": "unknown"}')
    assert r["category"] == "declared_impossible"


# --- E6 --------------------------------------------------------------------------------------------------

from reasoning_heuristics.generators import df_e6  # noqa: E402


@pytest.fixture(scope="module")
def e6_smoke():
    return df_e6.generate("smoke", 2)


def test_e6_smoke_validates_and_regenerates(e6_smoke):
    items, stats = e6_smoke
    assert {it.cell for it in items} == set(df_e6.cells({}))
    assert run_checks(items, df_e6.check_set)["failures"] == []
    again, _ = df_e6.generate("smoke", 2)
    assert [it.presentation_hash for it in again] == [it.presentation_hash for it in items]
    test_items, _ = df_e6.generate("test", 2, per_cell=1)
    assert check_leakage(items + test_items) == []


def test_e6_probe_truth_by_hand(e6_smoke):
    items, _ = e6_smoke
    for it in (x for x in items if x.cell.startswith("VER/")):
        cnf = CNF.from_json(it.instance["cnf"])
        a = dict(it.instance["fixed"])
        bad = [f"C{j + 1}" for j, c in enumerate(cnf.clauses) if not any(a[cnf.name(l)] == (l > 0) for l in c)]
        assert it.ground_truth["violated"] == (",".join(bad) or "NONE")
        assert it.ground_truth["satisfiable"] == (not bad)
        if it.cell != "VER/CONTROL":
            assert it.params["profile"]["V"] == len(bad)


def test_violation_profile_against_brute_force():
    cnf = random_cnf(3, 8, 30)
    sols = [dict(zip(cnf.var_names, bits_)) for bits_ in itertools.product((False, True), repeat=cnf.n)
            if all(any((l > 0) == bits_[abs(l) - 1] for l in c) for c in cnf.clauses)]
    assert sols
    a = {k: not v for k, v in sols[0].items()}
    prof = df_e6.violation_profile(cnf, a, runs=20)
    used = {cnf.name(v) for v in cnf.used_vars()}
    assert prof["H"] == min(sum(1 for k in used if s[k] != a[k]) for s in sols)
    assert prof["V"] == len(S.falsified_clauses(cnf, a))
    vals = {cnf.index(k): v for k, v in a.items()}

    def brk(u):
        flipped = {**vals, u: not vals[u]}
        return sum(1 for c in cnf.clauses if any((l > 0) == vals[abs(l)] for l in c)
                   and not any((l > 0) == flipped[abs(l)] for l in c))

    bad = [c for c in cnf.clauses if not any((l > 0) == vals[abs(l)] for l in c)]
    assert prof["LM0"] == (bool(bad) and all(brk(abs(l)) > 0 for c in bad for l in c))


def test_scorer_reads_violated_lists_and_colourings(e6_smoke):
    from reasoning_heuristics.evals.scoring import ItemContext, ResponseView, score_response

    items, _ = e6_smoke

    def score(item, text):
        return score_response(item, ResponseView(content=text, reasoning=None, finish_reason="stop"), ItemContext(item))

    probe = next(it.to_json() for it in items if it.cell == "VER/WALK")
    truth_ = probe["ground_truth"]["violated"]
    r = score(probe, '{"violated": [' + ", ".join(c[1:] for c in truth_.split(",")) + "]}")
    assert (r["category"], r["parsed"], r["correct"]) == ("ok", truth_, True)
    assert r["outcome_class"] != "answer = other"
    r = score(probe, '{"violated": []}')
    assert (r["parsed"], r["correct"]) == ("NONE", False)
    assert "VERIFY-MISREAD (source = PERCEPTION-NOISE)" in r["members_matched"]
    col = next(it.to_json() for it in items if it.cell.startswith("COL/") and it.ground_truth["colourable"])
    ex = col["ground_truth"]["example"]
    edges = [f"{u}-{v}" for u, v in col["instance"]["graph"]["edges"]]
    text = '{"possible": true, "colouring": ' + str(ex).replace("'", '"') + ', "edges": ' + str(edges[1:]).replace("'", '"') + "}"
    r = score(col, text)
    assert (r["category"], r["correct"]) == ("ok", True)
    echo = df_e6.parse_echo(col, text, ex)
    assert echo["missing"] == ["-".join(sorted(edges[0].split("-")))] and echo["invented"] == [] and echo["violated"] == []


def test_e6_probe_from_a_model_answer(e4_smoke):
    items, _ = e4_smoke
    src = items[0]
    wrong = src.predictions["POLARITY (C0/A2)"]["answer"]
    probe = df_e6.probe_item(src, wrong)
    assert probe.source_hash == src.content_hash and probe.base_hash == src.base_hash and probe.seed == src.seed
    assert probe.ground_truth["violated"] == ",".join(src.predictions["POLARITY (C0/A2)"]["trace_features"]["falsified"])
