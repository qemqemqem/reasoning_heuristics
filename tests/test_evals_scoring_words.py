"""scorer-1.11.0 / 1.12.0 / 1.13.0: the words models add to an answer that the prompt's own wording suggests.

- The I vertical's exam / slot encodings (S, L and their variants): "Botany: slot 2", "in slot 2",
  "The Botany exam is in slot 2." are the colouring {Botany: 2} on every item that states the
  `exam: slot` format (every I S / L item since the one convention; 1.11.0 also read I E4-E6's old
  `vertex: colour` S / L items by `params.encoding`, a hook 1.12.0 drops with those items).
  Since 1.13.0 the exams may also be listed per slot ("Slot 1: Botany, Latin"), when that is unambiguous.
- B1/G E4 / E5's people / slots colouring (1.13.0): "Eli: slot 2", "Eli: in slot 2" and, where the
  prompt says "shifts" (k = 2), "Eli: shift 2" are {Eli: 2}.
- B1/G's three-way verdicts: "cannot be determined", "unknown", "not enough information", ... are the
  answer UNDETERMINED, not a give-up; every other format scores them as before. Since 1.13.0 a fixed
  lead-in may come before the verdict word ("It is TRUE.", "The answer is UNDETERMINED").

Answer lines are written the way models write them, against committed items."""

from __future__ import annotations

import gzip
import json

import pytest
from evals_helpers import ITEMS, api_response, committed_items, first_with, runnable

from reasoning_heuristics.evals.scoring import TFU_WORDS, ResponseView, UnsupportedItem, answer_format, score_response
from reasoning_heuristics.heuristics.tasks import load_task


def score_text(item, content):
    return score_response(item, ResponseView.from_api(api_response(content), max_tokens=32768))


# --- the I vertical's exam / slot answers -----------------------------------------------------------------------

COLOUR_FMT = "After the line ANSWER:, IMPOSSIBLE or one line `vertex: colour` per vertex"
EXAM_FMT = "After the line ANSWER:, IMPOSSIBLE or one line `exam: slot` per exam, in this order: Botany, Zoology."


@pytest.mark.parametrize("fmt_string,words", [(EXAM_FMT, True), (COLOUR_FMT, False)])
@pytest.mark.parametrize("vertical,encoding", [("I", "S"), ("I", "L-XORD-OUT"), ("I", "G"), ("I", None), ("C", None)])
def test_exam_slot_words_follow_the_format(fmt_string, words, vertical, encoding):
    """The words come with the `exam: slot` format string alone; the encoding no longer matters (1.12.0)."""
    item = {"item_id": "x", "vertical": vertical, "answer_format": fmt_string, "params": {"encoding": encoding}}
    fmt = answer_format(item)
    assert fmt.kind == "ans_col" and fmt.allow_impossible
    assert (fmt.value_word, fmt.name_word, fmt.grouped) == (("slot", "exam", True) if words else (None, None, False))


def test_every_committed_i_item_naming_exams_states_the_exam_format():
    """What makes the encoding hook unnecessary: no committed I item asks for exams under `vertex: colour`."""
    seen = 0
    for path in sorted(p for tier in ("smoke", "dev") for p in (ITEMS / tier).glob("I_E*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for it in (json.loads(line) for line in fh if line.strip()):
                enc = str((it.get("params") or {}).get("encoding") or "")
                if enc[:1] in ("S", "L") and answer_format(it).kind == "ans_col":
                    assert "`exam: slot`" in it["answer_format"], it["item_id"]
                    seen += 1
    assert seen >= 50


def _slot_items():
    """Committed smoke items whose prompts ask for exams in slots, with a member's colouring to write."""
    out = []
    for it in runnable(committed_items("smoke")):
        fmt = answer_format(it)
        if fmt.kind != "ans_col" or fmt.name_word != "exam":  # B1/G's people / slots items have the value word only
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
    # a verdict word before the phrase: not read as UNDETERMINED. Since 1.13.0 the lead-ins make these the verdict
    # word, as "FALSE, it cannot be determined otherwise" above is (1.11.0-1.12.0: parse_fail, declared_impossible)
    ("ANSWER: It is TRUE, though uncertain", "ok", "TRUE"),
    ("ANSWER: The answer is FALSE, since the lamp cannot be determined to be on", "ok", "FALSE"),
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
    rec = score_text(TFU, "The chain is long, so the answer is TRUE.")  # scorer-1.14.0: "the answer is" is a label
    assert rec["parsed"] == "TRUE" and "label_variant" in rec["flags"]
    assert score_text(TFU, "The chain is long, so it is probably TRUE.")["category"] == "parse_fail"
    rec = score_text(TFU, "This puzzle is too complex for me to finish.")
    assert rec["category"] == "declared_impossible"


@pytest.mark.parametrize("kind", ["ans_yn", "json_ent_yn"])
def test_other_formats_still_read_open_phrases_as_give_ups(kind):
    it = first_with(kind)
    answer = {"ans_yn": "ANSWER: cannot be determined", "json_ent_yn": '{"follows": "unknown"}'}[kind]
    assert score_text(it, answer)["category"] == "declared_impossible"
    rec = score_text(it, "I worked through it, but it cannot be determined.")
    assert rec["category"] == "declared_impossible" and "undetermined_without_answer_line" not in rec["flags"]


# --- scorer-1.13.0: B1/G E4 / E5 people given slots (or shifts) ----------------------------------------------------


def _b1g_colouring_items(tiers=("smoke", "dev")):
    out = []
    for path in sorted(p for tier in tiers for p in (ITEMS / tier).glob("B1G_E*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            out += [it for it in (json.loads(line) for line in fh if line.strip()) if answer_format(it).kind == "ans_col"]
    return out


def _people_items():
    """Committed smoke B1/G colouring items, each with a member's complete colouring, in the requested order."""
    out = []
    for it in _b1g_colouring_items(("smoke",)):
        task = load_task(it["instance"])
        order = list(task.answer_order or task.graph.vertices)
        answer = next((p["answer"] for p in it["predictions"].values()
                       if isinstance(p["answer"], dict) and set(p["answer"]) == set(order)), None)
        if answer is not None:
            out.append((it, answer, [(v, answer[v]) for v in order]))
    return out


PEOPLE_ITEMS = _people_items()
PEOPLE_BY_K = {it["instance"]["k"]: (it, answer, pairs) for it, answer, pairs in reversed(PEOPLE_ITEMS)}


def test_people_prompts_use_exactly_the_words_the_scorer_reads():
    """Every committed B1/G colouring prompt asks for `<person>: <slot>` lines and says "a slot"; it says "shifts"
    exactly when k = 2, which is exactly when the scorer also reads "shift"."""
    seen = {2: 0, 3: 0}
    for it in _b1g_colouring_items():
        k, words = it["instance"]["k"], answer_format(it).value_word.split("|")
        assert "`<person>: <slot>`" in it["prompt"] and "a slot" in it["prompt"] and "slot" in words, it["item_id"]
        assert ("shifts" in it["prompt"]) == (k == 2) == ("shift" in words), it["item_id"]
        seen[k] += 1
    assert seen[2] >= 20 and seen[3] >= 50


PEOPLE_STYLES = {
    "bare": lambda n, c, k: f"{n}: {c}",
    "slot": lambda n, c, k: f"{n}: slot {c}",
    "Slot": lambda n, c, k: f"{n}: Slot {c}",
    "in slot": lambda n, c, k: f"{n}: in slot {c}",
    "is in slot": lambda n, c, k: f"{n} is in slot {c}",
    "bullet bold": lambda n, c, k: f"- **{n}**: Slot {c}",
    "the prompt's unit": lambda n, c, k: f"{n}: {'shift' if k == 2 else 'slot'} {c}",
    "in the prompt's unit": lambda n, c, k: f"{n}: in {'Shift' if k == 2 else 'Slot'} {c}",
}


@pytest.mark.parametrize("style", sorted(PEOPLE_STYLES))
def test_people_answers_read_as_the_colouring(style):
    assert sorted(PEOPLE_BY_K) == [2, 3]
    for it, answer, pairs in PEOPLE_ITEMS:
        k = it["instance"]["k"]
        lines = "\n".join(PEOPLE_STYLES[style](n, c, k) for n, c in pairs)
        rec = score_text(it, "Checking each conflict in turn...\n\nANSWER:\n" + lines)
        assert rec["category"] == "ok", (it["item_id"], style, rec["parse_detail"])
        assert rec["parsed"] == answer, (it["item_id"], style)


def test_people_answers_with_a_word_the_prompt_does_not_use_stay_unread():
    it, answer, pairs = PEOPLE_BY_K[3]  # "meeting slots": no shifts
    for word in ("shift", "room", "day"):
        rec = score_text(it, "ANSWER:\n" + "\n".join(f"{n}: {word} {c}" for n, c in pairs))
        assert rec["category"] == "parse_fail", (word, rec["category"])
    it, answer, pairs = PEOPLE_BY_K[2]
    assert score_text(it, "ANSWER:\n" + "\n".join(f"{n}: room {c}" for n, c in pairs))["category"] == "parse_fail"
    # without a marker (the direct condition), and IMPOSSIBLE
    rec = score_text(it, "\n".join(f"{n}: shift {c}" for n, c in pairs))
    assert rec["category"] == "ok" and rec["parsed"] == answer and "no_answer_marker" in rec["flags"]
    assert score_text(it, "ANSWER: IMPOSSIBLE")["parsed"] == "IMPOSSIBLE"
    # the words never make a wrong answer readable: a missing person is partial, a person in two shifts a failure
    assert score_text(it, "ANSWER:\n" + "\n".join(f"{n}: slot {c}" for n, c in pairs[:-1]))["category"] == "partial"
    n0, c0 = pairs[0]
    twice = "\n".join(f"{n}: slot {c}" for n, c in pairs) + f"\n{n0}: shift {3 - c0}"
    assert score_text(it, "ANSWER:\n" + twice)["category"] == "parse_fail"


def test_people_words_stay_unread_on_other_colouring_items():
    it = first_with("ans_col", vertical="C")
    assert answer_format(it).value_word is None
    task = load_task(it["instance"])
    rec = score_text(it, "ANSWER:\n" + "\n".join(f"{v}: slot 1" for v in task.graph.vertices))
    assert rec["category"] == "parse_fail"


def test_people_words_need_a_known_k():
    item = {"item_id": "x", "vertical": "B1/G", "answer_format": COLOUR_FMT, "instance": {"k": 4}}
    with pytest.raises(ValueError, match="k = 4"):
        answer_format(item)


# --- scorer-1.13.0: the I vertical's exams listed per slot ---------------------------------------------------------


def _by_slot(pairs):
    out: dict[int, list[str]] = {}
    for n, c in pairs:
        out.setdefault(c, []).append(n)
    return dict(sorted(out.items()))


def _and_list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


GROUPED_STYLES = {
    "commas": lambda g: "\n".join(f"Slot {s}: {', '.join(ns)}" for s, ns in g.items()),
    "and": lambda g: "\n".join(f"Slot {s}: {_and_list(ns)}" for s, ns in g.items()),
    "bullets bold": lambda g: "\n".join(f"- **Slot {s}:** {', '.join(ns)}." for s, ns in g.items()),
    "one line": lambda g: "; ".join(f"Slot {s}: {', '.join(ns)}" for s, ns in g.items()),
    "L wording": lambda g: "\n".join(f"In slot {s}: " + _and_list([f"the {n} exam" for n in ns]) for s, ns in g.items()),
    "dash, lower case": lambda g: "\n".join(f"slot {s} - {' / '.join(ns)}" for s, ns in g.items()),
}


@pytest.mark.parametrize("style", sorted(GROUPED_STYLES))
def test_exams_grouped_by_slot_read_as_the_colouring(style):
    for it, answer, pairs in SLOT_ITEMS:
        rec = score_text(it, "The timetable:\n\nANSWER:\n" + GROUPED_STYLES[style](_by_slot(pairs)))
        assert rec["category"] == "ok", (it["item_id"], style, rec["parse_detail"])
        assert rec["parsed"] == answer and "grouped_by_slot" in rec["flags"], (it["item_id"], style)


def test_exams_grouped_by_slot_without_a_marker_with_prose_and_with_an_empty_slot():
    it, answer, pairs = SLOT_ITEMS[0]
    groups = _by_slot(pairs)
    rec = score_text(it, GROUPED_STYLES["commas"](groups))
    assert rec["category"] == "ok" and rec["parsed"] == answer and {"grouped_by_slot", "no_answer_marker"} <= set(rec["flags"])
    rec = score_text(it, "ANSWER:\nHere is the timetable.\n" + GROUPED_STYLES["commas"](groups) + "\nNo student has a clash.")
    assert rec["category"] == "ok" and rec["parsed"] == answer and "extra_text_in_block" in rec["flags"]
    # an unused slot may be listed as empty; the reading is the stated partition (proper or not: judged afterwards)
    vertex = {s: v for v, s in it["params"]["answer_map"]["names"].items()}
    names = [n for n, _ in pairs]
    two = {1: names[0::2], 2: names[1::2]}
    rec = score_text(it, "ANSWER:\n" + GROUPED_STYLES["commas"](two) + "\nSlot 3: none")
    assert rec["category"] == "ok" and rec["parsed"] == {vertex[n]: s for s, ns in two.items() for n in ns}


def test_ambiguous_grouped_answers_stay_parse_failures():
    it, answer, pairs = SLOT_ITEMS[0]
    groups = _by_slot(pairs)
    first, second = list(groups)[:2]
    a, b = groups[first][0], groups[second][0]

    def grouped(g):
        return "ANSWER:\n" + GROUPED_STYLES["commas"](g)

    cases = {
        "an exam in two slots": {**groups, second: groups[second] + [a]},
        "an exam twice in one slot": {**groups, first: groups[first] + [a]},
        "a missing exam": {**groups, first: [n for n in groups[first] if n != a]},
        "a slot out of range": {(4 if s == second else s): ns for s, ns in groups.items()},
        "slot 0": {(0 if s == first else s): ns for s, ns in groups.items()},
    }
    for what, g in cases.items():
        rec = score_text(it, grouped(g))
        assert rec["category"] == "parse_fail" and "grouped_by_slot" in rec["flags"], (what, rec["category"], rec["parse_detail"])
    texts = {
        "a slot heading twice": grouped({**groups, second: [n for n in groups[second] if n != b]}) + f"\nSlot {first}: {b}",
        "an exam outside the groups": grouped({**groups, first: [n for n in groups[first] if n != a]}) + f"\n{a}",
        "other words in a group": grouped(groups).replace(f"Slot {first}: ", f"Slot {first}: morning: ", 1),
        "text before a heading": grouped(groups).replace(f"Slot {first}:", f"Exams in slot {first}:", 1),
    }
    for what, text in texts.items():
        rec = score_text(it, text)
        assert rec["category"] == "parse_fail" and "grouped_by_slot" in rec["flags"], (what, rec["category"], rec["parse_detail"])


def test_grouped_and_per_exam_lines_never_mix():
    """A block with any `exam: slot` line is read per exam, as before: the slot groups are then extra text, so the
    exams named only in a group are missing (partial), and a complete per-exam answer with a grouped recap is ok."""
    it, answer, pairs = SLOT_ITEMS[0]
    groups = _by_slot(pairs)
    first = next(iter(groups))
    in_group = set(groups[first])
    mixed = f"Slot {first}: {', '.join(groups[first])}\n" + "\n".join(f"{n}: slot {c}" for n, c in pairs if n not in in_group)
    rec = score_text(it, "ANSWER:\n" + mixed)
    assert rec["category"] == "partial" and "grouped_by_slot" not in rec["flags"]
    recap = "\n".join(f"{n}: slot {c}" for n, c in pairs) + f"\n(Slot {first}: {', '.join(groups[first])})"
    rec = score_text(it, "ANSWER:\n" + recap)
    assert rec["category"] == "ok" and rec["parsed"] == answer and "grouped_by_slot" not in rec["flags"]


def test_grouping_is_read_only_on_the_exam_format():
    it, answer, pairs = PEOPLE_BY_K[3]
    rec = score_text(it, "ANSWER:\n" + GROUPED_STYLES["commas"](_by_slot(pairs)))
    assert rec["category"] == "parse_fail" and "grouped_by_slot" not in rec["flags"]
    assert not answer_format(it).grouped


# --- scorer-1.13.0: three-way verdicts after a lead-in -------------------------------------------------------------


@pytest.mark.parametrize("lead", ["It is", "it is", "It's", "It’s", "The statement is", "The answer is", "The conclusion is"])
@pytest.mark.parametrize("word", TFU_WORDS)
def test_three_way_verdict_after_a_lead_in(lead, word):
    for text in (f"ANSWER: {lead} {word}.", f"**ANSWER:** {lead} **{word}**", f'ANSWER: {lead} "{word.lower()}"',
                 f"ANSWER:\n{lead} {word}, as the chain shows."):
        rec = score_text(TFU, "So the chain settles it.\n\n" + text)
        assert (rec["category"], rec["parsed"]) == ("ok", word), (text, rec["parse_detail"])
        assert "verdict_after_lead_in" in rec["flags"] and "undetermined_as_phrase" not in rec["flags"], text
    rec = score_text(TFU, f"{lead} {word}.")  # the whole reply (the direct condition)
    assert rec["parsed"] == word and {"verdict_after_lead_in", "no_answer_marker"} <= set(rec["flags"])


@pytest.mark.parametrize("text", [
    "ANSWER: It is not TRUE",
    "ANSWER: It's not true.",
    "ANSWER: The statement is not FALSE",
    "ANSWER: It is likely TRUE",
    "ANSWER: It is true that the yellow kettle is boiling",
    "ANSWER: It is FALSE that the lamp is on",
    "ANSWER: I think it is TRUE",
    "ANSWER: The lamp is on, so TRUE",
])
def test_three_way_lead_ins_need_the_verdict_word_directly(text):
    rec = score_text(TFU, text)
    assert rec["category"] == "parse_fail" and "verdict_after_lead_in" not in rec["flags"], (text, rec["category"])


def test_lead_ins_on_yes_no_items():
    """1.13.0 left "ANSWER: The answer is YES" unread; since 1.14.0 "The answer is" is a label like any other (flagged
    `label_variant`). The three-way lead-ins ("It is") are still read on three-way items only."""
    it = first_with("ans_yn")
    rec = score_text(it, "ANSWER: The answer is YES")
    assert rec["parsed"] == "YES" and "label_variant" in rec["flags"]
    assert score_text(it, "ANSWER: It is YES")["category"] == "parse_fail"


# --- scorer-1.13.0: spec formats are matched whole ------------------------------------------------------------------


def test_each_spec_format_is_refused_with_its_own_message():
    texts: dict[str, set[str]] = {}
    for it in committed_items("smoke"):
        try:
            answer_format(it)
        except UnsupportedItem as e:
            msg = str(e).split(": ", 1)[1]
            assert f"{it['vertical']} {it['eval_id']} " in msg, (it["item_id"], msg)
            texts.setdefault(msg, set()).add(it["eval_id"] if it["vertical"] == "C" else it["answer_format"])
    # A/H E8, B4/C4 E7, C E6, E E6, and D/F E8's forced answers and resumptions, each with its own text
    assert len(texts) == 6, sorted(texts)
    assert sum("D/F E8" in m for m in texts) == 2 and all(len(fmts) == 1 for fmts in texts.values())


def test_an_unknown_spec_like_format_fails_fast():
    for fmt in ("sat_json (forced prefix: something new)", "sat_json (forced, <= 128 tokens)"):
        with pytest.raises(ValueError, match="unknown answer format") as e:
            answer_format({"item_id": "x", "answer_format": fmt})
        assert not isinstance(e.value, UnsupportedItem)
