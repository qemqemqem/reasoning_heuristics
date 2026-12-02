"""Unlisted-solution classes and stored solution sets.

Regression (2026-12-02): Qwen3-14B answered B4C4-E6-2b4d08b48f-E6a·uw-early with a proper schedule
that also separates the co-mentioned pair (Law, Drama), which no member lists. That is an unlisted
solution in both EXACT's and ADD-CONSTRAINT's sets, and the scorer stopped on it: the item stored
the class as `_in:EXACT+ADD-CONSTRAINT` (the generator's member order), but the channel the scorer
rebuilds from the item (written with sorted keys) names it `_in:ADD-CONSTRAINT+EXACT`. The stored
sets and sizes were right (EXACT 3, ADD-CONSTRAINT 2, overlap 2).
"""

from __future__ import annotations

import copy
import gzip
import io
import json
from pathlib import Path

import pytest
from evals_helpers import api_response

from reasoning_heuristics.evals.scoring import ResponseView, score_response
from reasoning_heuristics.generators.common import (REGION, SetSpec, channel_from_json, classify_answer, item_channel,
                                                    likelihood_table, witness_channel)
from reasoning_heuristics.hashing import canonical_json
from reasoning_heuristics.heuristics.tasks import load_task
from reasoning_heuristics.schema.item import Item
from reasoning_heuristics.validate import solution_sets
from reasoning_heuristics.validate.checks import stored_classes_differ

ITEMS = Path(__file__).resolve().parents[1] / "data" / "items"
SMOKE_B4E6 = ITEMS / "smoke" / "B4C4_E6_smoke_s1.jsonl.gz"
BASE = "B4C4-E6-2b4d08b48f-E6a"
# Qwen3-14B's final line on E6a·none, ·uw-early and ·uw-late (2026-12-02-smoke-new-qwen3-14b-thinking-high)
QWEN = {"Algebra": 3, "Botany": 2, "Drama": 1, "French": 3, "Geology": 1, "History": 1, "Law": 2, "Logic": 3, "Physics": 3,
        "Poetry": 2, "Politics": 1, "Russian": 2}
QWEN_KEY = "Algebra,French,Logic,Physics|Botany,Law,Poetry,Russian|Drama,Geology,History,Politics"
BOTH = REGION + "ADD-CONSTRAINT+EXACT"
LEGACY = REGION + "EXACT+ADD-CONSTRAINT"  # the spelling the item stored before the fix


def read(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


@pytest.fixture(scope="module")
def b4e6() -> dict[str, dict]:
    return {it["item_id"]: it for it in read(SMOKE_B4E6)}


def score(item: dict, answer: dict) -> dict:
    text = "Day 1 holds Drama, Geology, History and Politics.\n" + json.dumps({"possible": True, "assignment": answer})
    return score_response(item, ResponseView.from_api(api_response(text), max_tokens=32768))


def label_of(item: dict, key: str) -> str:
    return next(lbl for lbl, k in item["extra"]["outcome_classes"].items() if k == key)


def legacy_copy(item: dict) -> dict:
    """The item as it was stored before 2026-12-02: the overlap class in the generator's order."""
    old = copy.deepcopy(item)
    classes = old["extra"]["outcome_classes"]
    lbl = label_of(old, BOTH)
    del classes[lbl]
    classes["answer = unlisted, in EXACT and ADD-CONSTRAINT's solution set (in both sets)"] = LEGACY
    return old


@pytest.mark.parametrize("cell", ["uw-early", "uw-late", "uw-early·graph"])
def test_qwen_answer_scores_as_the_overlap_class(b4e6, cell):
    it = b4e6[f"{BASE}·{cell}"]
    rec = score(it, QWEN)
    assert rec["category"] == "ok"
    assert rec["answer_key"] == QWEN_KEY
    assert it["extra"]["outcome_classes"][rec["outcome_class"]] == BOTH
    assert rec["outcome_class"] == "answer = unlisted, in ADD-CONSTRAINT and EXACT's solution set (in both sets)"
    assert sorted(rec["sets_matched"]) == ["ADD-CONSTRAINT", "EXACT"]
    assert rec["valid"] is True and rec["correct"] is True


def test_qwen_answer_on_the_none_cell(b4e6):
    """With no co-mention ADD-CONSTRAINT's set is EXACT's: one merged class, which never failed."""
    it = b4e6[f"{BASE}·none"]
    rec = score(it, QWEN)
    assert it["extra"]["outcome_classes"][rec["outcome_class"]] == BOTH
    assert rec["outcome_class"] == ("answer = unlisted, in ADD-CONSTRAINT = EXACT's solution set (proper colouring "
                                    "with at most 3 colours)")


def test_the_item_stores_the_classes_its_channel_rebuilds(b4e6):
    it = b4e6[f"{BASE}·uw-early"]
    spec = it["extra"]["channel_spec"]
    assert (spec["set_valued"]["EXACT"]["size"], spec["set_valued"]["ADD-CONSTRAINT"]["size"], spec["overlaps"]) == (
        3, 2, [["ADD-CONSTRAINT", "EXACT", 2]])
    lt = likelihood_table(it["predictions"], item_channel(it))
    assert set(lt.keys) == set(it["extra"]["outcome_classes"].values())
    assert stored_classes_differ(Item.from_json(it)) is None
    assert stored_classes_differ(Item.from_json(legacy_copy(it))) is not None


@pytest.mark.parametrize("cell", ["uw-early", "uw-late", "uw-early·graph"])
def test_items_stored_before_the_fix_still_score(b4e6, cell):
    """Runs scored against their own items (`evals.score --items-at-run-sha`) read the old spelling."""
    old = legacy_copy(b4e6[f"{BASE}·{cell}"])
    rec = score(old, QWEN)
    assert rec["category"] == "ok"
    assert old["extra"]["outcome_classes"][rec["outcome_class"]] == LEGACY
    assert classify_answer(item_channel(old), set(old["extra"]["outcome_classes"].values()), QWEN) == LEGACY


def test_a_missing_class_still_fails_loudly(b4e6):
    """An unlisted solution in sets the item has no class for is an inconsistent item, not "other"."""
    it = b4e6[f"{BASE}·uw-early"]
    keys = set(it["extra"]["outcome_classes"].values()) - {BOTH}
    with pytest.raises(ValueError, match="no outcome class '_in:ADD-CONSTRAINT\\+EXACT'"):
        classify_answer(item_channel(it), keys, QWEN)
    # also when the item has no unlisted-solution class at all
    with pytest.raises(ValueError, match="no outcome class"):
        classify_answer(item_channel(it), {k for k in keys if not k.startswith(REGION)}, QWEN)


def test_region_keys_do_not_depend_on_member_order(b4e6):
    """The generator inserts EXACT before ADD-CONSTRAINT; items are written with sorted keys. The
    class keys and labels must come out the same either way, and after the JSON round trip."""
    it = b4e6[f"{BASE}·uw-early"]
    task = load_task(it["instance"])
    sv = {lbl: SetSpec.from_json(s) for lbl, s in it["extra"]["channel_spec"]["set_valued"].items()}
    tables = []
    for order in (["EXACT", "RANDOM", "ADD-CONSTRAINT"], ["ADD-CONSTRAINT", "EXACT", "RANDOM"]):
        ch = witness_channel("coloring", {lbl: sv[lbl] for lbl in order}, task, values=("IMPOSSIBLE",),
                             overlaps={("ADD-CONSTRAINT", "EXACT"): 2})
        lt = likelihood_table(it["predictions"], ch)
        again = likelihood_table(it["predictions"], channel_from_json(json.loads(canonical_json(ch.to_json())), task))
        assert lt.outcome_classes() == again.outcome_classes()
        tables.append(lt.outcome_classes())
    assert tables[0] == tables[1]
    assert sorted(k for k in tables[0].values() if k.startswith(REGION)) == [BOTH, REGION + "EXACT"]


def test_every_committed_item_stores_the_classes_its_channel_rebuilds():
    """What the scorer computes from an item's channel and what the item stores must agree, key for
    key, on every committed set (the validators check new sets the same way)."""
    files = [f for tier in solution_sets.COMMITTED for f in sorted((ITEMS / tier).glob("*.jsonl.gz"))]
    assert len(files) > 100
    n, bad = 0, []
    for f in files:
        for it in read(f):
            if "channel_spec" not in it["extra"]:
                continue
            stored = set(it["extra"]["outcome_classes"].values())
            rebuilt = set(likelihood_table(it["predictions"], item_channel(it)).keys)
            if stored != rebuilt:
                bad.append((it["item_id"], sorted(stored ^ rebuilt)))
            n += 1
    assert not bad, bad[:5]
    assert n > 7000


def test_solution_sets_recompute_on_the_sets_with_two_solution_sets():
    """The from-scratch check (validate.solution_sets) on the smoke sets whose items carry two solution
    sets. The full run over every committed set is too slow for the suite (docs/GENERATORS.md)."""
    files = [SMOKE_B4E6, ITEMS / "smoke" / "AH_E5_smoke_s1.jsonl.gz"]
    out = io.StringIO()
    assert solution_sets.check_files(files, out=out) == 0, out.getvalue()


def test_solution_set_check_catches_wrong_sets(b4e6):
    it = b4e6[f"{BASE}·uw-early"]
    bad, _, done = solution_sets.check_item(it)
    assert bad == [] and done["sets enumerated"] == 2
    wrong = copy.deepcopy(it)
    wrong["extra"]["channel_spec"]["set_valued"]["ADD-CONSTRAINT"]["size"] = 1
    wrong["extra"]["channel_spec"]["set_valued"]["ADD-CONSTRAINT"]["solution"] = QWEN_KEY
    wrong["extra"]["channel_spec"]["overlaps"] = [["ADD-CONSTRAINT", "EXACT", 1]]
    bad, _, _ = solution_sets.check_item(wrong)
    assert any("ADD-CONSTRAINT: stored size 1 != recomputed 2" in b for b in bad)
    assert any("overlap of ADD-CONSTRAINT and EXACT: stored 1 != recomputed 2" in b for b in bad)
    bad, _, _ = solution_sets.check_item(legacy_copy(it))
    assert bad == [f"unlisted-solution classes: stored {sorted([LEGACY, REGION + 'EXACT'])} != recomputed "
                   f"{sorted([BOTH, REGION + 'EXACT'])}"]
