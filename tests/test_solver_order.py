"""analysis/solver_order.py (C E7, exploratory) on fabricated responses to the committed C E7 dev items: each fake model
answers first fit in one rule's order, so every share and index has a known value."""

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "analysis"))

import solver_order as SO  # noqa: E402

from reasoning_heuristics.heuristics.answers import colouring_key  # noqa: E402

DEV = REPO / "data" / "items" / "dev" / "C_E7_dev_s1.jsonl.gz"
DRAWS = 4000


@pytest.fixture(scope="module")
def items():
    return SO.load_items(DEV)


def colouring(classes):
    return {v: i + 1 for i, cls in enumerate(classes) for v in cls}


def writing(it, s):  # first fit in the order the answer is written in
    return it["params"]["answer_order"]


def listing(it, s):  # first fit in the order the vertices are listed in
    return it["params"]["listing_order"]


def last_list(it, s):  # first fit in the last vertex list of the prompt: the answer line, unless it comes first
    return it["params"]["listing_order"] if it["params"]["answer_line"] == "first" else it["params"]["answer_order"]


def write_run(root, name, items, rule, traces=False, samples=(0, 1)):
    """A run directory with scored (and raw) records of a fake model; rule(item, sample) names the order whose first fit
    it answers, or None for a parse failure. Its reasoning trace, if asked for, colours the vertices in that order."""
    d = root / name
    d.mkdir(parents=True)
    scored, raw = [], []
    for it in items.values():
        for s in samples:
            name = rule(it, s)
            if name is None:
                scored.append({"item_id": it["item_id"], "sample": s, "category": "parse_fail", "parsed": None,
                               "correct": None, "flags": []})
                continue
            col = colouring(it["params"]["fingerprints"][name])
            in_order = it["params"]["answer_line"] == "last"  # the fake model writes s6's answer in the listing order
            scored.append({"item_id": it["item_id"], "sample": s, "category": "ok", "parsed": col,
                           "answer_key": colouring_key(col), "correct": len(set(col.values())) == it["ground_truth"]["chromatic_number"],
                           "flags": [] if in_order else [SO.ORDER_FLAG]})
            order = it["params"]["orders"][name]
            text = "\n".join(f"{v}: {col[v]}" for v in order)
            raw.append({"item_id": it["item_id"], "sample": s,
                        "response": {"choices": [{"message": {"reasoning": text, "content": "ANSWER:\n" + text}}]}})
    with gzip.open(d / "scored.jsonl.gz", "wt", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in scored)
    if traces:
        with gzip.open(d / "raw.jsonl.gz", "wt", encoding="utf-8") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in raw)
    return d


def analyse(tmp_path, items, rule, traces=False, samples=(0, 1)):
    d = write_run(tmp_path, "fake", items, rule, traces, samples)
    return SO.build(DEV, {"fake": d}, traces=traces, draws=DRAWS)["by_setting"]["fake"]


def est(block, name):
    return block["indices"][name]["estimate"]


def test_items_have_both_strata(items):
    bases = SO.bases_of(items)
    assert len(bases) == 10 and sorted(v["stratum"] for v in bases.values()) == ["BOTH-OPT"] * 5 + ["GAP"] * 5


def test_writing_order_model(tmp_path, items):
    res = analyse(tmp_path, items, writing, traces=True)
    a = res["by_stratum"]["all"]
    for name in ("S-DSATUR", "S-LF", "S-RAND", "S-ANSWER", "S-FIRST"):
        assert est(a, name) == 2.0, name
        assert a["indices"][name]["p_up"] < 0.01 and a["indices"][name]["p_down"] == 1.0
    assert est(a, "S-LISTING") == 0.0 and est(a, "POSITION") == 0.0
    assert a["indices"]["S-LISTING"]["p_up"] == 1.0
    # every response is first fit in its own answer order; on s5 that is P_L
    for c, t in a["copies"].items():
        assert t["equals"]["FF-OUT"] == t["responses"] == 20 and t["missing"] == 0
    assert a["copies"]["s2-ANS-DSATUR"]["equals"]["dsatur"] == 20 and a["copies"]["s5-RELIST-DSATUR"]["equals"]["listing"] == 20
    assert a["copies"]["s6-ANS-DSATUR-FIRST"]["in_order"] == 0 and a["copies"]["s2-ANS-DSATUR"]["in_order"] == 20
    # accuracy: on GAP bases DSATUR is optimal and first fit in pi_L is not
    gap, both = res["by_stratum"]["GAP"], res["by_stratum"]["BOTH-OPT"]
    assert est(gap, "ACC-s2") == 1.0 and est(gap, "ACC-s6") == 1.0 and est(gap, "ACC-s5") == 0.0
    assert est(both, "ACC-s2") == 0.0 and gap["copies"]["s1-LIST"]["correct"] == 0 and both["copies"]["s1-LIST"]["correct"] == 10
    # the traces colour in the answer order
    for c, t in a["copies"].items():
        assert t["traces"] == 20 and t["first_pass_follows"]["answer order"] == 20
        assert t["first_pass_follows"]["listing"] == (20 if c == "s1-LIST" else 0)


def test_listing_order_model(tmp_path, items):
    a = analyse(tmp_path, items, listing)["by_stratum"]["all"]
    assert est(a, "S-LISTING") == 2.0 and a["indices"]["S-LISTING"]["p_up"] < 0.01
    for name in ("S-DSATUR", "S-LF", "S-RAND", "S-ANSWER", "S-FIRST", "POSITION"):
        assert est(a, name) == 0.0, name
    assert a["copies"]["s5-RELIST-DSATUR"]["equals"]["dsatur"] == 20 == a["copies"]["s5-RELIST-DSATUR"]["equals"]["FF-LIST"]


def test_last_list_model(tmp_path, items):
    a = analyse(tmp_path, items, last_list)["by_stratum"]["all"]
    assert est(a, "S-DSATUR") == 2.0 and est(a, "S-FIRST") == 0.0 and est(a, "S-LISTING") == 0.0
    assert est(a, "POSITION") == 2.0 and a["indices"]["POSITION"]["p_up"] < 0.01


def test_order_free_model_and_parse_failures(tmp_path, items):
    a = analyse(tmp_path, items, lambda it, s: "dsatur")["by_stratum"]["all"]
    for name, v in a["indices"].items():
        assert v["estimate"] == 0.0 and v["p_up"] == 1.0 and v["p_down"] == 1.0, name
    # a failed response equals nothing: the listing model failing on s2 loses P_L there (index 1, not 0)
    b = analyse(tmp_path / "b", items, lambda it, s: None if it["params"]["copy"] == "s2-ANS-DSATUR" else listing(it, s))
    blk = b["by_stratum"]["all"]
    assert est(blk, "S-DSATUR") == 1.0 and blk["copies"]["s2-ANS-DSATUR"]["ok"] == 0


def test_one_sample_and_missing_responses(tmp_path, items):
    res = analyse(tmp_path, items, writing, samples=(0,))
    assert res["samples"] == [0] and res["missing_responses"] == 0 and est(res["by_stratum"]["all"], "S-DSATUR") == 2.0


def test_permutation_pvalues():
    rng = np.random.default_rng(0)
    p_up, p_down = SO.perm_pvalues(np.array([[1.0, -1.0]] * 10), rng, 20000)
    assert abs(p_up - 2 ** -10) < 0.001 and p_down == 1.0
    p_up, _ = SO.perm_pvalues(np.array([[1.0, -1.0]]), rng, 20000)
    assert 0.47 < p_up < 0.53
    assert all(np.isnan(SO.perm_pvalues(np.zeros((0, 2)), rng, 10)))


def test_a_run_with_no_records_for_these_items_fails_loudly(tmp_path, items):
    """A run directory that answered other items (or none) is a wrong path, not an empty setting: build stops."""
    d = tmp_path / "other"
    d.mkdir()
    with gzip.open(d / "scored.jsonl.gz", "wt", encoding="utf-8") as fh:
        fh.write(json.dumps({"item_id": "C-E2-not-a-c-e7-item", "sample": 0, "category": "ok", "parsed": None,
                             "correct": None, "flags": []}) + "\n")
    with pytest.raises(SystemExit, match="no scored records"):
        SO.build(DEV, {"wrong": d}, traces=False, draws=10)
