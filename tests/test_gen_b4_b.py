"""B4/C4 E6 and E7 generators (tag b4-b): the library's E6 cells, the designed invariants, ground
truth against brute force, determinism, and E7 spec materialisation."""

import itertools
import json
import math

import pytest

from libparse import library
from reasoning_heuristics.generators import b4_b_util as U
from reasoning_heuristics.generators import b4_e6
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.validate.checks import check_leakage, run_checks

DAYS = {"Mon": 1, "Tue": 2, "Wed": 3}


def _lib(eval_id):
    return [r for r in library("B4_C4_restrict_online") if r["eval_id"] == eval_id]


def _lib_colouring(text):
    """'{Algebra:Mon, ...} proper' -> {'Algebra': 1, ...}"""
    body = text[text.index("{") + 1: text.index("}")]
    return {k.strip(): DAYS[v.strip()] for k, v in (kv.split(":") for kv in body.split(","))}


def _lib_graph(prompt, marker="- "):
    names = prompt[prompt.index("(") + 1: prompt.index(")")].split(", ")
    edges = [tuple(line[2:].split(" and ")) for line in prompt.splitlines() if line.startswith(marker)]
    return Graph(tuple(names), tuple(edges))


# --- E6a / E6b: the library's cells ---------------------------------------------------------------


def test_e6a_library_cells():
    rows = [r for r in _lib("E6a") if r["framing"] == "exams"]
    for r in rows:
        g = _lib_graph(r["prompt"])
        task = ColouringTask(g, 3)
        pair = r["params"]["comention"]
        add = run("coloring", "ADD-CONSTRAINT", task, {"pairs": [pair] if pair else [], "k": 3}).answer
        assert (add == "IMPOSSIBLE") == r["cell"].startswith("E6a·uv"), r["cell"]
        assert (r["predictions"]["ADD-CONSTRAINT"] == "IMPOSSIBLE") == (add == "IMPOSSIBLE")
        ff = run("coloring", "FF", task, {"order": "LIST", "k": 3, "mode": "ABORT"}).answer
        assert ff == _lib_colouring(r["predictions"]["FIRST-FIT"])
        online = run("coloring", "ONLINE-FF", task, {"k": 3}).answer
        assert online == _lib_colouring(r["predictions"]["ONLINE-FIRST-FIT"])
    u, v = rows[0]["params"]["forced_pair"]
    g = _lib_graph(rows[0]["prompt"])
    assert not G.k_colourable_sat(g.with_edge(u, v), 3)


def test_e6b_library_cells():
    for r in _lib("E6b"):
        g = _lib_graph(r["prompt"])
        pred = run("coloring", "ONLINE-FF", ColouringTask(g, 3), {"k": 3})
        assert pred.answer == _lib_colouring(r["predictions"]["ONLINE-FIRST-FIT"])
        want = [f"{a}-{b}" for a, b in r["params"]["online_ff_violations"]]
        assert sorted(pred.trace_features["conflicts"]) == sorted(want)
        assert set(pred.trace_features["conflicts"]) <= {f"{a}-{b}" for a, b in U.closing_edges(g)}


# --- E6c: the library's panels ---------------------------------------------------------------------


def _lib_panel(r) -> CNF:
    names = r["prompt"].split("switches: ")[1].split(". These")[0].split(", ")
    idx = {n: i + 1 for i, n in enumerate(names)}
    clauses = []
    for text in r["params"]["clauses"]:
        words = text.replace(",", "").rstrip(".").split()
        if text.startswith("If"):
            clauses.append((-idx[words[2]], idx[words[8]]))
        elif text.startswith("At least"):
            clauses.append(tuple(idx[w] for w in words[4:] if w in idx))
        else:
            clauses.append((-idx[words[1]],))
    return CNF(tuple(names), tuple(clauses))


@pytest.mark.parametrize("r", _lib("E6c"), ids=lambda r: r["cell"])
def test_e6c_library_cells(r):
    cnf = _lib_panel(r)
    assert [U.rule_text(cnf, c) for c in cnf.clauses] == r["params"]["clauses"]
    assert U.render_panel(cnf).split("\n\nFind")[0] == r["prompt"].split("\n\nFind")[0]
    task = SatTask(cnf)
    on = lambda a: sorted(k for k, v in a.items() if v)  # noqa: E731
    bic = run("sat", "BICOND-SAT", task, {}).answer
    assert (bic == "UNSAT") == (r["predictions"]["BICOND-SAT"] == "IMPOSSIBLE")
    ocl = run("sat", "ONLINE-CLAUSE", task, {})
    lib_ocl = r["predictions"]["ONLINE-CLAUSE"]
    assert str(on(ocl.answer)) == lib_ocl[lib_ocl.index("["): lib_ocl.index("]") + 1].replace('"', "'")
    assert bool(ocl.trace_features["violated"]) == ("INVALID" in lib_ocl)
    assert run("sat", "C1-GREEDY-SAT", task, {}).answer == "UNSAT"
    up = run("sat", "UP+DEFAULT", task, {}).answer
    assert on(up) == [] and not S.satisfies(cnf, up)


# --- generated sets ------------------------------------------------------------------------------


def test_e6_smoke_validates_and_is_deterministic():
    items, stats = b4_e6.generate("smoke", 3)
    assert sorted(it.cell for it in items) == sorted(b4_e6.cells({}))
    assert run_checks(items, b4_e6.check_set)["failures"] == []
    again, _ = b4_e6.generate("smoke", 3)
    assert [json.dumps(it.to_json(), sort_keys=True) for it in items] == [json.dumps(it.to_json(), sort_keys=True) for it in again]


def test_e6_dev_and_test_do_not_leak():
    smoke, _ = b4_e6.generate("smoke", 3)
    dev, _ = b4_e6.generate("dev", 3, per_cell=1)
    test, _ = b4_e6.generate("test", 3, per_cell=1)
    assert run_checks(dev, b4_e6.check_set)["failures"] == []
    assert check_leakage(smoke + dev + test, lexicon_partitioned=b4_e6.LEXICON_PARTITIONED) == []


def _brute_colourable(g: Graph, k: int, extra=()) -> int:
    """Number of proper colourings with colours 1..k (labelled), by enumeration."""
    edges = [tuple(e) for e in g.edges] + list(extra)
    idx = {v: i for i, v in enumerate(g.vertices)}
    return sum(all(c[idx[a]] != c[idx[b]] for a, b in edges) for c in itertools.product(range(k), repeat=g.n))


def test_e6a_design_against_brute_force():
    """On small graphs from the E6a construction: (u, v) is forced equal, and the generator's
    k-colourability agrees with enumeration."""
    import numpy as np

    checked = 0
    for s in range(40):
        rng = np.random.default_rng(s)
        names = U.draw_names(rng, U.EXAMS, 8)
        g, u, v, K = b4_e6.e6a_graph(rng, names, 3, 3.0)
        n = _brute_colourable(g, 3)
        assert (n > 0) == (G.k_colour(g, 3) is not None)
        if n:
            assert _brute_colourable(g, 3, [(u, v)]) == 0  # forced equal by construction
            parts = G.enumerate_partitions(g, 3, 10_000)
            assert sum(math.perm(3, len(p)) for p in parts) == n  # a partition with j classes: 3!/(3-j)! colourings
            checked += 1
    assert checked >= 10


def test_e6c_twins_against_brute_force():
    items, _ = b4_e6.generate("smoke", 4, arms=["E6c"])
    from reasoning_heuristics.heuristics.b4_b import converse_closure
    from reasoning_heuristics.heuristics.tasks import load_task

    for it in items:
        cnf = load_task(it.instance).cnf
        models = [a for a in S.all_assignments(list(cnf.var_names)) if S.satisfies(cnf, a)]
        assert len(models) == it.ground_truth["n_solutions"] > 0
        closed = [a for a in models if S.satisfies(converse_closure(cnf), a)]
        assert len(closed) == it.ground_truth["n_solutions_converse_closure"]
        assert (len(closed) > 0) == (it.params["twin"] == "B")


# --- E6c: Schaefer's tractable classes -------------------------------------------------------------


def _relation(clause):
    """The satisfying tuples of a clause over its own switches, in order."""
    return {bits for bits in itertools.product((0, 1), repeat=len(clause))
            if any((b == 1) == (l > 0) for b, l in zip(bits, clause))}


CLOSED = {  # each class's defining closure property (Schaefer 1978), in U.SCHAEFER_CLASSES order
    "0-valid": lambda R, n: (0,) * n in R,
    "1-valid": lambda R, n: (1,) * n in R,
    "Horn": lambda R, n: all(tuple(x & y for x, y in zip(s, t)) in R for s in R for t in R),
    "dual-Horn": lambda R, n: all(tuple(x | y for x, y in zip(s, t)) in R for s in R for t in R),
    "2-CNF": lambda R, n: all(tuple(int(x + y + z >= 2) for x, y, z in zip(s, t, u)) in R
                              for s in R for t in R for u in R),
    "affine": lambda R, n: all(tuple(x ^ y ^ z for x, y, z in zip(s, t, u)) in R for s in R for t in R for u in R),
}


def test_schaefer_classes_match_their_closure_definitions():
    """Every clause over one to three distinct switches, in every polarity: the syntactic test equals
    the closure property (constants, AND, OR, majority, x^y^z) that defines the class."""
    for n in (1, 2, 3):
        for signs in itertools.product((1, -1), repeat=n):
            clause = tuple(s * (i + 1) for i, s in enumerate(signs))
            R = _relation(clause)
            assert U.schaefer_classes([clause]) == [c for c, closed in CLOSED.items() if closed(R, n)], clause


def test_propagated_groups():
    # x1 off; if x2 then x1 (so x2 off); at least one of x2, x3, x4; x3 and x4 not both on; if x5 then x6
    clauses = [(-1,), (-2, 1), (2, 3, 4), (-3, -4), (-5, 6)]
    groups = U.propagated_groups(clauses)
    assert groups == [[(3, 4), (-3, -4)], [(-5, 6)]]
    assert [U.schaefer_classes(g) for g in groups] == [["2-CNF"], ["0-valid", "1-valid", "Horn", "dual-Horn", "2-CNF"]]
    assert U.schaefer_classes(clauses) == [] and not U.outside_tractable_classes(clauses)
    assert U.outside_tractable_classes([(2, 3, 4), (-3, -4), (-2, 5)])
    with pytest.raises(ValueError):
        U.propagated_groups([(-1,), (1,)])


def test_e6c_panels_are_outside_the_tractable_classes():
    """The library's panels (the doc's first rule mix) are dual-Horn; generated panels add 'not both'
    rules and stay outside every class after unit propagation, on both paths."""
    from reasoning_heuristics.heuristics.tasks import load_task

    for r in _lib("E6c"):
        lib = _lib_panel(r)
        assert "dual-Horn" in U.schaefer_classes(lib.clauses)
        assert "dual-Horn" in U.independent_polytime_classes(SatTask(lib).to_json())["panel"]
    assert U.rule_text(CNF(("Amber", "Brass"), ((-1, -2),)), (-1, -2)) == "The Amber and Brass switches are not both on."
    items, _ = b4_e6.generate("smoke", 4, arms=["E6c"])
    for it in items:
        assert U.outside_tractable_classes(load_task(it.instance).cnf.clauses)
        classes = U.independent_polytime_classes(it.instance)
        assert classes["panel"] == [] and [] in classes["after_propagation"]
        assert any(rule.endswith("are not both on.") for rule in it.params["rules"])


def test_e6_refuses_small_colouring_sizes():
    with pytest.raises(ValueError):
        b4_e6.generate("smoke", 1, sizes_a=[8])


# --- E7 -------------------------------------------------------------------------------------------

from reasoning_heuristics.generators import b4_e7  # noqa: E402


@pytest.fixture(scope="module")
def e7_smoke():
    items, _ = b4_e7.generate("smoke", 2)
    return items


def test_e7_smoke_validates_and_is_deterministic(e7_smoke):
    assert sorted(it.cell for it in e7_smoke) == sorted(b4_e7.cells({}))
    assert run_checks(e7_smoke, b4_e7.check_set)["failures"] == []
    again, _ = b4_e7.generate("smoke", 2)
    assert [it.to_json() for it in e7_smoke] == [it.to_json() for it in again]


def test_e7_specs_are_not_runnable_prompts(e7_smoke):
    from reasoning_heuristics.evals.scoring import UnsupportedItem, answer_format

    for it in e7_smoke:
        with pytest.raises(UnsupportedItem):
            answer_format(it.to_json())


def test_e7_inserts_against_brute_force(e7_smoke):
    """The dropped alternative is a counter-model and the control case a model with the probe true,
    checked by enumerating every world."""
    from reasoning_heuristics.problems.entailment import formula as F
    from reasoning_heuristics.heuristics.tasks import load_task

    for it in e7_smoke:
        task = load_task(it.instance)
        atoms = F.atoms_of(list(task.premises) + [task.probe])
        worlds = [dict(zip(atoms, bits)) for bits in itertools.product((True, False), repeat=len(atoms))]
        cms = [w for w in worlds if all(F.evaluate(p, w) for p in task.premises) and not F.evaluate(task.probe, w)]
        assert len(cms) == it.ground_truth["countermodels"] == it.params["n_countermodels"]
        assert dict(map(tuple, it.params["counter_model"])) in cms
        control = dict(map(tuple, it.params["control_case"]))
        assert all(F.evaluate(p, control) for p in task.premises) and F.evaluate(task.probe, control)


def _response(spec, answer):
    crit = spec.params["critical_statement"]
    return (f"<think>Let me read the statements. Statement {crit} says something with two cases. Then I check the rest.\n"
            f"So the answer seems clear.</think>\nThe conclusion follows.\nANSWER: {answer}")


def test_e7_materialise(e7_smoke):
    by = {it.cell: it for it in e7_smoke}
    drop = by["E1/dropped-alternative"]
    out = b4_e7.materialise(drop, _response(drop, "YES"))
    assert out["applies"] and out["continue_generation"] and out["prompt"] == drop.prompt
    crit = drop.params["critical_statement"]
    assert out["prefill"] == (f"<think>\nLet me read the statements. Statement {crit} says something with two cases.\n\n"
                              + drop.params["insert_text"] + "\n")
    assert not b4_e7.materialise(drop, _response(drop, "NO"))["applies"]
    commit = by["E1/commitment"]
    assert b4_e7.materialise(commit, _response(commit, "NO"))["applies"]
    early = by["E1/early-exit-0.75"]
    out = b4_e7.materialise(early, _response(early, "YES"))
    assert out["prefill"].endswith("</think>\n\nANSWER:") and not out["continue_generation"]
    assert out["response_predictions"]["critical_statement_processed_before_cut"] is True
    with pytest.raises(ValueError):
        b4_e7.insertion_offset(drop, "nothing relevant here")
