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
