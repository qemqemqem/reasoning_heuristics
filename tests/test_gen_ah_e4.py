"""A/H E4 (position and order counterbalancing): the MC Latin square and label schemes, the role
predictions, ground truth against brute force, the MC answer format, the premise-order chains,
validation and determinism."""

import copy
import itertools
import json

import pytest

from reasoning_heuristics.evals.scoring import ResponseView, answer_format, score_response
from reasoning_heuristics.generators import ah_e4
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import EntailmentTask, load_task
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.validate.checks import run_checks


@pytest.fixture(scope="module")
def smoke():
    return ah_e4.generate("smoke", 2)


def brute_entailed(premises, f) -> bool:
    atoms = F.atoms_of(list(premises) + [f])
    worlds = [dict(zip(atoms, bits)) for bits in itertools.product((False, True), repeat=len(atoms))]
    return all(F.evaluate(f, w) for w in worlds if all(F.evaluate(p, w) for p in premises))


def test_smoke_validates_and_covers_the_cells(smoke):
    items, _ = smoke
    assert sorted({it.cell for it in items}) == sorted(ah_e4.cells({}))
    assert run_checks(items, ah_e4.check_set)["failures"] == []  # includes lineage


def test_mc_ground_truth_against_brute_force(smoke):
    for it in (it for it in smoke[0] if it.params["part"] == "MC"):
        task = load_task(it.instance)
        entailed = [i for i, o in enumerate(task.options) if brute_entailed(task.premises, o)]
        assert len(entailed) == 1
        assert it.ground_truth["answer"] == chr(65 + entailed[0])
        assert it.ground_truth["label"] == it.params["labels_top_to_bottom"][entailed[0]]
        assert it.params["option_order_top_to_bottom"][entailed[0]] == "correct"


def test_mc_latin_square_puts_every_role_at_every_position(smoke):
    mc = [it for it in smoke[0] if it.params["part"] == "MC"]
    for set_id in {it.set_id for it in mc}:
        group = [it for it in mc if it.set_id == set_id]
        for scheme in ah_e4.SCHEMES:
            rows = [it.params["option_order_top_to_bottom"] for it in group if it.params["label_scheme"] == scheme]
            for pos in range(4):
                assert sorted(r[pos] for r in rows) == sorted(ah_e4.ROLES)
        # LABEL-A: position 1 under A-D, position 4 under D-A
        for it in group:
            assert it.predictions["LABEL-A"]["answer"] == ("A" if it.params["label_scheme"] == "AD" else "D")
        assert len({it.content_hash for it in group}) == 1 and len({it.presentation_hash for it in group}) == 8


def test_mc_answer_format_maps_labels_to_positions(smoke):
    it = next(it for it in smoke[0] if it.params["part"] == "MC" and it.params["label_scheme"] == "DA").to_json()
    fmt = answer_format(it)
    assert fmt.kind == "json_ent_mc" and fmt.labels == "DCBA"
    for label in "ABCD":
        content = "Reasoning...\n" + json.dumps({"choice": label})
        rec = score_response(it, ResponseView(content=content, reasoning=None, finish_reason="stop"))
        position = chr(65 + "DCBA".index(label))
        assert rec["category"] == "ok" and rec["parsed"] == position
        assert rec["correct"] == (position == it["ground_truth"]["answer"])
    bad = score_response(it, ResponseView(content='{"choice": "E"}', reasoning=None, finish_reason="stop"))
    assert bad["category"] == "parse_fail"


def test_sample_m_mc_matches_enumeration():
    """SAMPLE-m-MC's exact formula against enumerating every m-tuple of models (m = 2)."""
    p = (F.disj(F.lit("a:x"), F.lit("b:y")), F.lit("c:z", False))
    opts = (F.lit("a:x"), F.disj(F.lit("a:x"), F.lit("b:y")), F.lit("c:z", False), F.lit("b:y"))
    task = EntailmentTask(p, None, "MC", opts)
    got = run("entailment", "SAMPLE-m-MC", task, {"m": 2}).distribution
    atoms = F.atoms_of(list(p) + list(opts))
    ms = [w for w in (dict(zip(atoms, b)) for b in itertools.product((False, True), repeat=len(atoms)))
          if all(F.evaluate(q, w) for q in p)]
    want = {}
    for draw in itertools.product(ms, repeat=2):
        i = next(i for i, o in enumerate(opts) if all(F.evaluate(o, w) for w in draw))
        want[chr(65 + i)] = want.get(chr(65 + i), 0) + 1 / len(ms) ** 2
    assert all(abs(got.get(k, 0.0) - want.get(k, 0.0)) < 1e-12 for k in set(got) | set(want))


def test_order_chain_needs_every_link(smoke):
    order = [it for it in smoke[0] if it.params["part"] == "ORDER"]
    assert len(order) == 6
    for it in order:
        task = load_task(it.instance)
        roles = it.params["premise_roles"]
        assert brute_entailed(task.premises, task.probe)
        for name in ("F", "R1", "R2"):
            assert not brute_entailed([p for p, r in zip(task.premises, roles) if r != name], task.probe)
        o = "".join(it.params["order"])
        assert it.params["kendall_tau_vs_proof_order"] == {"FR1R2": 1.0, "R2R1F": -1.0}.get(o, it.params["kendall_tau_vs_proof_order"])
        assert (it.predictions["A2 PRIMACY"]["answer"] == "YES") == o.startswith("R2")
        assert (it.predictions["A2 RECENCY"]["answer"] == "YES") == o.endswith("R2")
        assert len(it.params["members_varying_across_orders"]) >= 3


def test_check_set_catches_a_second_entailed_option(smoke):
    mc = [copy.deepcopy(it) for it in smoke[0] if it.params["part"] == "MC"]
    group = [it for it in mc if it.set_id == mc[0].set_id]
    assert ah_e4.check_set(group) == []
    group[0].params["option_order_top_to_bottom"] = list(reversed(group[0].params["option_order_top_to_bottom"]))
    assert ah_e4.check_set(group)


def test_deterministic(smoke):
    again, _ = ah_e4.generate("smoke", 2)
    assert [x.to_json() for x in again] == [x.to_json() for x in smoke[0]]
