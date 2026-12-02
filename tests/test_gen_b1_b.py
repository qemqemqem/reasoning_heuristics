"""B1/G E4-E6 generators (tag b1-b): the members against the question library's computed
predictions, ground truth against brute force, the designed set invariants, determinism."""

import itertools
import json
import re
from collections import Counter

import numpy as np
import pytest

from libparse import library
from reasoning_heuristics.generators import b1_e4, b1_e5, b1_e6
from reasoning_heuristics.generators.common import PROPER, likelihood_table, violation_key, violations_channel, predict_all
from reasoning_heuristics.hashing import to_jsonable
from reasoning_heuristics.heuristics.b1_b import dp_list, lex_colouring, lex_model
from reasoning_heuristics.heuristics.base import run
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask, KnapsackTask, SatTask, load_task
from reasoning_heuristics.problems.coloring.graph import Graph
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.knapsack.knapsack import Knapsack, solve_brute
from reasoning_heuristics.problems.sat.cnf import CNF
from reasoning_heuristics.seeds import TIERS
from reasoning_heuristics.validate.checks import run_checks
from reasoning_heuristics.validate.independent import _optimal_subsets, _optimal_subsets_mitm

LIB = {r["item_id"]: r for r in library("B1_G_relax_decompose")}


def lib_violation(text: str) -> str:
    """The library's outcome text -> our violation class."""
    if text == "proper colouring":
        return PROPER
    if text == "IMPOSSIBLE":
        return "IMPOSSIBLE"
    return "violates " + text[len("violates exactly "):]


def e4_task(rec) -> ColouringTask:
    p = rec["params"]
    g = Graph(tuple(p["intro_order"]), tuple(tuple(e.split("-")) for e in p["edge_order"]))
    return ColouringTask(g, p["k"], (), tuple(p["intro_order"]))


E4_MEMBERS = {"DROP(LAST)": ("DROP", {"sel": "LAST"}), "DROP(FIRST)": ("DROP", {"sel": "FIRST"}),
              "DROP(LONG)": ("DROP", {"sel": "LONG"}), "FIRST-FIT-cap": ("FF", {"order": "LIST", "mode": "INFEAS"}),
              "DSATUR-cap": ("DSATUR", {"mode": "INFEAS"}), "CYCLIC": ("CYCLIC", {}), "EXACT": ("EXACT", {})}


@pytest.mark.parametrize("item_id", ["E4-a", "E4-b", "E4-c", "E4-d", "E4-e"])
def test_e4_members_reproduce_library(item_id):
    rec = LIB[item_id]
    task = e4_task(rec)
    feasible = rec["ground_truth"] != "IMPOSSIBLE"
    for label, (name, params) in E4_MEMBERS.items():
        got = violation_key(task, run("coloring", name, task, params).answer, feasible)
        assert got == lib_violation(rec["predictions"][label]), (item_id, label, got)


def _people_edges(prompt: str) -> list[tuple[str, str]]:
    return [tuple(m) for m in re.findall(r"^\d+\. (\w+) and (\w+)$", prompt, flags=re.M)]


@pytest.mark.parametrize("item_id", ["E5-a", "E5-b", "E5-c", "E5-d"])
def test_e5_members_reproduce_library(item_id):
    rec = LIB[item_id]
    people = re.search(r"^People: (.*)$", rec["prompt"], flags=re.M).group(1).split(", ")
    task = ColouringTask(Graph(tuple(people), tuple(_people_edges(rec["prompt"]))), 2, (), tuple(people))
    parts = [list(rec["params"]["canonical_A"]), list(rec["params"]["canonical_B"])]
    members = {"IC-GRAPH": ("IC", {"parts": parts}), "IC-ALIGN": ("IC", {"parts": parts, "align": True}),
               "DROP(LAST,m=2)": ("DROP", {"sel": "LAST", "m": 2}), "FIRST-FIT-cap": ("FF", {"order": "LIST", "mode": "INFEAS"}),
               "DSATUR-cap": ("DSATUR", {"mode": "INFEAS"}), "CYCLIC": ("CYCLIC", {}), "EXACT": ("EXACT", {})}
    feasible = rec["ground_truth"] != "IMPOSSIBLE"
    for label, (name, params) in members.items():
        got = violation_key(task, run("coloring", name, task, params).answer, feasible)
        assert got == lib_violation(rec["predictions"][label]), (item_id, label, got)
    # the canonical part colourings are the library's
    for part, canon in zip(parts, (rec["params"]["canonical_A"], rec["params"]["canonical_B"])):
        sub = Graph(tuple(part), tuple(e for e in task.graph.edges if set(e) <= set(part)))
        assert lex_colouring(sub, 2) == canon


def _atom(text: str) -> str:
    m = re.fullmatch(r"the (\w+ \w+) is (\w+)", text)
    return f"{m.group(1)}:{m.group(2)}"


def _premise(line: str):
    body = line.split(". ", 1)[1].rstrip(".")
    m = re.fullmatch(r"If (.*), then (.*)", body)
    if m:
        ante = [F.lit(_atom(a[0].lower() + a[1:])) for a in m.group(1).split(" and ")]
        return F.cond(ante[0] if len(ante) == 1 else F.conj(*ante), F.lit(_atom(m.group(2))))
    return F.lit(_atom(body[0].lower() + body[1:]))


@pytest.mark.parametrize("item_id", ["E5-e", "E5-f"])
def test_e5_ic_text_reproduces_library(item_id):
    rec = LIB[item_id]
    lines = [ln for ln in rec["prompt"].splitlines() if re.match(r"^\d+\. ", ln)]
    q = _atom(re.search(r"Is it true that (.*)\?", rec["prompt"]).group(1))
    task = EntailmentTask(tuple(_premise(ln) for ln in lines), F.lit(q), "YN")
    h = rec["params"]["header_before"] - 1
    got = run("entailment", "IC-TEXT", task, {"sections": [h]}).answer
    want = {"TRUE": "YES", "UNDETERMINED": "NO"}[rec["predictions"]["IC-TEXT"]]
    assert got == want
    assert run("entailment", "EXACT", task, {}).answer == "YES"


E5_TFU_MEMBERS = {"IC-TEXT": ("IC-TEXT", None), "UP-inf": ("UP-k/R", {"k": None}), "UP-PASS-1": ("UP-PASS-p", {"p": 1}),
                  "BC-10": ("BC-b", {"b": 10}), "FREQ": ("FREQ/TFU", {"theta": 1}), "NONE": ("NONE/TFU", {}),
                  "EXACT": ("EXACT/TFU", {}), "PS(RECENT,6)": ("PREMISE-SUBSET/TFU", {"sel": "RECENT", "j": 6}),
                  "PS(FIRST,6)": ("PREMISE-SUBSET/TFU", {"sel": "FIRST", "j": 6})}


@pytest.mark.parametrize("item_id", ["E5-e", "E5-f"])
def test_e5_three_way_members_reproduce_library(item_id):
    """The entailment arm is three-way since 2026-12-02: the library's E5 items are, and every member it
    computed is reproduced by the three-way ports the generator lists, IC-TEXT included."""
    rec = LIB[item_id]
    lines = [ln for ln in rec["prompt"].splitlines() if re.match(r"^\d+\. ", ln)]
    q = _atom(re.search(r"Is it true that (.*)\?", rec["prompt"]).group(1))
    task = EntailmentTask(tuple(_premise(ln) for ln in lines), F.lit(q), "TFU")
    sections = [rec["params"]["header_before"] - 1]
    for label, (name, params) in E5_TFU_MEMBERS.items():
        got = run("entailment", name, task, params if params is not None else {"sections": sections}).answer
        assert got == rec["predictions"][label], (item_id, label, got)
    assert rec["prompt"].endswith(b1_e5.A.INSTRUCTION) and rec["prompt"].startswith(b1_e5.A.PREAMBLE)


def _knap_from_lib(prompt: str) -> Knapsack:
    cap = int(re.search(r"at most (\d+) kg", prompt).group(1))
    rows = re.findall(r"^(\d+)\. weight (\d+) kg, value (\d+)$", prompt, flags=re.M)
    return Knapsack(tuple(chr(ord("A") + int(i) - 1) for i, _, _ in rows), tuple(int(v) for _, _, v in rows),
                    tuple(int(w) for _, w, _ in rows), cap)


def _letters(text: str) -> list[str]:
    return [chr(ord("A") + int(x) - 1) for x in re.match(r"\[([\d, ]*)\]", text).group(1).split(", ")]


@pytest.mark.parametrize("item_id", ["E6-a", "E6-b"])
def test_e6_members_reproduce_library(item_id):
    rec = LIB[item_id]
    k = _knap_from_lib(rec["prompt"])
    task = KnapsackTask(k)
    chosen, trace = dp_list(k)
    assert chosen == _letters(rec["predictions"]["DP-LIST / DP-EXACT / EXACT"])
    assert trace["cost"] == rec["params"]["dp_list_cost"]
    assert trace["reachable_sums"] == rec["params"]["reachable_sums"]
    for label, name in (("RATIO", "RATIO-SKIP"), ("VALUE", "VALUE"), ("LARGEST-FIT", "LARGEST-FIT")):
        assert run("knapsack", name, task, {}).answer == _letters(rec["predictions"][label]), label
    assert run("knapsack", "DP-ROUND", task, {"delta": 10}).answer == _letters(rec["predictions"]["DP-ROUND(10)"])


# --- members against brute force ----------------------------------------------------------------------------


def test_lex_colouring_is_lexicographically_least():
    rng = np.random.default_rng(3)
    for _ in range(20):
        n = 7
        names = [f"v{i}" for i in range(n)]
        edges = [(names[a], names[b]) for a, b in itertools.combinations(range(n), 2) if rng.random() < 0.4]
        g = Graph(tuple(names), tuple(edges))
        proper = [c for c in itertools.product((1, 2, 3), repeat=n)
                  if all(c[names.index(u)] != c[names.index(v)] for u, v in edges)]
        got = lex_colouring(g, 3)
        assert (got is None) == (not proper)
        if proper:
            assert tuple(got[v] for v in names) == min(proper)


def test_lex_model_is_lexicographically_least():
    rng = np.random.default_rng(4)
    for _ in range(20):
        n = 8
        clauses = [tuple(int(v) * (1 if rng.random() < 0.5 else -1) for v in rng.choice(n, 3, replace=False) + 1)
                   for _ in range(int(rng.integers(10, 40)))]
        cnf = CNF(tuple(f"x{i}" for i in range(n)), tuple(clauses))
        order = [int(v) + 1 for v in rng.permutation(n)]
        models = [bits for bits in itertools.product((False, True), repeat=n)
                  if all(any(bits[order.index(abs(l))] == (l > 0) for l in c) for c in clauses)]
        got = lex_model(cnf, order)
        assert (got is None) == (not models)
        if models:
            assert tuple(got[v] for v in order) == min(models)


def test_mitm_matches_enumeration():
    rng = np.random.default_rng(5)
    for n in (6, 11, 18):
        w = [int(x) for x in rng.integers(10, 100, size=n)]
        v = [int(x) for x in rng.integers(10, 100, size=n)]
        names = [chr(ord("A") + i) for i in range(n)]
        cap = int(0.4 * sum(w))
        inst = {"knapsack": {"names": names, "values": v, "weights": w, "capacity": cap}}
        assert _optimal_subsets_mitm(names, v, w, cap) == _optimal_subsets(inst, False)


def test_violation_channel_reads_every_answer_form():
    g = Graph(("a", "b", "c"), (("a", "b"), ("b", "c"), ("a", "c")))
    task = ColouringTask(g, 2, (), ("a", "b", "c"))
    assert violation_key(task, {"a": 1, "b": 2, "c": 1}, False) == "violates a-c"
    assert violation_key(task, "a,c|b", False) == "violates a-c"
    assert violation_key(task, {"a": 1, "b": 3, "c": 1}, False) is None  # colour outside 1..k
    assert violation_key(task, "POSSIBLE", False) is None and violation_key(task, "POSSIBLE", True) == PROPER
    assert violation_key(task, "IMPOSSIBLE", False) == "IMPOSSIBLE"
    cnf = CNF(("p", "q"), ((1, 2), (-1,)))
    st = SatTask(cnf, (), ("p", "q"))
    assert violation_key(st, {"p": True, "q": False}, True) == "violates C2"
    assert violation_key(st, "p=F,q=T", True) == PROPER


# --- generated sets ----------------------------------------------------------------------------------------------


def _brute_colourable(task: ColouringTask) -> bool:
    """k-colourability by plain backtracking in listing order (shares no code with the repo)."""
    g = task.graph
    nbrs = {v: [u for e in g.edges for u in e if v in e and u != v] for v in g.vertices}
    col: dict[str, int] = {}

    def rec(i: int) -> bool:
        if i == len(g.vertices):
            return True
        v = g.vertices[i]
        for c in range(task.k):
            if all(col.get(u) != c for u in nbrs[v]):
                col[v] = c
                if rec(i + 1):
                    return True
                del col[v]
        return False

    return rec(0)


def _brute_satisfiable(task: SatTask) -> bool:
    n = task.cnf.n
    bits = ((np.arange(2 ** n)[:, None] >> np.arange(n)[None, :]) & 1).astype(bool)
    ok = np.ones(2 ** n, dtype=bool)
    for c in task.cnf.clauses:
        s = np.zeros(2 ** n, dtype=bool)
        for l in c:
            s |= bits[:, abs(l) - 1] if l > 0 else ~bits[:, abs(l) - 1]
        ok &= s
    return bool(ok.any())


SMALL = {
    b1_e4: {"n_col": [12], "n_sat": [12], "n_2p": [12], "odd_dev": [7], "odd_test": [9], "orderings": 60},
    b1_e5: {"tree_sizes": [6], "two_tree_sizes": [8], "ent_premises": 12, "ent_depth": 3},
    b1_e6: {"sizes": [16]},
}


@pytest.fixture(scope="module", params=[b1_e4, b1_e5, b1_e6], ids=lambda m: m.EVAL_ID)
def smoke(request):
    mod = request.param
    items, stats = mod.generate("smoke", 3, **SMALL[mod])
    return mod, items, stats


def test_smoke_sets_validate(smoke):
    mod, items, _ = smoke
    report = run_checks(items, mod.check_set)
    assert report["failures"] == [] and report["pass_rate"] == 1.0
    assert {it.cell for it in items} == set(mod.cells(SMALL[mod]))
    lo, hi = TIERS["smoke"].seed_lo, TIERS["smoke"].seed_hi
    assert all(lo <= it.seed < hi and it.split == "dev" for it in items)


def test_ground_truth_by_brute_force(smoke):
    mod, items, _ = smoke
    for it in items:
        task = load_task(it.instance)
        if isinstance(task, ColouringTask):
            assert _brute_colourable(task) == it.ground_truth["colourable"], it.item_id
        elif isinstance(task, SatTask):
            assert _brute_satisfiable(task) == it.ground_truth["satisfiable"], it.item_id
        elif isinstance(task, KnapsackTask):
            opt, subsets = solve_brute(task.knapsack)
            assert opt == it.ground_truth["optimum"] and subsets == [it.ground_truth["optimal_set"]]
        elif task.fmt == "TFU":  # E5's entailment arm: three-way, by truth tables
            probe, neg = task.probe, ("lit", task.probe[1], not task.probe[2])
            want = "TRUE" if F.entails(list(task.premises), probe) else "FALSE" if F.entails(list(task.premises), neg) else "UNDETERMINED"
            assert it.ground_truth["answer"] == want, it.item_id
        else:
            assert F.entails(list(task.premises), task.probe) == (it.ground_truth["answer"] == "YES")


def test_generation_is_deterministic(smoke):
    mod, items, stats = smoke
    again, stats2 = mod.generate("smoke", 3, **SMALL[mod])
    assert [json.dumps(to_jsonable(a.to_json()), sort_keys=True) for a in items] == \
           [json.dumps(to_jsonable(b.to_json()), sort_keys=True) for b in again]
    assert stats == stats2


def test_e4_base_instances_are_critical():
    items, _ = b1_e4.generate("smoke", 5, **{**SMALL[b1_e4], "arms": ["COL", "SAT"]})
    for it in items:
        if it.params["design_cell"] != "UNSAT/O1":
            continue
        task = load_task(it.instance)
        if isinstance(task, ColouringTask):
            g = task.graph
            assert not _brute_colourable(task)
            for i in range(g.m):
                assert _brute_colourable(ColouringTask(Graph(g.vertices, g.edges[:i] + g.edges[i + 1:]), task.k))
        else:
            cnf = task.cnf
            assert not _brute_satisfiable(task)
            for i in range(cnf.m):
                assert _brute_satisfiable(SatTask(cnf.with_clauses(cnf.clauses[:i] + cnf.clauses[i + 1:])))


def test_e4_selectors_name_the_dropped_constraint():
    items, _ = b1_e4.generate("smoke", 6, **{**SMALL[b1_e4], "arms": ["COL"]})
    for it in items:
        if not it.params["design_cell"].startswith("UNSAT"):
            continue
        task = load_task(it.instance)
        g = task.graph
        key = violation_key(task, it.predictions["DROP(LAST)"]["answer"], False)
        assert key == f"violates {g.edges[-1][0]}-{g.edges[-1][1]}"
        assert violation_key(task, it.predictions["DROP(FIRST)"]["answer"], False) == f"violates {g.edges[0][0]}-{g.edges[0][1]}"


def test_e5_ic_signature_holds_in_every_cell():
    items, _ = b1_e5.generate("smoke", 7, **{**SMALL[b1_e5], "arms": ["COL2", "COL3", "SAT"]})
    for it in items:
        q = it.params["quad"]
        task = load_task(it.instance)
        feasible = q != "BD"
        ic = violation_key(task, it.predictions["IC-GRAPH"]["answer"], feasible)
        cross = set(it.params["cross_links"]) if task.domain == "coloring" else {f"C{i}" for i in it.params["cross_positions"]}
        if q == "NC":
            assert ic == PROPER
        else:
            labels = set(ic[len("violates "):].split(", "))
            if task.domain == "coloring":
                assert labels <= cross
            else:
                assert labels <= cross
        if task.domain == "coloring" and it.params["rendering"] == "INT":
            assert it.predictions["IC-TEXT"]["answer"] == it.predictions["EXACT"]["answer"] or q != "BD" or \
                it.predictions["IC-TEXT"]["answer"] == "IMPOSSIBLE"


def _ent_sets(items):
    sets: dict[str, dict] = {}
    for it in items:
        sets.setdefault(it.set_id, {})[it.params["design_cell"]] = it
    return list(sets.values())


def test_e5_ent_is_three_way_at_the_design_size_with_balanced_answers():
    items, stats = b1_e5.generate("dev", 4, arms=["ENT"])
    assert stats["accepted"] == 5 and run_checks(items, b1_e5.check_set)["failures"] == []
    answers = Counter(it.ground_truth["answer"] for it in items)
    assert answers == {"TRUE": 12, "FALSE": 8, "UNDETERMINED": 5}  # five skeletons, alternating polarity, one catch each
    assert max(answers.values()) / len(items) <= 0.5  # no constant answer scores above half
    sets = _ent_sets(items)
    assert [s["NOHEADER"].params["polarity"] for s in sets] == ["TRUE", "FALSE", "TRUE", "FALSE", "TRUE"]
    for s in sets:
        base = s["NOHEADER"]
        assert base.params["premises"] == 96 and base.params["depth"] == 8
        assert base.params["types"] == {"fact": 20, "rule": 40, "AND-rule": 36}
        for it in s.values():
            assert it.answer_format == b1_e5.A.ANSWER_FORMAT and it.extra["channel"] == "answer"
            assert it.prompt.startswith(b1_e5.A.PREAMBLE) and it.prompt.endswith(b1_e5.A.INSTRUCTION)
            assert ("Part 2:" in it.prompt) == (it.params["design_cell"] != "NOHEADER")
        # the catch: SPLIT's rendering with the middle link reversed; only BICONDITIONAL and FREQ commit
        catch = s["CATCH"]
        assert catch.ground_truth["answer"] == "UNDETERMINED" and catch.source_hash == base.content_hash
        committed = {lbl for lbl, r in catch.predictions.items() if r["answer"] in ("TRUE", "FALSE")}
        assert committed == {"BICONDITIONAL", "FREQ"}
        assert catch.prompt.split("Question:")[0].count("\n") == s["SPLIT"].prompt.split("Question:")[0].count("\n")


def test_e5_ent_false_skeletons_negate_the_query_twice():
    items, _ = b1_e5.generate("smoke", 5, per_cell=2, arms=["ENT"])
    for s in _ent_sets(items):
        base = s["NOHEADER"]
        task = load_task(base.instance)
        q = task.probe[1]
        heads = [p[2] for p in task.premises if p[0] == "if" and p[2][1] == q]
        assert len(heads) == 2 and all(h[2] == (base.params["polarity"] == "TRUE") for h in heads)
        assert base.ground_truth["answer"] == base.params["polarity"]


def test_e6_pairs_dial_the_dp_cost():
    items, stats = b1_e6.generate("smoke", 8, sizes=[16, 24])
    for it in items:
        assert it.params["pair_cost_ratio"] >= 2.0
    lows = [it for it in items if it.params["design_cell"] == "LOW"]
    assert all(it.params["distinct_weights"] == 3 for it in lows)


def test_violations_channel_tables_are_well_formed():
    rec = LIB["E4-a"]
    task = e4_task(rec)
    from reasoning_heuristics.generators import b1_b_util as U
    preds = predict_all(task, U.col_members())
    lt = likelihood_table(preds, violations_channel(task, False))
    assert "IMPOSSIBLE" in lt.keys and lt.keys[-1] == "_other"
    for p in lt.probs.values():
        assert abs(sum(p.values()) - 1) < 1e-9
