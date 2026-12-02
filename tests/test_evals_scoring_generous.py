"""scorer-1.14.0: generous reads of what the strict parse leaves unread (Andrew, 2026-12-02: "The parser should be fairly
generous").

The strict parse runs first and its reading always stands. A finished reply that it leaves a parse failure is read
again: labels are wrappers, not anchors (ANSWER_LABELS, or none at all), an answer may stand above the ANSWER line, and
a few spellings are taken (table rows, HTML tags, literals, terse facts, repaired JSON); a partial C SAT assignment that
ends "all other variables =F" is completed. A reading is taken only when it is unambiguous, and each carries a flag of
GENEROUS_FLAGS. Every rule has a positive test and a negative one (an ambiguous reply must stay unread). The replies
marked "seen live" are the committed or smoke-run responses the rule was written for."""

from __future__ import annotations

import json

import pytest
from evals_helpers import api_response, committed_items, first_with, render, runnable

from reasoning_heuristics.evals.scoring import (ANSWER_LABELS, GENEROUS_FLAGS, ResponseView, answer_format,
                                                score_response)
from reasoning_heuristics.heuristics.tasks import load_task


def score_text(item, content, **kw):
    return score_response(item, ResponseView.from_api(api_response(content, **kw), max_tokens=32768))


def generous(rec):
    return sorted(set(rec["flags"]) & set(GENEROUS_FLAGS))


def unread(rec):
    """Left as the strict parse left it: a parse failure (or a partial witness), no reading, no generous flag."""
    return rec["category"] in ("parse_fail", "partial") and rec["parsed"] is None and not generous(rec)


# --- items ----------------------------------------------------------------------------------------------------------

def _item(item_id):
    return next(it for it in runnable(committed_items("smoke")) if it["item_id"] == item_id)


DF = _item("DF-E1-936d27268d-size_n=18_SAT")  # "End your response with the line ANSWER: followed by ... x1=1 x2=0 ..."
DF_NAMES = list(load_task(DF["instance"]).cnf.var_names)
COL = first_with("ans_col", vertical="C", eval_id="E1")  # fewest colours, `vertex: colour` lines
COL_SOL = COL["predictions"]["DSATUR"]["answer"]
COL_LINES = render(COL, COL_SOL).split("\n", 1)[1]
KCOL = first_with("ans_col", vertical="C", eval_id="E5")  # k = 3, IMPOSSIBLE offered
KNAP = first_with("ans_knap", vertical="C")  # C E2: items A-J
KNAP_ANS = sorted(KNAP["predictions"]["EXACT"]["answer"])
YN = first_with("ans_yn", vertical="B4/C4")
TFU = first_with("ans_tfu")
ONE = first_with("ans_single_colour")
OPEN = _item("AH-E7-1fe93ff2bb-ENT-ENT_R2")  # facts about a machine; the ground truth is three facts


def df_assignment(flip=None):
    values = {v: i % 3 == 0 for i, v in enumerate(DF_NAMES)}
    if flip:
        values[flip] = not values[flip]
    return values, " ".join(f"{v}={int(values[v])}" for v in DF_NAMES)


# --- an answer written above the ANSWER line (`answer_before_marker`) ------------------------------------------------

@pytest.mark.parametrize("tail", ["ANSWER: SAT", "ANSWER: satisfiable", "ANSWER: SAT\n\n(Note: The assignment above "
                                  "satisfies all clauses.)", "**ANSWER:** SAT", "ANSWER:"])
def test_assignment_above_the_answer_line_is_read(tail):
    """Seen live (gpt-oss-120b, D/F E1-E3 smoke, 10 of its ~51 answers): the assignment on the line above, then
    "ANSWER: SAT", once "ANSWER: satisfiable"."""
    values, line = df_assignment()
    rec = score_text(DF, f"I checked every clause.\n\n{line}\n{tail}")
    assert rec["category"] == "ok" and rec["parsed"] == values
    assert "answer_before_marker" in rec["flags"]
    assert ("verdict_beside_answer" in rec["flags"]) == ("SAT" in tail or "satisfiable" in tail)
    assert rec["correct"] == rec["valid"] and rec["pre_answer_tokens"] > 0


@pytest.mark.parametrize("above", [
    lambda: df_assignment()[1] + "\n" + df_assignment(flip="x3")[1],  # two different assignments
    lambda: " ".join(df_assignment()[1].split()[:-1]),  # one variable missing
    lambda: df_assignment()[1] + "\nUNSAT",  # an assignment and UNSAT
    lambda: df_assignment()[1] + "\nThe formula is unsatisfiable.",
])
def test_assignment_above_the_answer_line_stays_unread_when_ambiguous(above):
    assert unread(score_text(DF, f"{above()}\nANSWER: SAT"))


def test_prose_after_the_answer_that_names_another_value_leaves_it_unread():
    _, line = df_assignment()
    assert unread(score_text(DF, f"{line}\nANSWER: SAT\nAlso x3=1 would work."))
    first_vertex = COL_LINES.splitlines()[0].split(":")[0]
    assert unread(score_text(COL, f"{COL_LINES}\n\nOn second thought, {first_vertex}: 9 is better."))
    assert unread(score_text(COL, f"{COL_LINES}\n\nThis is impossible with fewer colours, so no solution exists."))


def test_a_strict_reading_is_never_replaced():
    """An answer the strict parse reads keeps exactly its reading, even with a contradicting assignment above it."""
    _, line = df_assignment()
    rec = score_text(DF, f"{line}\nANSWER: UNSAT")
    assert rec["category"] == "ok" and rec["parsed"] == "UNSAT" and not generous(rec)
    rec = score_text(YN, "ANSWER: YES\n\nWait.\n\nANSWER: NO")  # the last block still wins, flagged as before
    assert rec["parsed"] == "NO" and "answer_blocks_disagree" in rec["flags"] and not generous(rec)


# --- labels are wrappers: variants (`label_variant`) and none at all (`no_answer_label`) ------------------------------

STRICT_LABELS = ["ANSWER:", "Answer:", "answer:", "**ANSWER:**", "Final answer:", "### Final Answer", "Answer"]
VARIANT_LABELS = ["Solution:", "**Solution:**", "### Solution", "SOLUTION", "Final solution:", "Result:", "Output -",
                  "Answer -", "ANSWER —", "Final answer is", "The answer is:", "### Step 4: Final Answer", "Colouring:",
                  "Assignment:", "My final answer:", "Verdict:"]
# a label that ends in a colon, a dash or "is" may also stand on the answer's own line
SAME_LINE = [lab for lab in STRICT_LABELS + VARIANT_LABELS if lab.rstrip("*").endswith((":", "-", "—", " is"))]


@pytest.mark.parametrize("label,own_line", [(lab, True) for lab in STRICT_LABELS + VARIANT_LABELS]
                         + [(lab, False) for lab in SAME_LINE])
def test_every_label_spelling_reads_the_answer(label, own_line):
    sep = "\n" if own_line else " "
    strict = label in STRICT_LABELS
    for item, body, want in ((YN, "NO", "NO"), (TFU, "UNDETERMINED", "UNDETERMINED"), (KNAP, ", ".join(KNAP_ANS), KNAP_ANS)):
        rec = score_text(item, f"Some working.\n\n{label}{sep}{body}")
        assert rec["category"] == "ok" and rec["parsed"] == want, (label, item["item_id"], rec["parse_detail"])
        assert generous(rec) == ([] if strict else ["label_variant"]), (label, rec["flags"])
    rec = score_text(COL, f"Some working.\n\n{label}\n{COL_LINES}")
    assert rec["category"] == "ok" and rec["parsed"] == {v: COL_SOL[v] for v in rec["parsed"]}
    assert generous(rec) == ([] if strict else ["label_variant"]), (label, rec["flags"])


def test_the_label_list_is_one_list():
    assert {"answer", "solution", "result", "output", "assignment", "colouring", "coloring", "packing"} <= set(ANSWER_LABELS)


def test_variant_label_with_an_ambiguous_answer_stays_unread():
    assert unread(score_text(YN, "Some working.\n\nSolution: YES or NO, depending on the reading."))
    assert unread(score_text(YN, "Result: YES\n\nResult: NO"))
    assert unread(score_text(COL, "Solution:\n" + "\n".join(COL_LINES.splitlines()[:-1])))  # a vertex missing


def test_qwen3_step_heading_and_boxed_answer():
    """Seen live (Qwen3-14B with thinking, C E2 knapsack: about 40 parse failures): "### Step 4: Final Answer", the items in
    prose, then the boxed answer; the two statements agree."""
    items = ", ".join(KNAP_ANS)
    content = (f"**Total weight**: 207 kg\n\n---\n\n### Step 4: Final Answer\n\nThe selected items are: **{items}**.\n\n"
               f"In **alphabetical order**:  \n$$\n\\boxed{{{items.replace(' ', '')}}}\n$$")
    rec = score_text(KNAP, content)
    assert rec["category"] == "ok" and rec["parsed"] == KNAP_ANS and rec["correct"] is True
    assert {"label_variant", "answer_repeated"} <= set(rec["flags"])
    other = sorted(set("ABCDEFGHIJ") - set(KNAP_ANS))[:2]
    assert unread(score_text(KNAP, content.replace(f"**{items}**", "**" + ", ".join(other) + "**")))


def test_bulleted_items_form_one_answer():
    bullets = "\n".join(f"- **{x}**" for x in KNAP_ANS)
    rec = score_text(KNAP, f"### Step 3: Alphabetical Order of Selected Items\n\nThe selected items are:\n\n{bullets}\n\n"
                           f"In alphabetical order:\n\n$$\n\\boxed{{{','.join(KNAP_ANS)}}}\n$$")
    assert rec["category"] == "ok" and rec["parsed"] == KNAP_ANS


def test_no_label_at_all():
    """Seen live (Qwen3-32B with thinking, C E1/E2 colouring): a sentence, the colouring, a sentence."""
    rec = score_text(COL, f"The graph can be colored using **4 colors**. Here is the color assignment for each vertex:\n\n"
                          f"---\n\n{COL_LINES}\n\n---\n\nThis coloring is valid and uses the minimal number of colors.")
    assert rec["category"] == "ok" and rec["parsed"] == {v: COL_SOL[v] for v in rec["parsed"]}
    assert "no_answer_label" in rec["flags"] and rec["pre_answer_tokens"] > 10
    rec = score_text(_item(YN["item_id"]), "Since a model with E true satisfies every premise, it does not follow.\n\n"
                                           "$$\n\\boxed{\\text{NO}}\n$$")
    assert rec["category"] == "ok" and rec["parsed"] == "NO" and "no_answer_label" in rec["flags"]


def test_no_label_stays_unread_when_ambiguous():
    swapped = COL_LINES.replace(": 1", ": 7")
    assert unread(score_text(COL, f"First try:\n{swapped}\n\nBetter:\n{COL_LINES}"))  # two colourings
    kcol = next(p["answer"] for p in KCOL["predictions"].values() if isinstance(p["answer"], dict))
    kcol_lines = render(KCOL, kcol).split("\n", 1)[1]
    assert unread(score_text(KCOL, f"A colouring:\n{kcol_lines}\n\nIMPOSSIBLE"))  # a colouring and IMPOSSIBLE
    assert unread(score_text(YN, "YES\n\nBecause statement 2 says so."))  # a one-word answer must end the reply
    assert unread(score_text(YN, "Is it YES?\n\nYES\n\nNO"))
    assert unread(score_text(ONE, "Colours used by earlier neighbours:\n2\n\nSo v gets:\n3"))
    # a one-word answer right after a question of the reply's own may answer that question
    assert unread(score_text(YN, "Statement 2 allows the coin to be wet. Is there a counterexample?\n\n**Yes.**"))
    rec = score_text(YN, "Does the conclusion follow?\n\n**Final verdict:**\n\nNO")
    assert rec["parsed"] == "NO" and "label_variant" in rec["flags"]


def test_answer_later_in_the_marker_block():
    rec = score_text(KNAP, "**Final Answer:**\nThe chosen items, in alphabetical order, are listed below.\n\n" + ", ".join(KNAP_ANS))
    assert rec["category"] == "ok" and rec["parsed"] == KNAP_ANS and "answer_later_in_block" in rec["flags"]
    rest = sorted(set("ABCDEFGHIJ") - set(KNAP_ANS))
    assert unread(score_text(KNAP, "**Final Answer:**\nThe chosen items are listed below.\n\n" + ", ".join(KNAP_ANS)
                                   + "\n\n" + ", ".join(rest[:2])))


def test_impossible_after_a_lead_in_and_contradicting_verdicts():
    """Seen live (Qwen3-14B with thinking, C E5): "Therefore, the correct answer is:" then "**IMPOSSIBLE**"."""
    rec = score_text(KCOL, "After several attempts every 3-colouring fails at the same vertex.\n\nTherefore, the correct "
                           "answer is:\n\n**IMPOSSIBLE**")
    assert rec["category"] == "ok" and rec["parsed"] == "IMPOSSIBLE" and "label_variant" in rec["flags"]
    assert unread(score_text(KCOL, "IMPOSSIBLE\n\nPOSSIBLE"))  # a verdict that contradicts the answer
    kcol = next(p["answer"] for p in KCOL["predictions"].values() if isinstance(p["answer"], dict))
    rec = score_text(KCOL, "The graph is 3-colourable.\n\n" + render(KCOL, kcol).split("\n", 1)[1])
    assert rec["category"] == "ok" and {"verdict_beside_answer", "no_answer_label"} <= set(rec["flags"])


# --- spellings: table rows, HTML tags, literals ---------------------------------------------------------------------

def test_markdown_table_rows():
    """Seen live (gpt-oss-20b, a forced answer to C E3): the colouring as a two-column table."""
    rows = [ln.split(": ") for ln in COL_LINES.splitlines()]
    table = "| Vertex | Colour |\n|---|---|\n" + "\n".join(f"| {v} | {c} |" for v, c in rows)
    rec = score_text(COL, f"The graph is colourable.\n\n{table}\n\nAll edges connect vertices with different colours.")
    assert rec["category"] == "ok" and rec["parsed"] == {v: COL_SOL[v] for v in rec["parsed"]}
    assert {"table_rows", "no_answer_label"} <= set(rec["flags"])
    assert unread(score_text(COL, "| Vertex | Colour |\n|---|---|\n" + "\n".join(f"| {v} | {c} |" for v, c in rows[:-1])))


def test_html_tags_around_an_answer():
    """Seen live (gpt-oss-20b, a forced answer to C E2): "ANSWER: B,D,E,I,H<p>"."""
    rec = score_text(KNAP, "ANSWER: " + ",".join(KNAP_ANS) + "<p>")
    assert rec["category"] == "ok" and rec["parsed"] == KNAP_ANS and "html_tags" in rec["flags"]
    assert unread(score_text(KNAP, "ANSWER: " + ",".join(KNAP_ANS) + ",Z<p>"))  # an unknown item stays unknown


def test_assignment_as_literals():
    values, _ = df_assignment()
    lits = ", ".join(v if values[v] else f"¬{v}" for v in DF_NAMES)
    for text in (f"ANSWER: {lits}", f"ANSWER: {lits.replace('¬', '-')}", f"ANSWER:\n{lits.replace('¬', 'not ')}"):
        rec = score_text(DF, text)
        assert rec["category"] == "ok" and rec["parsed"] == values and "literal_list" in rec["flags"], text
    assert unread(score_text(DF, "ANSWER: " + ", ".join(lits.split(", ")[:-1])))  # one missing: "the rest false"?
    assert unread(score_text(DF, f"ANSWER: {lits}, ¬{DF_NAMES[0]}" if values[DF_NAMES[0]] else f"ANSWER: {lits}, {DF_NAMES[0]}"))
    e5 = first_with("json_sat", eval_id="E5")  # an answer channel: the witness is the answer
    names = load_task(e5["instance"]).cnf.var_names
    rec = score_text(e5, json.dumps({"satisfiable": True, "assignment": " ".join(f"¬{v}" for v in names)}))
    assert rec["category"] == "ok" and set(rec["parsed"].values()) == {False} and "literal_list" in rec["flags"]


# --- a partial C SAT assignment that gives the rest one value (`default_for_rest`) -----------------------------------

def test_all_other_variables_complete_the_assignment():
    """Seen live (gpt-oss on C E1, 20 committed answers): "ANSWER: x20=T, x34=T, x84=T, x90=T, all other variables =F"."""
    sat = next(it for it in runnable(committed_items("smoke")) if answer_format(it).kind == "ans_sat" and it["vertical"] == "C")
    names = list(load_task(sat["instance"]).cnf.var_names)
    for clause, default in (("all other variables =F", False), ("all other variables=T", True), ("all others are F", False)):
        rec = score_text(sat, f"ANSWER: {names[0]}=T, {names[1]}=F, {clause}")
        assert rec["category"] == "ok" and "default_for_rest" in rec["flags"], clause
        assert rec["parsed"] == {n: {names[0]: True, names[1]: False}.get(n, default) for n in names}
    for text in (f"ANSWER: {names[0]}=T, all other variables =F, all others = T",  # two defaults
                 f"ANSWER: {names[0]}=T, x999=F, all other variables =F",  # an unknown variable
                 f"ANSWER: {names[0]}=T, {names[1]}=F"):  # no default: still partial
        rec = score_text(sat, text)
        assert rec["category"] in ("partial", "parse_fail") and not generous(rec), text


# --- open entailment facts (`terse_fact`, `nothing_in_list`) and JSON repairs (`repaired_json`) ----------------------

def test_terse_facts():
    """Seen live (gpt-oss-20b, A/H E5 / E7): {"conclusion":["Heater not on","Light not flashing","Sensor active"]}."""
    rec = score_text(OPEN, '{"conclusion":["Heater not on","Light not flashing","Sensor active"]}')
    assert rec["category"] == "ok" and rec["parsed"] == sorted(OPEN["ground_truth"]["answer"]) and rec["correct"] is True
    assert "terse_fact" in rec["flags"]
    assert unread(score_text(OPEN, '{"conclusion":["Heater off"]}'))  # another word, not a terse form
    assert unread(score_text(OPEN, '{"conclusion":["Heater not on"]}\n{"conclusion":["Heater on"]}'))  # two objects


def test_nothing_wrapped_in_a_list():
    """Seen live (Qwen3-32B direct, A/H E5): {"conclusion": ["NOTHING"]}."""
    rec = score_text(OPEN, '{"conclusion": ["NOTHING"]}')
    assert rec["category"] == "ok" and rec["parsed"] == "NOTHING" and "nothing_in_list" in rec["flags"]
    assert unread(score_text(OPEN, '{"conclusion": ["NOTHING", "Heater not on"]}'))


@pytest.mark.parametrize("text", ['{“follows”: true}', 'Here: {\\"follows\\": true}', "{follows: true}"])
def test_repaired_json(text):
    js = first_with("json_ent_yn")
    rec = score_text(js, text)
    assert rec["category"] == "ok" and rec["parsed"] == "YES" and "repaired_json" in rec["flags"]


def test_repaired_json_objects_that_disagree_stay_unread():
    js = first_with("json_ent_yn")
    assert unread(score_text(js, "{follows: true} then {follows: false}"))


@pytest.mark.parametrize("text", ["```json\n{\"follows\": true}\n```", "{'follows': True}", '{"follows": true,}'])
def test_fences_single_quotes_and_trailing_commas_were_already_read(text):
    js = first_with("json_ent_yn")
    rec = score_text(js, text)
    assert rec["category"] == "ok" and rec["parsed"] == "YES" and not generous(rec)


# --- what is never read generously ----------------------------------------------------------------------------------

def test_the_reasoning_channel_truncation_refusals_and_give_ups_are_left_alone():
    values, line = df_assignment()
    rec = score_text(DF, "", reasoning=f"{line}\nANSWER: SAT")
    assert rec["category"] == "parse_fail" and "answer_only_in_reasoning" in rec["flags"] and not generous(rec)
    rec = score_text(DF, f"{line}\nANSWER: SAT", finish="length")
    assert rec["category"] == "truncated" and rec["parse_status"] == "parse_fail" and not generous(rec)
    rec = score_text(DF, f"I'm sorry, but I can't verify this.\n{line}\nANSWER: SAT")
    assert rec["category"] == "refusal"
    rec = score_text(DF, f"{line}\nANSWER: UNKNOWN")
    assert rec["category"] == "declared_impossible"


@pytest.mark.parametrize("kind", ["ans_col", "ans_sat", "ans_knap", "ans_yn", "ans_tfu", "ans_letter", "ans_single_colour",
                                  "ans_single_value", "ans_true_atoms", "json_sat", "json_col", "json_ent_open", "json_knap"])
def test_answers_written_as_asked_carry_no_generous_flag(kind):
    """Every renderable member answer, written in the item's format, is read by the strict parse: the generous pass
    never runs on it."""
    n = 0
    for it in runnable(committed_items("smoke")):
        if answer_format(it).kind != kind:
            continue
        for pred in it["predictions"].values():
            text = render(it, pred["answer"]) if pred["answer"] is not None else None
            if text is None:
                continue
            rec = score_text(it, text)
            assert rec["category"] == "ok" and not generous(rec), (it["item_id"], rec["flags"])
            n += 1
    assert n >= 3


def test_b1g_switch_placeholders_and_names_in_angle_brackets():
    """Seen live (Qwen3-14B with thinking, B1/G E4 / E5 smoke): the prompt's `<switch>=T` placeholder written out
    positionally above the named answer, and the names kept in the prompt's angle brackets ("<s62>=F")."""
    it = next(i for i in runnable(committed_items("smoke")) if i["vertical"] == "B1/G" and answer_format(i).kind == "ans_sat")
    task = load_task(it["instance"])
    order = list(task.answer_order or task.cnf.var_names)
    values = {v: i % 2 == 0 for i, v in enumerate(order)}
    named = ", ".join(f"{v}={'T' if values[v] else 'F'}" for v in order)
    placeholders = ", ".join(f"<switch>={'T' if values[v] else 'F'}" for v in order)
    rec = score_text(it, f"{placeholders}\n\n{named}")
    assert rec["category"] == "ok" and rec["parsed"] == {v: values[v] for v in task.cnf.var_names}
    assert {"no_answer_label", "answer_repeated"} <= set(rec["flags"])
    flipped = placeholders.replace("=T", "=X").replace("=F", "=T").replace("=X", "=F")
    assert unread(score_text(it, f"{flipped}\n\n{named}"))  # the two disagree
    rec = score_text(it, ", ".join(f"<{v}>={'T' if values[v] else 'F'}" for v in order))
    assert rec["category"] == "ok" and rec["parsed"] == {v: values[v] for v in task.cnf.var_names}
    assert "angle_brackets" in rec["flags"]
    assert unread(score_text(it, ", ".join(f"<{v}>=T" for v in order[:-1])))  # one switch missing


def test_one_colour_stated_in_a_sentence_and_latex_subscripts():
    """Seen live (gpt-oss-20b, a forced answer to C E3: "The colour of **v90** is **3**"; Qwen3-14B with thinking:
    "\\text{Color of } v_{17} = \\boxed{1}")."""
    target = answer_format(ONE).target
    for text in (f"The colour of **{target}** is **3**", f"### Conclusion:\n\n$$\n\\text{{Color of }} {target[0]}_{{{target[1:]}}} "
                 f"= \\boxed{{3}}\n$$"):
        rec = score_text(ONE, text)
        assert rec["category"] == "ok" and rec["parsed"] == {target: 3}, (text, rec["parse_detail"])
    other = next(v for v in load_task(ONE["instance"]).graph.vertices if v != target)
    assert unread(score_text(ONE, f"The colour of {other} is 3"))  # another vertex's colour
    assert unread(score_text(ONE, f"The colour of {target} is 3 or 4"))


def test_math_letters_on_their_own_lines_are_not_options():
    """Seen live (Qwen3-32B with thinking, B4/C4 E1 MC): single math letters ("W", "N") on their own lines above the
    boxed option letter."""
    mc = first_with("ans_letter")
    rec = score_text(mc, "Statement 2 is\n\n$$\nW\n$$\n\nso Option A holds. Therefore, the correct answer is:\n\n$$\n\\boxed{\\text{A}}\n$$")
    assert rec["category"] == "ok" and rec["parsed"] == "A" and "label_variant" in rec["flags"]
    assert unread(score_text(mc, "First I thought\n\n(D)\n\nbut the correct answer is:\n\n(A)"))  # two options


def test_zero_width_characters_and_a_trailing_remark():
    """Seen live (gpt-oss-20b, forced answers to C E2): "B,E,F,G,D\\u200b" and "B,C,G,H,I (243 kg, 273 value)"."""
    items = ",".join(KNAP_ANS)
    rec = score_text(KNAP, items + "\u200b\n\n")
    assert rec["category"] == "ok" and rec["parsed"] == KNAP_ANS
    rec = score_text(KNAP, items + "\u202f(243\u202fkg,\u202f273\u202fvalue)")
    assert rec["category"] == "ok" and rec["parsed"] == KNAP_ANS and "trailing_remark" in rec["flags"]
    left_out = next(x for x in "ABCDEFGHIJ" if x not in KNAP_ANS)
    assert unread(score_text(KNAP, items + f" (or swap in {left_out})"))  # the remark names another item
