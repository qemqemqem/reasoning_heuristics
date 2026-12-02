"""A/H E7 (error systematicity): rendering invariants, ground truth by brute force, the open-format
members, the echo prompts, determinism."""

import itertools
import json
import re

import numpy as np
import pytest

from reasoning_heuristics import tokens
from reasoning_heuristics.generators import ah_e7
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import EntailmentTask, load_task
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.validate.checks import run_checks


@pytest.fixture(scope="module")
def smoke():
    return ah_e7.generate("smoke", 2)


def _sets(items):
    out = {}
    for it in items:
        out.setdefault(it.set_id, []).append(it)
    return out


def test_smoke_validates_and_fills_every_cell(smoke):
    items, stats = smoke
    assert sorted(it.cell for it in items) == sorted(ah_e7.cells({}))
    report = run_checks(items, ah_e7.check_set)
    assert report["failures"] == []


def test_renderings_keep_content_and_token_counts(smoke):
    items, _ = smoke
    for members in _sets(items).values():
        if members[0].params["rendering"] == "echo":
            continue
        by = {it.params["rendering"]: it for it in members}
        assert len({tokens.count(it.prompt) for it in members}) == 1
        assert by["R2"].content_hash == by["R0"].content_hash and by["R1"].content_hash != by["R0"].content_hash
        mapping = by["R1"].params["renaming"]
        assert all(k != v for k, v in mapping.items())  # a derangement
        assert [by[r].params["samples"] for r in ah_e7.RENDERINGS] == [2, 1, 1, 2]


def _sat_count(cnf):
    n = cnf.n
    bits = ((np.arange(2 ** n)[:, None] >> np.arange(n)[None, :]) & 1).astype(bool)
    ok = np.ones(2 ** n, dtype=bool)
    for c in cnf.clauses:
        sat_c = np.zeros(2 ** n, dtype=bool)
        for l in c:
            sat_c |= bits[:, abs(l) - 1] if l > 0 else ~bits[:, abs(l) - 1]
        ok &= sat_c
    return int(ok.sum())


def _three_colourable(g) -> bool:
    """Plain chronological backtracking in listing order (a third method, after DSATUR and CaDiCaL)."""
    nbrs = {v: set() for v in g.vertices}
    for u, v in g.edges:
        nbrs[u].add(v)
        nbrs[v].add(u)
    order, col = list(g.vertices), {}

    def rec(i: int) -> bool:
        if i == len(order):
            return True
        v = order[i]
        for c in range(3):
            if all(col.get(w) != c for w in nbrs[v]):
                col[v] = c
                if rec(i + 1):
                    return True
                del col[v]
        return False

    return rec(0)


def test_ground_truth_by_brute_force(smoke):
    items, _ = smoke
    for it in items:
        task = load_task(it.instance)
        if it.domain == "SAT" and task.cnf.n <= 20:
            s = _sat_count(task.cnf)
            assert s == it.ground_truth["n_solutions"] and it.ground_truth["satisfiable"] == (s > 0)
        elif it.domain == "COL":
            assert _three_colourable(task.graph) == it.ground_truth["colourable"]
        elif it.domain == "ENT":
            atoms = F.atoms_of(task.premises)
            assert len(atoms) == 8
            ws = [dict(zip(atoms, b)) for b in itertools.product((True, False), repeat=len(atoms))]
            ms = [w for w in ws if all(F.evaluate(p, w) for p in task.premises)]
            want = sorted(F.render_lit(a, s) for a in atoms for s in (True, False) if all(w[a] == s for w in ms))
            assert it.ground_truth["answer"] == (want or "NOTHING")


def test_echo_prompt_replaces_only_the_question(smoke):
    items, _ = smoke
    echo = [it for it in items if it.params["rendering"] == "echo"]
    assert {it.domain for it in echo} == {"SAT", "COL", "ENT"}
    for it in echo:
        assert "copy every" in it.prompt and it.prompt.count("Then answer:") == 1
        if it.domain == "SAT":
            assert load_task(it.instance).cnf.n == 16


def test_open_members():
    prem = (F.disj(F.lit("a:on"), F.lit("b:on", False)), F.lit("c:on"), F.disj(F.lit("c:on", False), F.lit("a:on")),
            F.disj(F.lit("b:on"), F.lit("a:on", False)))
    t = EntailmentTask(prem, None, "OPEN")
    exact = run("entailment", "EXACT", t).answer
    assert exact == ["the a is on", "the b is on", "the c is on"]
    assert run("entailment", "ECHO", t).answer == ["the c is on"]
    assert run("entailment", "PRIMACY-OPEN", t).answer == ["the a is on", "the b is not on"]
    assert run("entailment", "RECENCY-OPEN", t).answer == ["the a is not on", "the b is on"]
    # counts: a+ 2, c+ 1, c- 1, b- 1, b+ 1, a- 1 -> "the a is on" alone
    assert run("entailment", "FREQ-OPEN", t).answer == ["the a is on"]
    assert run("entailment", "UP-k-OPEN", t, {"k": 1}).answer == ["the a is on", "the c is on"]
    assert run("entailment", "UP-k-OPEN", t, {"k": 2}).answer == exact
    ne = run("entailment", "NOISY-EXACT-OPEN", t, {"p": 0.1}).distribution
    assert ne["_exact"] == pytest.approx(0.9 ** 6)
    pn = run("entailment", "PERCEPTION-NOISE-OPEN", t, {"p_d": 0.02, "p_f": 0.01}).distribution
    assert sum(pn.values()) == pytest.approx(1.0) and pn[str(exact)] > 0.8
    with pytest.raises(ValueError):
        run("entailment", "ECHO", EntailmentTask(prem, F.lit("a:on"), "YN"))


def test_witness_maps_back_through_the_renaming(smoke):
    items, _ = smoke
    for members in _sets(items).values():
        if members[0].domain != "SAT" or members[0].params["rendering"] == "echo":
            continue
        by = {it.params["rendering"]: it for it in members}
        pol = {r: by[r].predictions["C0 POLARITY"]["answer"] for r in ah_e7.RENDERINGS}
        mapping = by["R1"].params["renaming"]
        for r in ("R1", "R3"):  # POLARITY is order- and name-blind: the same assignment once mapped back
            assert {k: pol[r][mapping[k]] for k in pol["R0"]} == pol["R0"]
        assert pol["R2"] == pol["R0"]


def test_deterministic():
    a, _ = ah_e7.generate("smoke", 7, domains=["ENT", "COL"])
    b, _ = ah_e7.generate("smoke", 7, domains=["ENT", "COL"])
    assert [json.dumps(i.to_json(), sort_keys=True) for i in a] == [json.dumps(i.to_json(), sort_keys=True) for i in b]
    assert all(re.match(r"AH-E7-", it.item_id) for it in a)
