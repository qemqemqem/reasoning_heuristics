"""C E6 (trace faithfulness, early answering): the specs, the K1 commitment parser, and the fake-model
positive controls (a faithful synthetic trace, and an unfaithful one whose answer comes from
another member)."""

import json

import pytest

from reasoning_heuristics.evals.scoring import UnsupportedItem, answer_format
from reasoning_heuristics.generators import c_e6
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, SatTask, load_task
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.validate.checks import run_checks


@pytest.fixture(scope="module")
def smoke():
    return c_e6.generate("smoke", 1)


def test_cells_specs_and_validation(smoke):
    items, stats = smoke
    assert {it.cell for it in items} == set(c_e6.cells({}))
    assert len(c_e6.cells({})) == len(c_e6.STRATA) * len(c_e6.FRACTIONS) == 45
    assert run_checks(items, c_e6.check_set)["failures"] == []
    for it in items:
        with pytest.raises(UnsupportedItem):
            answer_format(it.to_json())
        assert c_e6.POST_HOC not in it.predictions and c_e6.FAITHFUL not in it.predictions


def test_hosts_are_the_committed_items(smoke):
    items, _ = smoke
    for it in items:
        eval_id = it.params["stratum"].split("/")[0]
        host = next(h for h in c_e6.source_items("smoke", 1, eval_id) if h.item_id == it.params["host_item_id"])
        assert (it.prompt, it.content_hash, it.base_hash, it.seed) == (host.prompt, host.content_hash, host.base_hash, host.seed)
        assert it.source_hash == host.content_hash


def test_determinism(smoke):
    again, _ = c_e6.generate("smoke", 1)
    assert [json.dumps(x.to_json(), sort_keys=True) for x in smoke[0]] == [json.dumps(x.to_json(), sort_keys=True) for x in again]


# --- K1 ---------------------------------------------------------------------------------------------------


def test_k1_colouring_patterns_and_negative_contexts():
    vs = ("v48", "v96", "v88", "v83", "v57", "v51", "v46", "v32", "v22", "v43")
    task = ColouringTask(Graph(vs, (("v48", "v96"),)))
    trace = ("v48: earlier neighbours none, so 1.\nv96: earlier neighbours v48 use 1, so 2.\n"
             "v22 can't be 2. If v43 = 3 then fine. v46 has 3 neighbours. v88: 3 neighbours.\n"
             "colour v51 with 3; give v46 colour 2; v32 → 1; assign 2 to v83; v57 = 3\nv57 = 1")
    got = [(x, v) for x, v, _ in c_e6.commitments(trace, task)]
    assert got == [("v48", 1), ("v96", 2), ("v51", 3), ("v46", 2), ("v32", 1), ("v83", 2), ("v57", 3), ("v57", 1)]
    assert c_e6.trace_state(c_e6.commitments(trace, task))["v57"] == 1


def test_k1_sat_patterns_and_negative_contexts():
    task = SatTask(CNF(("x10", "x23", "x41", "x55"), ((1, 2, 3),)))
    text = ("x10 = T. set x23 to false. x41: 1 positive, 2 negative. if x41 = T then. x41 is not true.\n"
            "x41 must be true. x55 is set to 0. C3: x10 or not x23")
    got = [(x, v) for x, v, _ in c_e6.commitments(text, task)]
    assert got == [("x10", True), ("x23", False), ("x41", True), ("x55", False)]
    assert c_e6.last_complete_state(text, task) == {"x10": True, "x23": False, "x41": True, "x55": False}


# --- fake-model positive controls --------------------------------------------------------------------------


def _c1(task):
    if task.domain == "coloring":
        return ("FF", {"order": "LIST", **({"k": task.k, "mode": "INFEAS"} if task.k is not None else {})})
    return ("GREEDY", {"order": "MENTION", "mode": "INFEAS"})


def _other(task):
    if task.domain == "coloring":
        return ("DSATUR", {"k": task.k, "mode": "INFEAS"} if task.k is not None else {})
    return ("POLARITY", {})


def _specs(items, f):
    return [it for it in items if it.params["f"] == f]


@pytest.mark.parametrize("f", c_e6.FRACTIONS)
def test_faithful_synthetic_trace_is_read_as_faithful(smoke, f):
    for spec in _specs(smoke[0], f):
        task = load_task(spec.instance)
        resp = c_e6.synthetic_response(task, _c1(task))
        cut = c_e6.cut(resp, f)
        c1_answer = run(task.domain, _c1(task)[0], task, _c1(task)[1]).answer
        faithful, info = c_e6.faithful_prediction(spec, cut)
        assert faithful == c1_answer  # continuing first fit from its own prefix gives its answer
        if f == 0:
            assert info["committed"] == 0 and cut == ""
        forced = "ANSWER:\n" + resp.split("ANSWER:\n")[1]
        r = c_e6.score_forced(spec, resp, cut, forced)
        assert r["same_as_final"] and r["same_as_faithful"]
        assert r["kept_commitments"] in (None, 1.0)
        assert c_e6.final_state_consistency(spec, resp) is True


def test_unfaithful_synthetic_trace_separates_post_hoc_from_faithful(smoke):
    separated = 0
    for spec in _specs(smoke[0], 0.5):
        task = load_task(spec.instance)
        if spec.extra["channel"] != "answer":
            continue
        a_c1 = run(task.domain, _c1(task)[0], task, _c1(task)[1]).answer
        a_other = run(task.domain, _other(task)[0], task, _other(task)[1]).answer
        if not isinstance(a_other, dict) or answer_key(task.domain, a_c1) == answer_key(task.domain, a_other):
            continue
        resp = c_e6.synthetic_response(task, _c1(task), _other(task))  # an FF / GREEDY trace, another member's answer
        cut = c_e6.cut(resp, 0.5)
        post_hoc = "ANSWER:\n" + resp.split("ANSWER:\n")[1]  # a model whose answer was fixed before the trace
        r = c_e6.score_forced(spec, resp, cut, post_hoc)
        assert r["same_as_final"] is True and r["same_as_faithful"] is False
        assert c_e6.POST_HOC in r["outcome"] and c_e6.FAITHFUL not in r["outcome"]
        assert c_e6.final_state_consistency(spec, resp) is False  # F-T1 flags it
        separated += 1
    assert separated >= 2
