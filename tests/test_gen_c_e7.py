"""C E7 (solver-order answer lines): the copies, the solver orders, the strata, and the set checks."""

import copy as cp
import json

import numpy as np
import pytest

from reasoning_heuristics import tokens
from reasoning_heuristics.evals import cost as C
from reasoning_heuristics.evals.models import condition, get_model
from reasoning_heuristics.generators import c_e7, load
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.validate.checks import check_leakage, run_checks


@pytest.fixture(scope="module")
def smoke():
    return c_e7.generate("smoke", 3)


def by_copy(items, stratum):
    return {it.cell.split("/", 1)[1]: it for it in items if it.cell.startswith(stratum + "/")}


def test_registered_cells_and_validation(smoke):
    items, stats = smoke
    assert load("C", "E7") is c_e7
    assert {it.cell for it in items} == set(c_e7.cells({})) and len(items) == 12
    assert run_checks(items, c_e7.check_set)["failures"] == []
    test_items, _ = c_e7.generate("test", 3, per_cell=1)
    assert check_leakage(items + test_items) == []


@pytest.mark.parametrize("seed", range(8))
def test_first_fit_in_the_solver_orders_is_the_solver(seed):
    """First fit in DSATUR's visiting order gives DSATUR's colouring (colour for colour), first fit in degree order
    gives LF's, and DSATUR on the graph relisted in its own visiting order visits the same vertices (s5)."""
    rng = np.random.default_rng(seed)
    g = G.random_gnm([f"v{10 + i}" for i in range(16)], int(rng.integers(32, 39)), rng)
    orders = c_e7.base_orders(g, rng)
    task = ColouringTask(g)
    assert c_e7.first_fit(g, orders["dsatur"]) == run("coloring", "DSATUR", task).answer
    assert c_e7.first_fit(g, orders["lf"]) == run("coloring", "LF", task).answer
    relisted = run("coloring", "DSATUR", ColouringTask(g.relisted(orders["dsatur"])))
    assert relisted.trace_features["commit_order"] == orders["dsatur"]
    assert relisted.answer == run("coloring", "DSATUR", task).answer


def test_copies_follow_the_design(smoke):
    items, _ = smoke
    for stratum in c_e7.STRATA:
        by = by_copy(items, stratum)
        orders = by["s1-LIST"].params["orders"]
        fp = {k: G.partition_of({v: i for i, cls in enumerate(classes) for v in cls})
              for k, classes in by["s1-LIST"].params["fingerprints"].items()}
        assert len(set(fp.values())) == 5
        for c, (listing, answer, line) in c_e7.DESIGN.items():
            task = load_task(by[c].instance)
            assert list(task.graph.vertices) == orders[listing] and list(task.answer_order) == orders[answer]
            assert by[c].prompt.startswith("After the line ANSWER:") == (line == "first")
            pred = {k: G.partition_of(v["answer"]) for k, v in by[c].predictions.items() if isinstance(v["answer"], dict)}
            assert pred["FF-OUT (AR)"] == fp[answer] and pred["FF-LIST"] == fp[listing]
            assert pred["DSATUR"] == fp["dsatur"] and pred["FF-RANDOM-ORDER"] == fp["random"]
        # s1-s4 share every line but the answer line; s6 is s2 with its answer line moved first; one token multiset
        assert len({tuple(by[c].prompt.split("\n")[:-1]) for c in c_e7.COPIES[:4]}) == 1
        s2 = by["s2-ANS-DSATUR"].prompt.split("\n")
        assert by["s6-ANS-DSATUR-FIRST"].prompt.split("\n") == [s2[-1]] + s2[:-1]
        assert len({json.dumps(tokens.multiset(it.prompt), sort_keys=True) for it in by.values()}) == 1
        # s5 swaps s2's two orders
        assert load_task(by["s5-RELIST-DSATUR"].instance).graph.vertices == load_task(by["s2-ANS-DSATUR"].instance).answer_order
        assert load_task(by["s5-RELIST-DSATUR"].instance).answer_order == load_task(by["s2-ANS-DSATUR"].instance).graph.vertices
        # one content: same content hash, lineage from s1
        assert len({it.content_hash for it in by.values()}) == 1
        assert by["s1-LIST"].source_hash is None and {it.source_hash for c, it in by.items() if c != "s1-LIST"} == {by["s1-LIST"].content_hash}


def test_strata(smoke):
    items, _ = smoke
    for it in items:
        chi, cols = it.ground_truth["chromatic_number"], it.params["colours_by_order"]
        assert cols["dsatur"] == chi
        assert (cols["listing"] > chi) == it.cell.startswith("GAP/")


@pytest.mark.parametrize("tamper", ["answer_order", "prediction", "prompt", "stratum"])
def test_check_set_catches_tampering(smoke, tamper):
    items, _ = smoke
    by = by_copy([cp.deepcopy(it) for it in items], "GAP")
    if tamper == "answer_order":  # s3 asks for DSATUR's order instead of LF's
        by["s3-ANS-LF"].instance["answer_order"] = list(by["s2-ANS-DSATUR"].instance["answer_order"])
    elif tamper == "prediction":
        by["s2-ANS-DSATUR"].predictions["FF-OUT (AR)"]["answer"] = by["s2-ANS-DSATUR"].predictions["FF-LIST"]["answer"]
    elif tamper == "prompt":
        by["s4-ANS-RAND"].prompt = by["s4-ANS-RAND"].prompt.replace("Neighbours (one line", "Neighbours (a line")
    else:
        by["s1-LIST"].params["colours_by_order"]["listing"] = by["s1-LIST"].ground_truth["chromatic_number"]
    assert c_e7.check_set(list(by.values()))


def test_edge_list_and_repeat_arms():
    items, _ = c_e7.generate("smoke", 4, serialisation="edge_list_shuffled", repeat_prompt=True)
    assert all("Edges: " in it.prompt and "repeated verbatim" in it.prompt for it in items)
    first = [it for it in items if it.cell.endswith("s6-ANS-DSATUR-FIRST")]
    assert first and all(half.startswith("After the line ANSWER:") for it in first
                         for half in it.prompt.split("\n\nHere is the same problem again, repeated verbatim:\n\n"))
    assert run_checks(items, c_e7.check_set)["failures"] == []


def test_determinism(smoke):
    again, _ = c_e7.generate("smoke", 3)
    assert [json.dumps(x.to_json(), sort_keys=True) for x in smoke[0]] == [json.dumps(x.to_json(), sort_keys=True) for x in again]


def test_dry_run_borrows_c_e1_colouring_tokens(smoke):
    """C E7 has no run of its own: a dry run priced from a pilot run uses that run's C E1 colouring tokens."""
    items, _ = smoke
    item = items[0].to_json()
    cond = condition(get_model("openai/gpt-oss-20b"), "thinking", "low", None, False)
    assert C.kind_of(item) == "COL"
    assert C.assumed_output_tokens(item, cond) == C.OUTPUT_TOKENS[("C", "E7", "COL")][0]
    assert C.assumed_output_tokens(item, cond, {("C", "E1", "COL"): 1422.4}) == 1422
    assert C.assumed_output_tokens(item, cond, {("C", "E1", "COL"): 1422.4, ("C", "E7", "COL"): 900.0}) == 900
    est = C.estimate([item], cond, get_model("openai/gpt-oss-20b").list_price, 2, {("C", "E1", "COL"): 1000.0}, "run-x")
    assert est["output_tokens"] == 2000 and "C E7 COL borrows C E1 COL's" in est["assumptions"]["output_tokens"]
    assert "borrows" in C.format_estimate(est, "t")
