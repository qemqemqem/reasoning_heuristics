"""Unit tests for the colouring trace parser (analysis/trace_parse.py) and the trace codes (analysis/trace_coding.py).

The snippets are taken from real traces in data/runs (gpt-oss at low effort and Qwen3 in the thinking condition),
shortened where noted.
"""

import sys
from pathlib import Path

ANALYSIS = Path(__file__).resolve().parent.parent / "analysis"
sys.path.insert(0, str(ANALYSIS))

from trace_coding import code_colouring, first_fit, kendall_tau  # noqa: E402
from trace_parse import parse_colouring_trace  # noqa: E402

V = ["v44", "v31", "v93", "v52", "v26", "v85", "v23", "v99", "v49", "v83", "v17", "v90", "v18", "v67", "v25", "v75"]


def final(events):
    out = {}
    for e in events:
        out[e.vertex] = e.colour
    return out


def order(events):
    seen = []
    for e in events:
        if e.vertex not in seen:
            seen.append(e.vertex)
    return seen


def test_gpt_oss_low_answer_order_pass():
    # gpt-oss-120b low, C E1 c4 (the answer order starts v44, v31, v93, v52, v26)
    t = ("We need coloring. Likely chromatic number? try greedy. Order given. Let's attempt.\n\n"
         "Start v44: assign color1.\n\n"
         "v31 adjacent to v75, v83 (not colored yet). assign color1? No conflict none colored. Can use 1. "
         "But later might conflict with v75 which unknown. Keep maybe 1.\n\n"
         "v93 adjacent v23, v85, v90 none colored. assign 1.\n\n"
         "v52 adjacent v23, v67, v75, v25, v17 none colored. assign 1.\n\n"
         "v26 adjacent v75, v44(1), v25, v90, v83. Can't use 1 because neighbor v44 is 1. assign 2.\n\n"
         "v83 adjacent v31(1), v23(2), v75, v26(2), v49(1). So neighbors have colors 1 and2. Need color3. assign 3.\n")
    p = parse_colouring_trace(t, V)
    assert order(p.events) == ["v44", "v31", "v93", "v52", "v26", "v83"]
    assert final(p.events) == {"v44": 1, "v31": 1, "v93": 1, "v52": 1, "v26": 2, "v83": 3}
    assert p.restarts == []


def test_deliberation_counts_once_with_its_last_candidate():
    # gpt-oss-20b low, C E5: "choose 2? ... cannot 2. choose 3." is one decision, colour 3
    vs = ["v43", "v63", "v19", "v53", "v87"]
    t = ("start with v43 color1. Adjacent: v63,v19,v53,v87. choose others. v63 could 2. "
         "v19? cannot 1 since edge 19-43. choose 2? but 19 also adjacent to 63 which is 2, so cannot 2. choose 3.")
    p = parse_colouring_trace(t, vs)
    assert [(e.vertex, e.colour) for e in p.events if e.vertex == "v19"] == [("v19", 3)]
    assert final(p.events) == {"v43": 1, "v63": 2, "v19": 3}


def test_qwen_numbered_steps_and_restatements():
    # Qwen3-14B thinking, C E2 (shortened)
    vs = ["v55", "v33", "v52", "v75", "v26", "v27", "v99"]
    t = ("1. v55: already colored 1.\n\n"
         "2. v33: neighbors are v26, v27, v99, v75. v75 is color 2. So v33 can't be 2. Let's check what colors are used "
         "by its neighbors. v26, v27, v99 are not yet colored. So we can assign color 1?\n\n"
         "Wait, but v33 is not connected to v55, so color 1 is okay. Assign v33: 1.\n\n"
         "3. v52: neighbors are v55 (1), v38, v26, v99, v75 (2), v83. So colors used by neighbors: 1 and 2. "
         "So available colors: 3,4,5. Assign 3.\n")
    p = parse_colouring_trace(t, vs)
    f = final(p.events)
    assert f["v33"] == 1 and f["v52"] == 3 and f["v55"] == 1
    assert "v26" not in f  # "v26, v27, v99 are not yet colored" is not a decision about v26


def test_references_in_parentheses_are_not_assignments():
    vs = ["v83", "v31", "v23", "v75", "v26", "v49"]
    t = "v83 adjacent v31(1), v23(2), v75, v26(2), v49(1). So neighbors have colors 1 and2. Need color3. assign 3."
    p = parse_colouring_trace(t, vs)
    assert [(e.vertex, e.colour) for e in p.events] == [("v83", 3)]


def test_letter_colours():
    # gpt-oss-120b low uses A, B, C, D when it says so
    vs = ["v37", "v87", "v77", "v33"]
    t = ("Let's try 4 colors A,B,C,D.\n\nSet v37 = A.\nThen v87 cannot A, give B.\n"
         "Try give v77 = B? but B used by v87 okay not neighbor. ok B.\n\nv33 neighbor v77(B) so cannot B. choose C.\n")
    p = parse_colouring_trace(t, vs)
    assert p.letter_mode
    assert final(p.events) == {"v37": 1, "v87": 2, "v77": 2, "v33": 3}


def test_bare_vertex_numbers_and_checks():
    # gpt-oss writes "13" for v13; "v73? no." is a check, not a decision about v73
    vs = ["v42", "v13", "v26", "v18", "v80", "v73"]
    t = ("v42 adjacent to 13,26. 13 color1 so 42 not1; pick color2 maybe.\n\n"
         "v18 choose color2? cannot because adjacent to v80; v73? no. choose color3 maybe.\n")
    p = parse_colouring_trace(t, vs)
    f = final(p.events)
    assert f["v42"] == 2 and f["v18"] == 3
    assert "v73" not in f


def test_degree_lists_are_skipped():
    vs = ["v62", "v42", "v29"]
    t = "Let's compute degrees:\nv62: 8\nv42:1\nv29: 6\n\nMax degree 8.\n\nStart v62 color1.\nv29 adjacent to v62 so color2.\n"
    p = parse_colouring_trace(t, vs)
    assert [(e.vertex, e.colour) for e in p.events] == [("v62", 1), ("v29", 2)]


def test_restart_cue():
    vs = ["v40", "v68", "v54"]
    t = "v40 color1. v68 cannot 1. set v68=2? ok.\n\nThus need 4 colors. Start again: v40=1. v68 cannot1. assign v68=3."
    p = parse_colouring_trace(t, vs)
    assert len(p.restarts) == 1
    assert [(e.vertex, e.colour) for e in p.events][-1] == ("v68", 3)


def test_kendall_tau_and_first_fit():
    assert kendall_tau(["a", "b", "c", "d"], ["a", "b", "c", "d"]) == 1.0
    assert kendall_tau(["d", "c", "b", "a"], ["a", "b", "c", "d"]) == -1.0
    assert kendall_tau(["a", "b"], ["a", "b"]) is None
    adj = {"a": {"b"}, "b": {"a", "c"}, "c": {"b"}, "d": set()}
    assert first_fit(["a", "b", "c", "d"], adj) == {"a": 1, "b": 2, "c": 1, "d": 1}
    assert first_fit(["b", "a", "c", "d"], adj) == {"b": 1, "a": 2, "c": 2, "d": 1}


def test_code_colouring_first_fit_and_order():
    # a path a-b-c plus an isolated d, listed a, b, c, d; the trace colours in that order, all first fit except d=2
    item = {"eval_id": "E2", "instance": {"graph": {"vertices": ["v11", "v12", "v13", "v14"],
                                                    "edges": [["v11", "v12"], ["v12", "v13"]]},
                                          "answer_order": ["v11", "v12", "v13", "v14"], "k": None}}
    t = "v11 color1.\nv12 adjacent v11(1). choose 2.\nv13 adjacent v12(2). choose 1.\nv14 isolated. choose 2.\n"
    c = code_colouring(t, item, {"v11": 1, "v12": 2, "v13": 1, "v14": 2})
    fp = c["first_pass"]
    assert fp["assigned"] == 4 and fp["ff"] == 3 and fp["complete"]
    assert fp["tau"]["LIST"] == 1.0 and fp["tau"]["OUT"] == 1.0
    assert c["answer_reached_in_trace"] is True and c["revisions"] == 0
    # chance that a random proper colour from 1..(highest so far + 1) is first fit: 1, 1, 1/2 (1 or 3), 1/3 (1, 2 or 3)
    assert abs(fp["p_ff_chance"] - (1 + 1 + 0.5 + 1 / 3)) < 1e-3
