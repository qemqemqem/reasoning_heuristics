"""scorer-1.11.0: the words models add to an answer that the prompt's own wording suggests.

- The I vertical's exam / slot encodings (S, L and their variants): "Botany: slot 2", "in slot 2",
  "The Botany exam is in slot 2." are the colouring {Botany: 2}, whichever format string the item
  states (I E1-E3 `exam: slot`; I E4-E6 `vertex: colour` with `params.encoding`).
- B1/G's three-way verdicts: "cannot be determined", "unknown", "not enough information", ... are the
  answer UNDETERMINED, not a give-up; every other format scores them as before.

Answer lines are written the way models write them, against committed items."""

from __future__ import annotations

import pytest
from evals_helpers import api_response, committed_items, first_with, runnable

from reasoning_heuristics.evals.scoring import ResponseView, answer_format, score_response
from reasoning_heuristics.heuristics.tasks import load_task


def score_text(item, content):
    return score_response(item, ResponseView.from_api(api_response(content), max_tokens=32768))


# --- the I vertical's exam / slot answers -----------------------------------------------------------------------

COLOUR_FMT = "After the line ANSWER:, IMPOSSIBLE or one line `vertex: colour` per vertex"


@pytest.mark.parametrize("vertical,encoding,words", [
    ("I", "S", True), ("I", "L", True), ("I", "L-XORD", True), ("I", "L-HINT", True),
    ("I", "G", False), ("I", "G-PAD", False), ("I", None, False), ("B1/G", "S", False), ("C", None, False),
])
def test_exam_slot_words_follow_the_encoding(vertical, encoding, words):
    item = {"item_id": "x", "vertical": vertical, "answer_format": COLOUR_FMT, "params": {"encoding": encoding}}
    fmt = answer_format(item)
    assert fmt.kind == "ans_col" and fmt.allow_impossible
    assert (fmt.value_word, fmt.name_word) == (("slot", "exam") if words else (None, None))


def _slot_items():
    """Committed smoke items whose prompts ask for exams in slots, with a member's colouring to write."""
    out = []
    for it in runnable(committed_items("smoke")):
        fmt = answer_format(it)
        if fmt.kind != "ans_col" or fmt.value_word != "slot":
            continue
        task = load_task(it["instance"])
        order = list(task.answer_order or task.graph.vertices)
        answer = next((p["answer"] for p in it["predictions"].values()
                       if isinstance(p["answer"], dict) and set(p["answer"]) == set(order)), None)
        if answer is None:
            continue
        names = ((it.get("params") or {}).get("answer_map") or {}).get("names") or {}
        out.append((it, answer, [(names.get(v, v), answer[v]) for v in order]))
    return out


SLOT_ITEMS = _slot_items()

STYLES = {
    "bare": lambda n, c: f"{n}: {c}",
    "slot": lambda n, c: f"{n}: slot {c}",
    "Slot": lambda n, c: f"{n}: Slot {c}",
    "SLOT": lambda n, c: f"{n}: SLOT {c}",
    "in slot": lambda n, c: f"{n}: in slot {c}",
    "slot #": lambda n, c: f"{n}: slot #{c}",
    "exam": lambda n, c: f"{n} exam: slot {c}",
    "L sentence": lambda n, c: f"The {n} exam is in slot {c}.",
    "is in": lambda n, c: f"{n} is in slot {c}",
    "bullet bold": lambda n, c: f"- **{n}**: Slot {c}",
    "equals": lambda n, c: f"{n} = slot {c}",
}


def test_committed_slot_items_exist():
    assert len(SLOT_ITEMS) >= 2
    assert any("`exam: slot`" in it["answer_format"] for it, _, _ in SLOT_ITEMS)


@pytest.mark.parametrize("style", sorted(STYLES))
def test_slot_answers_read_as_the_colouring(style):
    for it, answer, pairs in SLOT_ITEMS:
        rec = score_text(it, "Working through the timetable...\n\nANSWER:\n" + "\n".join(STYLES[style](n, c) for n, c in pairs))
        assert rec["category"] == "ok", (it["item_id"], style, rec["parse_detail"])
        assert rec["parsed"] == answer, (it["item_id"], style)


def test_slot_answers_without_a_marker_and_impossible():
    it, answer, pairs = SLOT_ITEMS[0]
    rec = score_text(it, "\n".join(f"{n}: slot {c}" for n, c in pairs))
    assert rec["category"] == "ok" and rec["parsed"] == answer and "no_answer_marker" in rec["flags"]
    rec = score_text(it, "\n".join(f"{n} exam: in slot {c}" for n, c in pairs))
    assert rec["category"] == "ok" and rec["parsed"] == answer
    assert score_text(it, "ANSWER: IMPOSSIBLE")["parsed"] == "IMPOSSIBLE"
    # the words never make a wrong answer readable: a missing exam is still partial, an exam in two slots a failure
    assert score_text(it, "ANSWER:\n" + "\n".join(f"{n}: slot {c}" for n, c in pairs[:-1]))["category"] == "partial"
    (n0, c0) = pairs[0]
    twice = "\n".join(f"{n}: slot {c}" for n, c in pairs) + f"\nThe {n0} exam is in slot {c0 % 3 + 1}."
    assert score_text(it, "ANSWER:\n" + twice)["category"] == "parse_fail"


def test_slot_words_stay_unread_on_other_formats():
    """Formats without the exam / slot story score exactly as before: "slot 2" is not a value there."""
    for it in runnable(committed_items("smoke")):
        fmt = answer_format(it)
        if fmt.kind != "ans_col" or fmt.value_word is not None or it["vertical"] != "I":
            continue
        task = load_task(it["instance"])
        names = ((it.get("params") or {}).get("answer_map") or {}).get("names") or {}
        lines = [f"{names.get(v, v)}: slot 1" for v in task.graph.vertices]
        assert score_text(it, "ANSWER:\n" + "\n".join(lines))["category"] == "parse_fail", it["item_id"]
        lines = [f"{names.get(v, v)}: 1" for v in task.graph.vertices]
        assert score_text(it, "ANSWER:\n" + "\n".join(lines))["category"] in ("ok", "partial"), it["item_id"]
        return
    pytest.fail("no I-vertical colouring item without the exam / slot story")


# --- B1/G three-way verdicts ----------------------------------------------------------------------------------------

TFU = first_with("ans_tfu")


@pytest.mark.parametrize("text", [
    "ANSWER: cannot be determined",
    "ANSWER: Cannot be determined from the premises.",
    "ANSWER: CANNOT BE DETERMINED",
    "ANSWER: unknown",
    "ANSWER: Unknown.",
    "ANSWER: It is unknown",
    "ANSWER: It is undetermined.",
    "ANSWER: can't tell",
    "ANSWER: Can’t be determined",
    "ANSWER: cannot determine",
    "ANSWER: Not enough information",
    "ANSWER: insufficient information to decide",
    "ANSWER: Neither",
    "ANSWER: Neither true nor false",
    "ANSWER: The premises do not settle it.",
    "ANSWER: The premises don’t settle it",
    "ANSWER: indeterminate",
    "ANSWER: Uncertain",
    "ANSWER: impossible to tell",
    "**ANSWER:** Cannot be determined",
    "So the lamp's state is open.\n\nANSWER:\nCannot be determined",
    "### Final answer: Unknown",
])
def test_three_way_open_phrases_are_undetermined(text):
    rec = score_text(TFU, "Following the rules, nothing reaches the lamp.\n\n" + text)
    assert rec["category"] == "ok", (text, rec["parse_detail"])
    assert rec["parsed"] == "UNDETERMINED" and "undetermined_as_phrase" in rec["flags"]
    assert TFU["extra"]["outcome_classes"][rec["outcome_class"]] == "UNDETERMINED"
    assert rec["correct"] is (TFU["ground_truth"]["answer"] == "UNDETERMINED")


@pytest.mark.parametrize("text,category,parsed", [
    ("ANSWER: UNDETERMINED", "ok", "UNDETERMINED"),
    ("ANSWER: Undetermined (the chain is broken)", "ok", "UNDETERMINED"),
    ("ANSWER: TRUE", "ok", "TRUE"),
    ("ANSWER: FALSE, it cannot be determined otherwise", "ok", "FALSE"),
    ("ANSWER: too complex to determine", "declared_impossible", None),
    ("ANSWER: unknown (too complex to work out)", "declared_impossible", None),
    ("ANSWER: cannot be determined, the premises are contradictory", "declared_impossible", None),
    ("ANSWER: contradictory", "declared_impossible", None),
    ("ANSWER: maybe", "parse_fail", None),
    # a verdict word before the phrase: not read as UNDETERMINED (these lines score as they did under 1.10.0)
    ("ANSWER: It is TRUE, though uncertain", "parse_fail", None),
    ("ANSWER: The answer is FALSE, since the lamp cannot be determined to be on", "declared_impossible", None),
])
def test_three_way_words_and_give_ups(text, category, parsed):
    rec = score_text(TFU, text)
    assert (rec["category"], rec["parsed"]) == (category, parsed), (text, rec["parse_detail"])
    assert "undetermined_as_phrase" not in rec["flags"]


def test_three_way_bare_phrase_and_no_answer_line():
    rec = score_text(TFU, "Cannot be determined.")
    assert rec["category"] == "ok" and rec["parsed"] == "UNDETERMINED" and "no_answer_marker" in rec["flags"]
    # prose without an answer line is not read, whatever it says; on this format it is no give-up either
    rec = score_text(TFU, "The premises never mention the lamp's cause, so whether it is on cannot be determined.")
    assert rec["category"] == "parse_fail" and "undetermined_without_answer_line" in rec["flags"]
    assert score_text(TFU, "The chain is long, so the answer is TRUE.")["category"] == "parse_fail"
    rec = score_text(TFU, "This puzzle is too complex for me to finish.")
    assert rec["category"] == "declared_impossible"


@pytest.mark.parametrize("kind", ["ans_yn", "json_ent_yn"])
def test_other_formats_still_read_open_phrases_as_give_ups(kind):
    it = first_with(kind)
    answer = {"ans_yn": "ANSWER: cannot be determined", "json_ent_yn": '{"follows": "unknown"}'}[kind]
    assert score_text(it, answer)["category"] == "declared_impossible"
    rec = score_text(it, "I worked through it, but it cannot be determined.")
    assert rec["category"] == "declared_impossible" and "undetermined_without_answer_line" not in rec["flags"]
