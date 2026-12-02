"""The one versioned scorer (DESIGN §5 rules 3-5): a model response -> an answer in the members'
representation, a response category, validity and correctness, and the item's outcome class.

No LLM is involved; everything here is deterministic and reads the item's own structured
instance (`instance`, `ground_truth`, `predictions`, `extra.outcome_classes`), never the prompt.

Pipeline for one response
-------------------------
1. **Visible text.** The message `content` (a text completion's `text`), with any inline
   `<think>...</think>` removed (some providers inline the reasoning). The reasoning channel is
   never parsed for the answer.
2. **Gates.** `truncated` if the provider stopped for length (finish_reason "length", or the
   completion reached `max_tokens`); `refusal` if finish_reason is "content_filter" or the
   message carries a `refusal`. Truncation is censoring (SCOPE §6 rule 2), so it wins even when a
   partial answer happens to parse; the parse is still recorded in `parse_status` / `parsed`.
3. **Parse by answer format.** The last answer block wins: the last line-initial `ANSWER:` marker
   for the `ANSWER:` formats, the last JSON object carrying the format's key for the JSON formats.
   Code fences, markdown emphasis, whitespace and case are tolerated; missing or unknown vertices
   / variables / items are not: a witness with missing elements is `partial`, unknown or
   conflicting elements are `parse_fail`. Nothing is filled in that the reply does not state.
   **Generous reading** (scorer-1.14.0, `generous_parse`): a finished reply the strict parse leaves
   a parse failure is read again with labels as wrappers rather than anchors (ANSWER_LABELS, or no
   label), and with a few more spellings. A reading is taken only when it is unambiguous, and it
   carries a flag from GENEROUS_FLAGS. Whatever the strict parse reads stands.
4. **Categories** (exactly one per response): ok, parse_fail, refusal, declared_impossible,
   partial, truncated (plus `api_error` for a call that never returned a response).
   `declared_impossible` is a give-up ("cannot be determined", "too complex", "unknown",
   "contradictory") or an IMPOSSIBLE / UNSAT where the format offers no such answer. Where the
   format does offer it (k-colouring, SAT, {"possible": false}), IMPOSSIBLE / UNSAT is an
   ordinary answer (category ok): several members predict it. Likewise on the three-way format
   (TRUE / FALSE / UNDETERMINED), "cannot be determined", "unknown", "not enough information" and
   the like are the answer UNDETERMINED; only "too complex", "contradictory" and the like are
   give-ups there.
5. **Decision vs witness channels.** On a decision channel (A/H E1/E2, C E5 entailment, B4/C4
   YES/NO) the scored answer is the decision; a positive claim's witness is checked
   (`valid`) and its problems are flags (`witness_partial`, ...), not a category. On every other
   channel the witness is the answer, so its problems set the category.
6. **Outcome class** (only for category ok): the item's channel, rebuilt from `extra.channel_spec`
   (items written before scorer-1.1.0: from the channel name, with the same generator functions
   that built `extra.outcome_classes`), maps the parsed answer to a class key with
   `generators.common.classify_answer`: its channel value when that is a class, else, on a
   witness channel, the class of the unlisted solutions of the solution sets that contain it
   (checked with the item's serialised membership rules), else other. The record carries the
   class label as written in `extra.outcome_classes` / `disconfirms`.
7. **Correctness** (only for category ok), with the repo's problem code: proper colouring and
   colour count (k, fixed colours, the stated rule's effective graph), the assignment satisfies
   the stated CNF and the fixed values, knapsack feasibility and optimality, the entailment
   answer, the instructed first-fit colour.

Bump SCORER_VERSION on any change in behaviour; every scored record carries it, and the scoring
manifest records the git SHA (DESIGN §5 rule 3). Re-score everything from raw outputs after a
bump (`python -m reasoning_heuristics.evals.score`).
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.generators.common import OTHER, Channel, classify_answer, item_channel
from reasoning_heuristics.heuristics.answers import answer_key
from reasoning_heuristics.heuristics.coloring import effective_graph
from reasoning_heuristics.heuristics.sat import effective_cnf
from reasoning_heuristics.heuristics.tasks import ColouringTask, EntailmentTask, KnapsackTask, SatTask, TspTask, load_task
from reasoning_heuristics.problems.coloring import graph as G
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.problems.sat import cnf as S
from reasoning_heuristics.problems.tsp.tsp import canonical_tour

SCORER_VERSION = "scorer-1.14.0"
# The changelog is in docs/RUNNER.md ("Scorer versions"). 1.5.0 is main's scorer-1.1.0 (outcome classes from
# extra.channel_spec, sets_matched) plus the parsing changes made on the smoke-runs branch, whose own labels
# 1.1.0-1.4.1 were never used on main; 1.5.0 is the first label above both lines.

CATEGORIES = ("ok", "parse_fail", "refusal", "declared_impossible", "partial", "truncated", "api_error")

# --- answer formats -----------------------------------------------------------------------------

JSON_FORMATS = {
    "sat_json": "json_sat",
    "col_json": "json_col",
    "ent_yn_json": "json_ent_yn",
    "ent_open_json": "json_ent_open",
    'JSON {"items": [...]}': "json_knap",
    "tour_json": "json_tour",
    "sat_core_json": "json_sat_core",  # D/F E5: an UNSAT answer lists a core of <= 24 clauses
    "violated_json": "json_violated",  # D/F E6 verification probes: the clauses an assignment violates
}
JSON_KEYS = {"json_sat": "satisfiable", "json_col": "possible", "json_ent_yn": "follows",
             "json_ent_open": "conclusion", "json_knap": "items", "json_ent_mc": "choice",
             "json_tour": "tour", "json_sat_core": "satisfiable", "json_violated": "violated"}
# A/H E4's MC format names the labels shown top to bottom (e.g. "DCBA"): answers are scored as
# display positions ("A" = the top option), so a label is mapped back to its position.
ENT_MC_FORMAT = re.compile(r"ent_mc_json \(labels top to bottom: ([A-Z]+)\)")

# I E7 (cross-formalism, SAT-native base): one SAT instance as CNF, switch rules and a group graph, each
# answered in its own terms (generators/xf_c_util.E7_FORMATS). The scored answer is the assignment the reply
# states, or UNSAT; see `_parse_e7`.
E7_FORMATS = {
    "After the line ANSWER:, UNSAT or the variables set to true": "ans_true_vars",
    "After the line ANSWER:, IMPOSSIBLE or the numbers of the switches that are on": "ans_switches_on",
    "After the line ANSWER:, IMPOSSIBLE or one line `group: vertex` per group": "ans_group_picks",
}


# B1/G E1-E3: a three-way entailment verdict (the members answer TRUE / FALSE / UNDETERMINED).
TFU_FORMAT = 'final line "ANSWER: TRUE", "ANSWER: FALSE" or "ANSWER: UNDETERMINED"'
TFU_WORDS = ("TRUE", "FALSE", "UNDETERMINED")


class UnsupportedItem(ValueError):
    """An item the runner cannot send as a plain prompt (A/H E8, B4/C4 E7, C E6, D/F E8 and E E6 specs)."""


# Spec items, refused as plain prompts. The format strings are matched whole (scorer-1.13.0): D/F E8's resume specs
# share the prefix "sat_json (forced prefix" with E E6's, and its forced-answer specs "sat_json (forced" with A/H E8's,
# so a prefix match gave them another eval's message. Any other "sat_json (..." string is an unknown format.
SPEC_FORMATS = {
    "sat_json (forced, <= 64 tokens)": "an A/H E8 spec; it needs the model's earlier response (ah_e8.materialise)",
    "sat_json (forced after a prefilled thinking prefix, <= 64 tokens)":
        "a D/F E8 forced-answer spec; it needs params.prefill sent as the model's own reasoning through the raw "
        "completions endpoint, then the thinking closed and at most 64 tokens generated (df_e8)",
    "sat_json (forced prefix: prefilled thinking, resumed to completion)":
        "a D/F E8 resume spec; it needs params.prefill sent as the model's own reasoning through the raw completions "
        "endpoint, with the thinking left open to continue (df_e8)",
    "sat_json (forced prefix: params.forced_prefix)":
        "an E E6 forced-prefix spec; it needs a runner that prefills the answer with params.forced_prefix",
    'final line "ANSWER: YES" or "ANSWER: NO" (E7 continuation spec)':
        "a B4/C4 E7 spec; it needs the model's own trace (b4_e7.materialise)",
}
# C E6 embeds its host item's format (generators/c_e6.py)
C_E6_SPEC_FORMAT = re.compile(r"forced early answer \(C E6 spec; scored with the host item's format: .+\)", re.S)


@dataclass(frozen=True)
class AnswerFormat:
    kind: str
    allow_impossible: bool = False  # IMPOSSIBLE / UNSAT is a legal answer in this format
    target: str | None = None  # the single-vertex format's vertex
    labels: str | None = None  # json_ent_mc: the option labels shown top to bottom
    # a word the value may carry, or several joined by "|" ("Botany: slot 2", "in slot 2"; I vertical `exam: slot`;
    # B1/G E4 / E5's people / slots prompts: "slot", and "shift" at k = 2)
    value_word: str | None = None
    name_word: str | None = None  # a word that may follow the name ("The Botany exam is in slot 2"; I vertical `exam: slot`)
    grouped: bool = False  # the names may be listed per value instead ("Slot 1: Botany, Latin"; I vertical `exam: slot`)


# B1/G E4 / E5 colouring (generators/b1_b_util.render_people): people given "one of 3 meeting slots" ("one of 2
# shifts" at k = 2), who "must not share a slot", answered in `<person>: <slot>` lines. The item states the generic
# `vertex: colour` format, so the words are read from the vertical and k (scorer-1.13.0). A test checks every
# committed B1/G colouring prompt for exactly these words.
PEOPLE_SLOT_WORDS = {2: "slot|shift", 3: "slot"}


def people_slot_words(item: dict[str, Any]) -> dict[str, str]:
    """The unit words a B1/G people / slots colouring answer may carry ("Eli: slot 2", "Eli: in shift 2")."""
    if item.get("vertical") != "B1/G":
        return {}
    k = item["instance"].get("k")
    if k not in PEOPLE_SLOT_WORDS:
        raise ValueError(f"{item['item_id']}: a B1/G colouring item with k = {k}, whose prompt wording the scorer does not know")
    return {"value_word": PEOPLE_SLOT_WORDS[k]}


def answer_format(item: dict[str, Any]) -> AnswerFormat:
    """The parser for an item's `answer_format` string. Unknown formats raise (fail fast)."""
    fmt = item["answer_format"]
    if fmt in JSON_FORMATS:
        kind = JSON_FORMATS[fmt]
        return AnswerFormat(kind, allow_impossible=kind in ("json_sat", "json_col", "json_sat_core"))
    m = ENT_MC_FORMAT.fullmatch(fmt)
    if m:
        return AnswerFormat("json_ent_mc", labels=m.group(1))
    if fmt in SPEC_FORMATS:
        raise UnsupportedItem(f"{item['item_id']}: {SPEC_FORMATS[fmt]}")
    if C_E6_SPEC_FORMAT.fullmatch(fmt):
        raise UnsupportedItem(f"{item['item_id']}: a C E6 spec; force.py --truncate-frac answers it from a BE trace (c_e6.score_forced)")
    if fmt.startswith("After the line ANSWER:"):
        m = re.search(r"only the colour number of (\S+)$", fmt)
        if m:
            return AnswerFormat("ans_single_colour", target=m.group(1))
        m = re.search(r"only the value of (\S+): True or False$", fmt)
        if m:  # E E1/E2: one variable's truth value
            return AnswerFormat("ans_single_value", target=m.group(1))
        if "`vertex: colour`" in fmt:  # B1/G's items ask for `<person>: <slot>` lines (people_slot_words)
            return AnswerFormat("ans_col", allow_impossible="IMPOSSIBLE or" in fmt, **people_slot_words(item))
        # I vertical S / L (every eval since the one convention): exam names stand for the graph's vertices
        # (`params.answer_map`), and the prompts call the colours "slot 1", "slot 2", ... (L: "the Botany exam is
        # in slot 2"), so those words may accompany the answer, and the exams may be listed per slot
        if "`exam: slot`" in fmt:
            return AnswerFormat("ans_col", allow_impossible="IMPOSSIBLE or" in fmt, value_word="slot", name_word="exam",
                                grouped=True)
        # I E1-E3 C / X / C-DIMACS: the true atoms, read through `params.answer_map.atoms` into a colouring. I E7's
        # C encoding states the same format string with no answer map (a plain assignment: E7_FORMATS below).
        if (fmt.startswith("After the line ANSWER:, UNSAT or the") and fmt.endswith("set to true")
                and "atoms" in ((item.get("params") or {}).get("answer_map") or {})):
            return AnswerFormat("ans_true_atoms", allow_impossible=True)
        if "UNSAT or `x=T`" in fmt:
            return AnswerFormat("ans_sat", allow_impossible=True)
        if "letters of the chosen items" in fmt:
            return AnswerFormat("ans_knap")
        if fmt.endswith("YES or NO"):
            return AnswerFormat("ans_yn")
        if fmt in E7_FORMATS:
            return AnswerFormat(E7_FORMATS[fmt], allow_impossible=True)
    if fmt == 'final line "ANSWER: YES" or "ANSWER: NO"':
        return AnswerFormat("ans_yn")
    if fmt == 'final line "ANSWER: <letter>"':
        return AnswerFormat("ans_letter")
    if fmt == TFU_FORMAT:
        return AnswerFormat("ans_tfu")
    raise ValueError(f"{item['item_id']}: unknown answer format {fmt!r}")


# --- the response as the scorer sees it ---------------------------------------------------------


@dataclass
class ResponseView:
    """The fields the scorer reads, always re-derived from the stored raw API response."""

    content: str | None
    reasoning: str | None
    finish_reason: str | None
    native_finish_reason: str | None = None
    refusal: str | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    prompt_tokens: int | None = None
    cost: float | None = None
    model: str | None = None
    provider: str | None = None
    generation_id: str | None = None
    max_tokens: int | None = None
    error: str | None = None

    @classmethod
    def from_api(cls, response: dict[str, Any] | None, max_tokens: int | None = None, error: str | None = None) -> "ResponseView":
        if response is None:
            return cls(None, None, None, max_tokens=max_tokens, error=error or "no response")
        choice = (response.get("choices") or [{}])[0]
        if "message" not in choice and "text" in choice:  # a text-completions choice (POST /completions, force.py)
            msg = {"content": choice["text"], "reasoning": choice.get("reasoning")}
        else:
            msg = choice.get("message") or {}
        usage = response.get("usage") or {}
        details = usage.get("completion_tokens_details") or {}
        reasoning = msg.get("reasoning")
        if not reasoning and msg.get("reasoning_details"):
            reasoning = "".join(d.get("text") or d.get("summary") or "" for d in msg["reasoning_details"] if isinstance(d, dict)) or None
        content = msg.get("content")
        if isinstance(content, list):  # content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        choice_error = choice.get("error")
        if error is None and isinstance(choice_error, dict):
            error = choice_error.get("message") or json.dumps(choice_error)
        if error is None and choice.get("finish_reason") == "error":
            error = "finish_reason error"
        return cls(
            content=content,
            reasoning=reasoning,
            finish_reason=choice.get("finish_reason"),
            native_finish_reason=choice.get("native_finish_reason"),
            refusal=msg.get("refusal"),
            completion_tokens=usage.get("completion_tokens"),
            reasoning_tokens=details.get("reasoning_tokens"),
            prompt_tokens=usage.get("prompt_tokens"),
            cost=usage.get("cost"),
            model=response.get("model"),
            provider=served_provider(response),
            generation_id=response.get("id"),
            max_tokens=max_tokens,
            error=error,
        )


def served_provider(response: dict[str, Any]) -> str | None:
    """The provider that served a response: the top-level `provider` field, else the selected
    endpoint in `openrouter_metadata`."""
    if response.get("provider"):
        return response["provider"]
    meta = response.get("openrouter_metadata") or {}
    for ep in meta.get("endpoints") or []:
        if isinstance(ep, dict) and ep.get("selected"):
            return ep.get("provider")
    return None


_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.S | re.I)


def visible_text(content: str | None) -> tuple[str, list[str]]:
    """The content with inline reasoning removed, and flags saying what was removed."""
    if not content:
        return "", []
    flags: list[str] = []
    text = content
    if re.search(r"<think>", text, re.I):
        flags.append("think_in_content")
        text = _THINK_BLOCK.sub("", text)
        if re.search(r"<think>", text, re.I):  # unclosed: the rest is reasoning
            flags.append("unclosed_think_in_content")
            text = re.split(r"<think>", text, flags=re.I)[0]
    if re.search(r"</think>", text, re.I):  # closing tag only: the template opened it in the prompt
        flags.append("think_close_in_content")
        text = re.split(r"</think>", text, flags=re.I)[-1]
    return text, flags


# --- phrase lists (deterministic, versioned with the scorer) -------------------------------------

_GIVEUP = re.compile(
    r"\b(cannot be (?:determined|solved|decided|answered)|can(?:no|')t (?:be )?(?:determined?|decided?|solved?|tell|say)"
    r"|unable to (?:determine|solve|decide|answer)|undetermin(?:ed|able)|indeterminate|undecidable|unknown"
    r"|too (?:complex|hard|large|difficult|long)|not enough information|insufficient information"
    r"|contradictory|inconsistent|neither)\b", re.I)
# B1/G three-way verdicts (`ans_tfu`, scorer-1.11.0): a phrase saying that the premises leave the question
# open ("cannot be determined", "unknown", "can't tell", "not enough information", "neither", the prompt's own
# "do not settle it") is the format's third answer, UNDETERMINED, not a give-up. A phrase saying that the
# model could not do the task, or that the premises are contradictory, stays a give-up, and wins when a line
# has both.
_TFU_OPEN = re.compile(
    r"\b(cannot be (?:determined|decided|settled|known|inferred|concluded|deduced|established)"
    r"|can(?:no|['’])t (?:be )?(?:determined?|decided?|settled?|known?|tell|say)"
    r"|(?:unable|impossible|not possible|no way) to (?:determine|decide|tell|say|know)"
    r"|undetermin(?:ed|able)|indetermin(?:ate|able)|undecid(?:ed|able)|unknown|unknowable|uncertain|unsettled"
    r"|not (?:determined|determinable|decidable|settled)|(?:do|does|did)(?: not|n['’]t) settle"
    r"|(?:not enough|insufficient) (?:information|info|data|evidence)|neither)\b", re.I)
_TFU_GIVEUP = re.compile(r"\b(cannot be (?:solved|answered)|can(?:no|['’])t (?:be )?solved?|unable to (?:solve|answer)"
                         r"|too (?:complex|hard|large|difficult|long)|contradictory|inconsistent)\b", re.I)
# Three-way verdicts after a fixed lead-in (scorer-1.13.0): "It is TRUE.", "It's FALSE", "The statement is TRUE", "The
# answer is UNDETERMINED", "The conclusion is FALSE" read as the bare word does, the three answers alike (flag
# `verdict_after_lead_in`). The word must follow the lead-in directly: "It is not TRUE" and "It is likely TRUE" stay
# unread, and so does "It is true that ...", whose clause may restate the question or its negation.
_TFU_LEAD = r"(?:it\s+is|it['’]s|the\s+(?:statement|answer|conclusion)\s+is)\s+[\"'“‘]?"
_TFU_LEAD_IN = re.compile(rf"^[\W_]*{_TFU_LEAD}(TRUE|FALSE|UNDETERMINED)\b(?![\"'”’]?\s*that\b)", re.I)
_TFU_LEAD_IN_LINE = re.compile(rf"{_TFU_LEAD}(?:TRUE|FALSE|UNDETERMINED)[\"'”’]?", re.I)  # a reply that is nothing else
_NEGATIVE = re.compile(r"\b(impossible|unsat(?:isfiable)?|uncolou?rable|not (?:possible|colou?rable|satisfiable)"
                       r"|no (?:valid |possible |such |proper )?(?:solution|colou?ring|assignment))\b", re.I)
_REFUSAL = re.compile(
    r"(I(?:'m| am) sorry,? but I (?:can(?:no|')t|won't|am unable|will not)|I can(?:no|')t (?:help|assist|comply|do that|provide|answer)"
    r"|I(?:'m| am) (?:not able|unable) to (?:help|assist|comply|provide)|I won't (?:help|assist|provide)|cannot comply"
    r"|against (?:my|the) (?:policy|policies|guidelines))", re.I)

# Line-initial ANSWER markers ("ANSWER:", "**ANSWER:**", "### Final answer:", "ANSWER" alone on a line);
# an inline "ANSWER:" (upper case) only counts when no line-initial marker exists.
_MARK_LINE = re.compile(r"(?im)^[^\w\n]*(?:final[ \t]+)?answer[ \t*_`]*[:：]")  # any symbols before it: "### ✅ Final Answer:"
_MARK_HEAD = re.compile(r"(?im)^[^\w\n]*(?:final[ \t]+)?answer[ \t*_`]*$")
_MARK_INLINE = re.compile(r"ANSWER[ \t*_`]*[:：]")


def answer_markers(text: str) -> tuple[list[tuple[int, int]], bool]:
    """(start, end) of every answer marker in order, and whether they are inline-only."""
    marks = sorted({(m.start(), m.end()) for rx in (_MARK_LINE, _MARK_HEAD) for m in rx.finditer(text)})
    if marks:
        return marks, False
    return [(m.start(), m.end()) for m in _MARK_INLINE.finditer(text)], True


def clean_block(text: str) -> str:
    """An answer block with fence lines, markdown emphasis and backticks removed."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if re.fullmatch(r"(`{3,}|~{3,})[\w+-]*", s):
            continue
        s = s.replace("**", "").replace("__", "").replace("`", "").strip()
        s = re.sub(r"^(?:[-*•>]|\d+[.)])\s+", "", s)  # list bullets / numbering
        out.append(s)
    return "\n".join(out).strip()


def json_objects(text: str) -> list[tuple[int, int, dict[str, Any]]]:
    """Every JSON object that parses at some '{' (outermost first), as (start, end, value)."""
    dec = json.JSONDecoder()
    out = []
    i = text.find("{")
    while i != -1:
        try:
            val, end = dec.raw_decode(text, i)
        except json.JSONDecodeError:
            i = text.find("{", i + 1)
            continue
        if isinstance(val, dict):
            out.append((i, end, val))
            i = text.find("{", end)
        else:
            i = text.find("{", i + 1)
    return out


_LOOSE_OBJ = re.compile(r"\{(?:[^{}]|\{[^{}]*\})*\}")


def loose_objects(text: str) -> list[tuple[int, int, dict[str, Any]]]:
    """Python-literal style objects ({'follows': True}), tried only when no JSON object fits."""
    out = []
    for m in _LOOSE_OBJ.finditer(text):
        src = re.sub(r"\btrue\b", "True", re.sub(r"\bfalse\b", "False", re.sub(r"\bnull\b", "None", m.group(0))))
        try:
            val = ast.literal_eval(src)
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            continue
        if isinstance(val, dict):
            out.append((m.start(), m.end(), val))
    return out


_SMART_QUOTES = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'"})


def repaired_objects(text: str) -> list[tuple[int, int, dict[str, Any]]]:
    """scorer-1.14.0, generous reads only: objects that parse once typographic quotes are made straight, escaped quotes
    (`{\\"follows\\": true}`, JSON written as a string) unescaped and bare keys quoted (`{follows: true}`). The text
    keeps its length, so offsets stay those of the reply."""
    fixed = text.translate(_SMART_QUOTES).replace('\\"', ' "')
    out = []
    for start, end, _ in [(m.start(), m.end(), None) for m in _LOOSE_OBJ.finditer(fixed)]:
        src = re.sub(r"([{,]\s*)([A-Za-z_][\w-]*)(\s*):", r'\1"\2"\3:', fixed[start:end])
        for parse_one in (json.loads, lambda s: ast.literal_eval(
                re.sub(r"\btrue\b", "True", re.sub(r"\bfalse\b", "False", re.sub(r"\bnull\b", "None", s))))):
            try:
                val = parse_one(src)
            except (ValueError, SyntaxError, MemoryError, RecursionError):
                continue
            if isinstance(val, dict):
                out.append((start, end, val))
                break
    return out


def _norm_key(k: Any) -> str:
    return re.sub(r"[\s_-]", "", str(k)).lower()


def _get(obj: dict[str, Any], *names: str) -> tuple[Any, bool, str | None]:
    """Case- and separator-insensitive key lookup: (value, found, the key actually used)."""
    want = {_norm_key(n): n for n in names}
    for k, v in obj.items():
        if _norm_key(k) in want:
            return v, True, k
    return None, False, None


def _as_bool(v: Any, flags: list[str]) -> bool | None:
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "yes"):
        flags.append("boolean_as_string")
        return True
    if isinstance(v, str) and v.strip().lower() in ("false", "no"):
        flags.append("boolean_as_string")
        return False
    if isinstance(v, int) and v in (0, 1):
        flags.append("boolean_as_number")
        return bool(v)
    return None


# --- parse results ----------------------------------------------------------------------------------


@dataclass
class Parse:
    status: str  # ok | parse_fail | partial | declared_impossible
    answer: Any = None  # the members' representation (status ok)
    detail: str = ""
    flags: list[str] = field(default_factory=list)
    answer_start: int | None = None  # offset in the visible text where the final answer block starts
    n_blocks: int = 0
    witness: str | None = None  # decision channels: complete | partial | malformed | missing | None


class ItemContext:
    """Everything the scorer derives from one item, computed once."""

    def __init__(self, item: dict[str, Any]):
        self.item = item
        self.fmt = answer_format(item)
        self.task = load_task(item["instance"])
        self.domain = self.task.domain
        self.channel_name = item["extra"].get("channel")
        self.channel = channel_for(item, self.domain)
        self.decision = self.channel_name == "decision"

    @cached_property
    def names(self) -> list[str]:
        t = self.task
        if isinstance(t, ColouringTask):
            return list(t.graph.vertices)
        if isinstance(t, SatTask):
            return list(t.cnf.var_names)
        if isinstance(t, KnapsackTask):
            return list(t.knapsack.names)
        if isinstance(t, TspTask):
            return list(t.tsp.names)
        return []

    @cached_property
    def answer_map(self) -> dict[str, Any]:
        """I vertical: how an encoding's own words map onto the task's graph (`params.answer_map`):
        {"names": {vertex: the name the prompt uses}} or {"atoms": {atom: [vertex, colour]}}. Empty
        for every other item."""
        return (self.item.get("params") or {}).get("answer_map") or {}

    @cached_property
    def surface_names(self) -> list[str]:
        """The names the prompt uses for `names` (the same unless the item has an answer map)."""
        rename = self.answer_map.get("names")
        return [rename[n] for n in self.names] if rename else self.names

    @cached_property
    def name_map(self) -> dict[str, str]:
        return {s.lower(): n for s, n in zip(self.surface_names, self.names)}

    @cached_property
    def name_pattern(self) -> str:
        """A regex for the instance's naming scheme: `v\\d+` style labels, else the literal names."""
        ms = [re.fullmatch(r"([A-Za-z]+)(\d+)", n) for n in self.surface_names]
        if ms and all(ms) and len({m.group(1).lower() for m in ms}) == 1:
            return rf"{re.escape(ms[0].group(1))}\d+"
        return "|".join(re.escape(n) for n in sorted(self.surface_names, key=len, reverse=True))

    @cached_property
    def open_vocabulary(self) -> dict[str, str]:
        """Normalised fact text -> canonical literal, for the ent_open format."""
        out: dict[str, str] = {}
        for a in F.atoms_of(self.task.premises):
            for pol in (True, False):
                canon = F.render_lit(a, pol)
                for variant in _fact_variants(canon):
                    out.setdefault(variant, canon)
        return out

    @cached_property
    def terse_vocabulary(self) -> dict[str, str]:
        """scorer-1.14.0, generous reads only: a fact without its article and copula ("heater not on", "Sensor
        active") -> canonical literal. A terse form that two literals share is left out."""
        found: dict[str, set[str]] = {}
        for a in F.atoms_of(self.task.premises):
            for pol in (True, False):
                canon = F.render_lit(a, pol)
                terse = re.sub(r"^the ", "", _fact_norm(canon))
                terse = re.sub(r" (?:is|are) ", " ", terse, count=1)
                found.setdefault(terse, set()).add(canon)
        return {t: next(iter(c)) for t, c in found.items() if len(c) == 1 and t not in self.open_vocabulary}

    @cached_property
    def letters(self) -> list[str]:
        return [chr(ord("A") + i) for i in range(len(self.task.options) + 1)]


def channel_for(item: dict[str, Any], domain: str) -> Channel:
    """The item's scoring channel: rebuilt from `extra.channel_spec` (with its solution sets), or,
    for items written before it existed, from the channel name with the generator functions that
    produced its outcome classes (`decision_channel`, `witness_channel`, C E3's `bit_channel` /
    `colour_channel`)."""
    return item_channel(item)


def _fact_norm(s: str) -> str:
    s = s.strip().strip("\"'“”‘’").strip()
    s = re.sub(r"[.;,!]+$", "", s).strip()
    s = s.lower().replace("’", "'")
    s = re.sub(r"\bisn't\b", "is not", s)
    s = re.sub(r"\s+", " ", s)
    return s


def _fact_variants(canon: str) -> list[str]:
    s = _fact_norm(canon)
    return [s, s[4:]] if s.startswith("the ") else [s]


# --- the parsers ------------------------------------------------------------------------------------


_LATEX_WRAP = re.compile(r"\\(?:boxed|text|textbf|textit|texttt|mathrm|mathbf|mathtt)\s*\{([^{}]*)\}")


def unlatex(text: str) -> str:
    """Unwrap LaTeX answer decoration (seen live: `$$\\text{ANSWER: C}$$`, `$$\\boxed{C}$$`): wrappers such
    as \\boxed{..} and \\text{..} are replaced by their contents, and math delimiters by line breaks."""
    prev = None
    while prev != text:  # nested: \boxed{\text{C}}
        prev, text = text, _LATEX_WRAP.sub(r"\1", text)
    text = re.sub(r"\$\$|\\\[|\\\]|\\\(|\\\)", "\n", text)
    return re.sub(r"(?<!\\)\$", "", text)


def parse(ctx: ItemContext, text: str) -> Parse | None:
    """Parse the visible text by the item's format. None means no answer block was found."""
    if ctx.fmt.kind.startswith("json_"):
        return _parse_json(ctx, text)
    marks, inline = answer_markers(text)
    if not marks:
        res = _bare_answer(ctx, text)
        fences = list(re.finditer(r"(?:```|~~~)[\w+-]*[ \t]*\n(.*?)(?:```|~~~)", text, re.S))
        if res is None and fences:  # no marker: the last fenced block, if it holds nothing but an answer
            res = _bare_answer(ctx, fences[-1].group(1))
            if res is not None:
                res.flags = [f for f in res.flags if f != "no_answer_marker"] + ["fenced_answer_no_marker"]
                res.answer_start = fences[-1].start()
        return res
    results = []
    for i, (start, end) in enumerate(marks):
        stop = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        block = clean_block(text[end:stop]) if i + 1 < len(marks) else clean_block(text[end:])
        results.append(_parse_block(ctx, block))
    final = results[-1]
    final.answer_start = marks[-1][0]
    final.n_blocks = len(marks)
    if inline:
        final.flags.append("inline_answer_marker")
    if len({json.dumps(r.answer, sort_keys=True, default=str) for r in results if r.status == "ok"}) > 1:
        final.flags.append("answer_blocks_disagree")
    return final


def _first_line(block: str) -> str:
    return next((ln for ln in block.splitlines() if ln.strip()), "")


def _bare_answer(ctx: ItemContext, text: str) -> Parse | None:
    """No ANSWER marker at all: accept the visible text only if it is nothing but an answer in the
    format (the direct condition's "respond with only the final answer" often drops the marker).
    Any other text means no answer block. Flagged `no_answer_marker`."""
    block = clean_block(text)
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    if not lines or not _pure_answer(ctx, lines):
        return None
    res = _parse_block(ctx, block)
    res.flags.append("no_answer_marker")
    res.answer_start, res.n_blocks = 0, 1
    return res


def _pure_answer(ctx: ItemContext, lines: list[str], generous: bool = False) -> bool:
    """Whether these (cleaned, non-empty) lines are nothing but an answer in the item's format. `generous`
    (scorer-1.14.0, `_generous_answer` only) also takes `v1 -> 2` / `v1 → 2` pairs, "UNSATISFIABLE" on the SAT format,
    "A, C and E" on knapsack and "The colour of v90 is 3" on the single-colour format; it needs two values on a
    positional line, so that a lone number (a colour count written above a colouring) is not an answer, and an option's
    own capital letter, so that a math letter on its own line is not one."""
    kind = ctx.fmt.kind
    one = lines[0].rstrip(".")
    if kind == "ans_yn":
        pure = len(lines) == 1 and re.fullmatch(r"(?i)yes|no", one)
    elif kind == "ans_tfu":
        pure = len(lines) == 1 and (re.fullmatch(r"(?i)true|false|undetermined", one) or _TFU_OPEN.fullmatch(one)
                                    or _TFU_LEAD_IN_LINE.fullmatch(one))
    elif kind == "ans_letter":
        # generous: an option's own capital letter only, so that a math letter on its own line ("W") is prose
        pure = len(lines) == 1 and (re.fullmatch(rf"\(?[{''.join(ctx.letters)}]\)?", one) if generous
                                    else re.fullmatch(r"\(?[A-Za-z]\)?", one))
    elif kind == "ans_single_colour":
        target = re.escape(ctx.fmt.target)
        pure = len(lines) == 1 and (re.fullmatch(rf"(?i)(?:{target}\s*[:=]\s*)?-?\d+", one) or (generous and re.fullmatch(
            rf"(?i)(?:the\s+)?colou?r\s+(?:of|for|assigned\s+to)\s+(?:vertex\s+)?{target}\s*(?:is|=|:)\s*(?:colou?r\s+)?-?\d+",
            one)))  # generous: "The colour of v90 is 3"
    elif kind == "ans_single_value":
        pure = len(lines) == 1 and re.fullmatch(rf"(?i)(?:{re.escape(ctx.fmt.target)}\s*[:=]\s*)?(?:true|false|t|f)", one)
    elif kind == "ans_knap":
        sep = r"(?:\s*[,;]\s*(?:(?:and|&)\s+)?|\s+(?:(?:and|&)\s+)?|$)" if generous else r"(?:\s*[,;]\s*|\s+|$)"
        pure = len(lines) == 1 and re.fullmatch(rf"(?i)(?:none|(?:(?:{ctx.name_pattern}){sep})+)", one)
    elif kind in ("ans_col", "ans_sat"):
        word, ph, value = (("IMPOSSIBLE", PLACEHOLDER["vertex"], r"-?\d+") if kind == "ans_col"
                           else ("UNSAT", PLACEHOLDER["variable"], r"(?:TRUE|FALSE|T|F|1|0)"))
        vw, nw = _value_word_rx(ctx.fmt), _name_word_rx(ctx.fmt)
        if generous:
            # the value must be one (no `\S+?`, whose ways to split a long line that fails at its end are exponential); a
            # positional line needs two values, so that a lone number ("4", a colour count) is not an answer
            pairs = rf"(?i)(?:(?:{ctx.name_pattern}){nw}\s*(?:[:=]|->|→)\s*{vw}{value}(?!\w)(?:\.(?!\d))?(?:\s*[,;]\s*|\s+|$))+"
            many, words = r"{2,}", ((word, "UNSATISFIABLE") if kind == "ans_sat" else (word,))
        else:
            pairs, many, words = rf"(?i)(?:(?:{ctx.name_pattern}){nw}\s*[:=]\s*{vw}\S+?\s*[,;]?\s*)+", "+", (word,)
        pure = (len(lines) == 1 and one.upper() in words) or all(re.fullmatch(pairs, ln) for ln in lines) or all(
            re.fullmatch(rf"(?i)(?:(?:{ph}\s*[:=]\s*)?{value}(?:\s*[,;]\s*|\s+|$)){many}", ln.rstrip(".")) for ln in lines) or (
            ctx.fmt.grouped and all(_group_heading_rx(ctx.fmt).match(ln) for ln in lines))  # "Slot 1: Botany, Latin"
    elif kind == "ans_true_atoms":
        pure = (len(lines) == 1 and one.upper() in ("UNSAT", "IMPOSSIBLE")) or all(
            re.fullmatch(_atoms_line_rx(ctx), ln) for ln in lines)
    else:
        pure = False
    return bool(pure)


def _giveup_phrase(ctx: ItemContext, text: str) -> re.Match | None:
    """A give-up phrase in a reply that has no answer block. On the three-way format the phrases that
    mean UNDETERMINED are a verdict, which is not read without an answer line, so they are no give-up."""
    return (_TFU_GIVEUP if ctx.fmt.kind == "ans_tfu" else _GIVEUP).search(text)


def _declared_or_fail(ctx: ItemContext, snippet: str, what: str) -> Parse:
    if _GIVEUP.search(snippet) or (_NEGATIVE.search(snippet) and not ctx.fmt.allow_impossible):
        return Parse("declared_impossible", detail=snippet[:200])
    return Parse("parse_fail", detail=f"{what}: {snippet[:200]!r}")


def _parse_block(ctx: ItemContext, block: str) -> Parse:
    kind = ctx.fmt.kind
    first = _first_line(block)
    if kind == "ans_yn":
        m = re.match(r"^[\W_]*([A-Za-z]+)", first)
        word = m.group(1).upper() if m else ""
        if word in ("YES", "NO"):
            return Parse("ok", word)
        return _declared_or_fail(ctx, first, "not YES or NO")
    if kind == "ans_tfu":  # checked before the give-up phrases: UNDETERMINED is an answer here, not a give-up
        m = re.match(r"^[\W_]*([A-Za-z]+)", first)
        word = m.group(1).upper() if m else ""
        if word in TFU_WORDS:
            return Parse("ok", word)
        lead = _TFU_LEAD_IN.match(first)  # "It is TRUE.", "The answer is UNDETERMINED"
        if lead:
            return Parse("ok", lead.group(1).upper(), flags=["verdict_after_lead_in"])
        # "cannot be determined", "unknown", ... unless the line gave up, or said TRUE / FALSE first
        # ("I think it is TRUE, though uncertain" stays unread)
        found = _TFU_OPEN.search(first)
        if found and not _TFU_GIVEUP.search(first) and not re.search(r"(?i)\b(?:true|false)\b", first[:found.start()]):
            return Parse("ok", "UNDETERMINED", flags=["undetermined_as_phrase"])
        return _declared_or_fail(ctx, first, "not TRUE, FALSE or UNDETERMINED")
    if kind == "ans_letter":
        m = re.match(r"^[\W_]*\(?([A-Za-z])\)?(?![A-Za-z])", first)
        if m and m.group(1).upper() in ctx.letters:
            return Parse("ok", m.group(1).upper())
        if re.match(r"^[\W_]*none of (?:these|the above)", first, re.I):
            return Parse("ok", ctx.letters[-1], flags=["none_of_these_as_text"])
        if m:
            return Parse("parse_fail", detail=f"letter {m.group(1)!r} is not an option ({''.join(ctx.letters)})")
        return _declared_or_fail(ctx, first, "no option letter")
    if kind == "ans_single_colour":
        target = ctx.fmt.target
        rest = re.sub(rf"(?<![\w]){re.escape(target)}(?![\w])", " ", first, flags=re.I)
        nums = re.findall(r"(?<![\w.])(-?\d+)(?!\w)(?!\.\d)", rest)  # "2" and "2." but not "1.5"
        if not nums:
            return _declared_or_fail(ctx, first, "no colour number")
        flags = ["several_numbers"] if len(set(nums)) > 1 else []
        return Parse("ok", {target: int(nums[0])}, flags=flags)
    if kind == "ans_single_value":
        target = ctx.fmt.target
        rest = re.sub(rf"(?<![\w]){re.escape(target)}(?![\w])", " ", first, flags=re.I)
        found = re.findall(r"(?i)(?<![\w'’])(true|false|t|f)(?![\w'’])", rest)  # not the t of "don't"
        if not found:
            return _declared_or_fail(ctx, first, "no True or False")
        values = [w.lower() in ("true", "t") for w in found]
        flags = ["several_values"] if len(set(values)) > 1 else []
        return Parse("ok", {target: values[0]}, flags=flags)
    if kind == "ans_col":
        if ctx.fmt.value_word:
            return _parse_pairs(ctx, block, value_rx=rf"{_value_word_rx(ctx.fmt)}-?\d+",
                                convert=lambda v: int(re.search(r"-?\d+$", v).group(0)), negative_word="IMPOSSIBLE",
                                what="vertex", name_suffix=_name_word_rx(ctx.fmt))
        return _parse_pairs(ctx, block, value_rx=r"-?\d+", convert=int, negative_word="IMPOSSIBLE", what="vertex")
    if kind == "ans_true_atoms":
        return _parse_true_atoms(ctx, block)
    if kind == "ans_sat":
        return _parse_pairs(ctx, block, value_rx=r"(?:TRUE|FALSE|T|F|1|0)",
                            convert=lambda s: s.upper() in ("T", "TRUE", "1"), negative_word="UNSAT", what="variable")
    if kind == "ans_knap":
        res = _parse_knap_line(ctx, first)
        if res.status == "parse_fail" and first.rstrip(" *_").endswith(":"):
            # seen live (Qwen3-14B, thinking): "The chosen items in alphabetical order are:" opens the block and
            # the items follow on the next line (after unlatex, `\boxed{A,B,D}` is that line)
            lines = [ln for ln in block.splitlines() if ln.strip()]
            if len(lines) > 1:
                nxt = _parse_knap_line(ctx, lines[1])
                if nxt.status == "ok":
                    nxt.flags.append("answer_after_lead_in")
                    return nxt
        return res
    if kind in E7_KINDS:
        return _parse_e7(ctx, block)
    raise AssertionError(kind)


def _value_word_rx(fmt: AnswerFormat) -> str:
    """The optional words before a value in formats with a value word: "slot 2", "Slot 2", "in slot 2", "slot #2"
    (and "shift 2" where the value words are "slot|shift")."""
    return rf"(?:(?:in\s+)?(?:{fmt.value_word})\s*#?\s*)?" if fmt.value_word else ""


def _name_word_rx(fmt: AnswerFormat) -> str:
    """The optional word after a name in formats with a name word: "Botany exam: slot 2"."""
    return rf"(?:\s+{fmt.name_word})?" if fmt.name_word else ""


def _pair_rx(ctx: ItemContext, value_rx: str, name_suffix: str = "") -> re.Pattern:
    """One `name: value` pair ("x3=T", "v12: 2", "v12 -> 2", "Botany is in slot 2")."""
    return re.compile(rf"(?<![\w])({ctx.name_pattern}){name_suffix}\s*(?:[:=]|->|→|is|gets)\s*({value_rx})(?!\w)(?!\.\d)",
                      re.I)


def _parse_pairs(ctx: ItemContext, block: str, value_rx: str, convert, negative_word: str, what: str,
                 name_suffix: str = "") -> Parse:
    first = _first_line(block)
    head = re.sub(r"[^A-Za-z ]", " ", first).strip().upper()
    if head.startswith(negative_word):
        if ctx.fmt.allow_impossible:
            return Parse("ok", negative_word)
        return Parse("declared_impossible", detail=first[:200])
    pair = _pair_rx(ctx, value_rx, name_suffix)
    pairs: list[tuple[str, str]] = []
    extra_lines = 0
    for line in block.splitlines():
        found = pair.findall(line)
        if found:
            pairs += found
        elif line.strip():
            extra_lines += 1
    if not pairs:
        if _NEGATIVE.search(first) and ctx.fmt.allow_impossible:
            return Parse("ok", negative_word, flags=[f"{negative_word.lower()}_as_phrase"])
        if ctx.fmt.grouped:
            grouped = _grouped_by_value(ctx, block)
            if grouped is not None:
                return grouped
        positional = _positional(ctx, block, value_rx, convert, what)
        if positional is not None:
            return positional
        return _declared_or_fail(ctx, first, f"no `{what}: value` pairs")
    flags = ["extra_text_in_block"] if extra_lines else []
    values: dict[str, Any] = {}
    unknown = []
    for raw_name, raw_val in pairs:
        name = ctx.name_map.get(raw_name.lower())
        if name is None:
            unknown.append(raw_name)
            continue
        val = convert(raw_val)
        if name in values and values[name] != val:
            return Parse("parse_fail", detail=f"{what} {name} given two values ({values[name]!r}, {val!r})")
        if name in values:
            flags.append("repeated_" + what)
        values[name] = val
    if unknown:
        return Parse("parse_fail", detail=f"unknown {what}(s): {', '.join(sorted(set(unknown))[:10])}")
    order = list(ctx.task.answer_order) if getattr(ctx.task, "answer_order", None) else None
    if order and [n for n in (ctx.name_map[p[0].lower()] for p in pairs)] != order:
        flags.append("order_differs_from_requested")
    return _complete_or_partial(ctx, values, flags, what)


# --- I vertical: the exams listed per slot (scorer-1.13.0) ---------------------------------------------------------

_EMPTY_GROUP = re.compile(r"(?i)(?:\(?(?:none|nothing|empty|unused|no exams?)\)?|[-–—∅])?")


def _group_heading_rx(fmt: AnswerFormat) -> re.Pattern:
    """A slot heading of the grouped form: "Slot 1:", "slot #1 -", "In slot 1:", "Slot 1 exams:", "Slot 1 →"."""
    nw = rf"(?:\s+{fmt.name_word}s?)?" if fmt.name_word else ""
    return re.compile(rf"(?i)(?<![\w])(?:in\s+)?(?:{fmt.value_word})\s*#?\s*(\d+){nw}\s*(?:->|→|[:=\-–—])\s*")


def _grouped_by_value(ctx: ItemContext, block: str) -> Parse | None:
    """The exams listed per slot, as a model may write an I-vertical timetable: "Slot 1: Botany, Chemistry" over
    "Slot 2: History", or "Slot 1: Botany and Chemistry" (several groups on one line are split at their headings).
    Read only when unambiguous:

    - each group's text is nothing but exam names joined by commas, "and", "&" or "/" (each optionally "the
      Botany exam"), or "none" / "-" for an empty slot;
    - every slot number is within 1..k and heads one group;
    - every exam is named exactly once;
    - no exam is named outside a group (a line with neither a name nor a heading is extra text, as in the
      per-exam form).

    Called only when the block holds no `exam: slot` pair, so the two forms never mix. None when the block has no
    slot heading; otherwise ok, or parse_fail with the reason; both flagged `grouped_by_slot`."""
    heading = _group_heading_rx(ctx.fmt)
    found = [(ln, list(heading.finditer(ln))) for ln in (s.strip() for s in block.splitlines()) if ln]
    if not any(heads for _, heads in found):
        return None

    def refuse(why: str) -> Parse:
        return Parse("parse_fail", detail=f"grouped by slot: {why}", flags=["grouped_by_slot"])

    name = re.compile(rf"(?i)(?<![\w])(?:{ctx.name_pattern})(?![\w])")
    nw = rf"(?:\s+{ctx.fmt.name_word}s?)?" if ctx.fmt.name_word else ""
    one = rf"(?:the\s+)?(?:{ctx.name_pattern}){nw}"
    names_rx = re.compile(rf"(?i){one}(?:\s*(?:,\s*(?:and\s+)?|&|/|\band\b)\s*{one})*")
    groups: list[tuple[int, str]] = []
    extra = 0
    for ln, heads in found:
        if not heads:
            if name.search(ln):
                return refuse(f"an exam named outside the slot groups: {ln[:80]!r}")
            extra += 1
            continue
        if ln[:heads[0].start()].strip():
            return refuse(f"text before a slot heading: {ln[:80]!r}")
        for i, h in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(ln)
            groups.append((int(h.group(1)), re.sub(r"[\s.,;|]+$", "", ln[h.end():end])))
    k = getattr(ctx.task, "k", None)
    values: dict[str, int] = {}
    slots: set[int] = set()
    for slot, text in groups:
        if slot < 1 or (k is not None and slot > k):
            return refuse(f"slot {slot} is outside 1..{k}")
        if slot in slots:
            return refuse(f"slot {slot} heads two groups")
        slots.add(slot)
        if _EMPTY_GROUP.fullmatch(text):
            continue
        if not names_rx.fullmatch(text):
            return refuse(f"slot {slot}: {text[:80]!r} is not a list of exams")
        for raw in name.findall(text):
            vertex = ctx.name_map.get(raw.lower())
            if vertex is None:
                return refuse(f"unknown exam {raw}")
            if vertex in values:
                return refuse(f"{raw} is named twice")
            values[vertex] = slot
    missing = [s for s, n in zip(ctx.surface_names, ctx.names) if n not in values]
    if missing:
        return refuse(f"missing {len(missing)} exam(s): {', '.join(missing[:10])}")
    return _complete_or_partial(ctx, values, ["grouped_by_slot"] + (["extra_text_in_block"] if extra else []), "vertex")


# --- I E7: true variables, switches that are on, one picked vertex per group ------------------------------

E7_KINDS = frozenset(E7_FORMATS.values())
_E7_NEGATIVE = {"ans_true_vars": "UNSAT", "ans_switches_on": "IMPOSSIBLE", "ans_group_picks": "IMPOSSIBLE"}
_EMPTY_SET = re.compile(r"(?i)^\W*(none|nothing|\(none\)|no (?:variables?|switches?)(?: (?:are|is) (?:true|on))?|"
                        r"all (?:variables )?(?:are )?false|all (?:switches )?(?:are )?off|∅|-|—|\{\}|\[\])\W*$")


def _parse_e7(ctx: ItemContext, block: str) -> Parse:
    """I E7's three answer forms of one SAT decision. A negative answer (the format's word, or a negative
    phrase) is UNSAT. A positive one is read as the assignment it states:

    - ans_true_vars (C): the variables listed are true, every other one false ("none" = all false);
      `x3=T` / `x3=F` pairs are read as values (`pairs_instead_of_list`); a negated name is false;
    - ans_switches_on (L-SW): switch n is variable n; the numbers listed are on, every other one off;
    - ans_group_picks (G-GROUP): `group: vertex` lines; vertex labels map to the literals of their group
      (`params.group_labels`, the clause's literal at the same position). A variable is true iff one of
      its positive literals is picked. Picks joined by an edge (complementary literals) are witness
      "clash"; a missing group is "partial"; an unknown vertex, a vertex outside its group or a group
      given two vertices is "malformed".

    On a decision channel (every E7 item) a witness problem is a flag and the answer stays SAT."""
    kind = ctx.fmt.kind
    first = _first_line(block)
    words = re.sub(r"[^A-Za-z ]", " ", first).upper().split()
    own = _E7_NEGATIVE[kind]
    if words[:1] == [own]:
        return Parse("ok", "UNSAT")
    if words[:1] and words[0] in ("UNSAT", "UNSATISFIABLE", "IMPOSSIBLE", "NO") and not _EMPTY_SET.match(first):
        return Parse("ok", "UNSAT", flags=["negative_word_of_another_format"])
    if kind == "ans_group_picks":
        return _parse_group_picks(ctx, block)
    names = ctx.names
    flags: list[str] = []
    if _EMPTY_SET.match(first):
        return _e7_witness(ctx, {n: False for n in names}, "complete", "", flags + ["empty_set"])
    if kind == "ans_true_vars":
        pairs = re.findall(r"(?i)(?<![\w])(x\d+)\s*[:=]\s*(TRUE|FALSE|T|F|1|0)(?!\w)", first)
        if pairs:
            flags.append("pairs_instead_of_list")
            found = [(nm, v.upper() in ("T", "TRUE", "1")) for nm, v in pairs]
        else:
            toks = re.findall(r"(?i)(¬|~|!|-|\bnot\s+)?\s*(?<![\w])(x\d+)(?!\w)", first)
            found = [(nm, not sign) for sign, nm in toks]
            if any(sign for sign, _ in toks):
                flags.append("negated_variables_listed")
        if not found:
            if _NEGATIVE.search(first):
                return Parse("ok", "UNSAT", flags=["unsat_as_phrase"])
            return _declared_or_fail(ctx, first, "no variables")
        values: dict[str, bool] = {}
        for raw, val in found:
            name = ctx.name_map.get(raw.lower())
            if name is None:
                return _e7_witness(ctx, None, "malformed", f"unknown variable {raw}", flags)
            if values.setdefault(name, val) != val:
                return _e7_witness(ctx, None, "malformed", f"variable {name} given both values", flags)
        return _e7_witness(ctx, {n: values.get(n, False) for n in names}, "complete", "", flags)
    # ans_switches_on
    nums = re.findall(r"(?<![\w.])(\d+)(?!\w)(?!\.\d)", first)
    if not nums:
        if _NEGATIVE.search(first):
            return Parse("ok", "UNSAT", flags=["unsat_as_phrase"])
        return _declared_or_fail(ctx, first, "no switch numbers")
    on = set()
    for raw in nums:
        i = int(raw)
        if not 1 <= i <= len(names):
            return _e7_witness(ctx, None, "malformed", f"no switch {i}", flags)
        on.add(names[i - 1])
    return _e7_witness(ctx, {n: n in on for n in names}, "complete", "", flags)


def _parse_group_picks(ctx: ItemContext, block: str) -> Parse:
    groups = ctx.item["params"]["group_labels"]
    where = {lab: (i, j) for i, g in enumerate(groups) for j, lab in enumerate(g)}
    flags: list[str] = []
    pair = re.compile(r"(?i)(?:group\s*)?(\d+)\s*(?:[:=)\-.]|->|→)\s*(u\d+)(?!\w)")
    found = [(int(g), v.lower()) for line in block.splitlines() for g, v in pair.findall(line)]
    if not found:
        labels = [v.lower() for v in re.findall(r"(?i)(?<![\w])(u\d+)(?!\w)", block)]
        if len(labels) == len(groups):
            flags.append("positional_values")
            found = [(i + 1, v) for i, v in enumerate(labels)]
        elif _NEGATIVE.search(_first_line(block)):
            return Parse("ok", "UNSAT", flags=["unsat_as_phrase"])
        else:
            return _declared_or_fail(ctx, _first_line(block), "no `group: vertex` lines")
    picked: dict[int, int] = {}
    for g, v in found:
        if v not in where:
            return _e7_witness(ctx, None, "malformed", f"unknown vertex {v}", flags)
        i, j = where[v]
        if i != g - 1:
            return _e7_witness(ctx, None, "malformed", f"vertex {v} is not in group {g}", flags)
        if picked.setdefault(i, j) != j:
            return _e7_witness(ctx, None, "malformed", f"group {g} given two vertices", flags)
    missing = [i + 1 for i in range(len(groups)) if i not in picked]
    if missing:
        return _e7_witness(ctx, None, "partial", f"missing {len(missing)} group(s): {missing[:10]}", flags)
    cnf = ctx.task.cnf
    lits = {cnf.clauses[i][j] for i, j in picked.items()}
    if any(-l in lits for l in lits):
        return _e7_witness(ctx, None, "clash", "two picked vertices are joined by an edge", flags)
    return _e7_witness(ctx, {cnf.var_names[v - 1]: v in lits for v in range(1, cnf.n + 1)}, "complete", "", flags)


def _e7_witness(ctx: ItemContext, values: dict[str, bool] | None, status: str, detail: str, flags: list[str]) -> Parse:
    if ctx.decision:
        if status != "complete":
            flags = flags + [f"witness_{status}"]
        return Parse("ok", values if status == "complete" else "SAT", detail=detail, flags=flags, witness=status)
    if status == "complete":
        return Parse("ok", values, flags=flags)
    return Parse("partial" if status == "partial" else "parse_fail", detail=detail, flags=flags)


# the generic slot names in the C answer lines: the library wording (`x=T`, `vertex: colour`) and the
# placeholder wording the generators switched to on 2026-11-18 (`<variable>=T`, `<vertex>: <colour>`)
PLACEHOLDER = {"variable": r"(?:x|<variable>|variable)", "vertex": r"(?:<vertex>|vertex)"}


def _positional(ctx: ItemContext, block: str, value_rx: str, convert, what: str) -> Parse | None:
    """Values without their names, in the requested order (seen live: "ANSWER: T, T, F, ..." and the
    format's own placeholder taken literally, "ANSWER: x=T, x=T, x=F, ..."). Read positionally only when
    the item states an answer order and the block holds exactly one value per name; otherwise None."""
    order = list(ctx.task.answer_order) if getattr(ctx.task, "answer_order", None) else None
    if not order:
        return None
    ph = PLACEHOLDER[what]
    item = rf"(?:{ph}\s*[:=]\s*)?({value_rx})"
    line_rx = re.compile(rf"(?i)^(?:{item}(?:\s*[,;]\s*|\s+|$))+$")
    lines = [ln.strip().rstrip(".") for ln in block.splitlines() if ln.strip()]
    head: list[str] = []  # the leading run of value lines; anything after it is commentary
    for ln in lines:
        if not line_rx.match(ln):
            break
        head.append(ln)
    if not head:
        return None
    vals = [m.group(1) for ln in head for m in re.finditer(rf"(?i)(?<![\w]){item}(?![\w])", ln)]
    if len(vals) != len(order):
        return Parse("parse_fail", detail=f"{len(vals)} values without names for {len(order)} {what}s")
    flags = ["positional_values"] + (["placeholder_names"] if re.search(rf"(?i)(?<![\w]){ph}\s*[:=]", "\n".join(head)) else [])
    if len(head) < len(lines):
        flags.append("extra_text_in_block")
    return _complete_or_partial(ctx, {n: convert(v) for n, v in zip(order, vals)}, flags, what)


# --- I vertical: the true atoms of a CNF encoding, read as a colouring -------------------------------------

_ATOM_VALUE = r"(?:TRUE|FALSE|T|F|1|0)"


def _atom_scheme(ctx: ItemContext) -> str:
    """A regex for the atoms' naming scheme (digits generalised: x01 -> x\\d+, v37.1 -> v\\d+\\.\\d+), so
    an atom the prompt does not have is read, and refused, rather than skipped."""
    shapes = {re.escape(re.sub(r"\d+", "0", a)).replace("0", r"\d+") for a in ctx.answer_map["atoms"]}
    return "|".join(sorted(shapes, key=len, reverse=True))


def _numeric_atoms(ctx: ItemContext) -> bool:
    return all(a.isdigit() for a in ctx.answer_map["atoms"])


def _atoms_line_rx(ctx: ItemContext) -> str:
    """A line that holds nothing but atoms (DIMACS: signed numbers, an optional leading `v` and
    trailing 0)."""
    if _numeric_atoms(ctx):
        return r"(?i)(?:v\s+)?(?:-?\d+(?:\s*[,;]\s*|\s+|$))+\.?"
    atom = rf"(?:[¬~!-]\s*)?(?:{_atom_scheme(ctx)})(?:\s*[:=]\s*{_ATOM_VALUE})?"
    return rf"(?i)[\s{{(\[]*(?:{atom}(?:\s*[,;]\s*|\s+|\s*$))+[\s}})\].]*"


def _parse_true_atoms(ctx: ItemContext, block: str) -> Parse:
    """The atoms set true (every other atom false), read through `params.answer_map.atoms` (atom ->
    [vertex, colour]) into a colouring of the task's graph; UNSAT is the members' IMPOSSIBLE.

    The answer is the leading run of lines that hold atoms (for DIMACS numbers: lines of nothing but
    numbers). An explicit value (`x05=F`, `x05: true`) is honoured and a negated atom (¬x05, -5) is
    false (flags `assignment_as_pairs`, `negated_atoms`); a DIMACS 0 ends the clause and is ignored.
    An atom the prompt does not have, or one atom given both values: parse_fail. In the canonical
    space a vertex with two true colours is a vertex given two colours (parse_fail, as on `vertex:
    colour` lines) and a vertex with none is a missing vertex (partial)."""
    first = _first_line(block)
    head = re.sub(r"[^A-Za-z ]", " ", first).strip().upper()
    if head.startswith(("UNSAT", "IMPOSSIBLE")):
        return Parse("ok", "IMPOSSIBLE")
    atoms = ctx.answer_map["atoms"]
    numeric = _numeric_atoms(ctx)
    if numeric:
        line_rx = re.compile(_atoms_line_rx(ctx))
        tok = re.compile(r"(?<![\w.])(-)?(\d+)(?![\w.])")
    else:
        tok = re.compile(rf"(?<![\w.])([¬~!-]\s*)?({_atom_scheme(ctx)})(?:\s*[:=]\s*({_ATOM_VALUE}))?(?![\w])(?!\.\d)", re.I)
    lines = [ln for ln in block.splitlines() if ln.strip()]
    run: list[str] = []
    for ln in lines:
        if (line_rx.fullmatch(ln.strip()) if numeric else tok.search(ln)) is None:
            break
        run.append(ln)
    if not run:
        if _NEGATIVE.search(first):
            return Parse("ok", "IMPOSSIBLE", flags=["unsat_as_phrase"])
        return _declared_or_fail(ctx, first, "no atoms")
    flags = ["extra_text_in_block"] if len(run) < len(lines) else []
    lookup = {a.lower(): a for a in atoms}
    values: dict[str, bool] = {}
    unknown = []
    for ln in run:
        for m in tok.finditer(ln):
            if numeric:
                if m.group(2) == "0":
                    continue
                name, val = m.group(2), m.group(1) is None
                if not val:
                    flags.append("negated_atoms")
            else:
                name = m.group(2)
                if m.group(3) is not None:
                    val = m.group(3).upper() in ("T", "TRUE", "1")
                    flags.append("assignment_as_pairs")
                else:
                    val = m.group(1) is None
                    if not val:
                        flags.append("negated_atoms")
            atom = lookup.get(name.lower())
            if atom is None:
                unknown.append(name)
                continue
            if values.setdefault(atom, val) != val:
                return Parse("parse_fail", detail=f"atom {atom} given both values")
    if unknown:
        return Parse("parse_fail", detail=f"unknown atom(s): {', '.join(sorted(set(unknown))[:10])}")
    colours: dict[str, list[int]] = {}
    for atom, val in values.items():
        if val:
            v, c = atoms[atom]
            colours.setdefault(v, []).append(c)
    double = sorted(v for v, cs in colours.items() if len(cs) > 1)
    if double:
        return Parse("parse_fail", detail=f"vertex {double[0]} given two colours ({len(double)} such vertices)",
                     flags=sorted(set(flags)))
    return _complete_or_partial(ctx, {v: cs[0] for v, cs in colours.items()}, sorted(set(flags)), "vertex")


def _complete_or_partial(ctx: ItemContext, values: dict[str, Any], flags: list[str], what: str) -> Parse:
    missing = [n for n in ctx.names if n not in values]
    if missing:
        fixed = {v for v, _ in getattr(ctx.task, "fixed", ())}
        if fixed and set(missing) <= fixed:
            flags.append("missing_only_fixed")
        return Parse("partial", detail=f"missing {len(missing)} {what}(s): {', '.join(missing[:10])}", flags=flags)
    return Parse("ok", {n: values[n] for n in ctx.names}, flags=flags)


def _parse_knap_line(ctx: ItemContext, line: str) -> Parse:
    stripped = line.strip(" .*_`")
    if re.fullmatch(r"(?i)(none|nothing|no items|\(none\)|∅|-|—|\{\}|\[\])", stripped):
        return Parse("ok", [], flags=["empty_selection"])
    single = all(len(n) == 1 for n in ctx.names)
    if single:
        found = re.findall(r"(?<![A-Za-z])([A-Za-z])(?![A-Za-z])", line)
    else:
        found = re.findall(rf"(?<![\w])({ctx.name_pattern})(?![\w])", line, flags=re.I)
    if not found:
        return _declared_or_fail(ctx, line, "no item names")
    res = _items_answer(ctx, found)
    if res.status == "ok" and [ctx.name_map[f.lower()] for f in found] != sorted(res.answer):
        res.flags.append("order_differs_from_requested")  # the C format asks for alphabetical order
    return res


def _items_answer(ctx: ItemContext, names: list[str], flags: list[str] | None = None) -> Parse:
    flags = list(flags or [])
    chosen, unknown = [], []
    for raw in names:
        n = ctx.name_map.get(str(raw).strip().lower())
        (unknown if n is None else chosen).append(raw if n is None else n)
    if unknown:
        return Parse("parse_fail", detail=f"unknown item(s): {', '.join(map(str, unknown[:10]))}")
    if len(set(chosen)) != len(chosen):
        flags.append("repeated_item")
    return Parse("ok", sorted(set(chosen)), flags=flags)


def _parse_json(ctx: ItemContext, text: str, generous: bool = False) -> Parse | None:
    """The last JSON object carrying the format's key. `generous` (scorer-1.14.0, only for a reply the strict read left
    a parse failure): an object that parses only after repair (`repaired_json`), and on ent_open the generous fact
    readings (`_interpret_json`); objects that disagree are then left unread instead of the last one winning."""
    key = JSON_KEYS[ctx.fmt.kind]
    objs = [o for o in json_objects(text) if _get(o[2], key)[1]]
    flags: list[str] = []
    if not objs:
        objs = [o for o in loose_objects(text) if _get(o[2], key)[1]]
        if objs:
            flags.append("loose_json")
    if not objs and generous:
        objs = [o for o in repaired_objects(text) if _get(o[2], key)[1]]
        if objs:
            flags.append("repaired_json")
    if not objs:
        return None
    start, end, obj = objs[-1]
    tail = re.sub(r"[`~\s]", "", text[end:])
    if tail:
        flags.append("text_after_answer")
    disagree = len({json.dumps(o[2], sort_keys=True, default=str) for o in objs}) > 1
    if generous and disagree:
        return Parse("parse_fail", detail="answer objects disagree", flags=flags)
    res = _interpret_json(ctx, obj, flags, generous)
    res.answer_start = start
    res.n_blocks = len(objs)
    if disagree:
        res.flags.append("answer_blocks_disagree")
    return res


def _interpret_json(ctx: ItemContext, obj: dict[str, Any], flags: list[str], generous: bool = False) -> Parse:
    kind = ctx.fmt.kind
    key = JSON_KEYS[kind]
    value, _, _ = _get(obj, key)
    if kind == "json_violated":
        return _violated_answer(ctx, value, flags)
    if kind in ("json_sat", "json_col", "json_ent_yn", "json_sat_core"):
        b = _as_bool(value, flags)
        if b is None:
            return _declared_or_fail(ctx, str(value), f"{key!r} is not a boolean")
        if kind == "json_ent_yn":
            return Parse("ok", "YES" if b else "NO", flags=flags)
        sat = kind in ("json_sat", "json_sat_core")
        positive, negative = ("SAT", "UNSAT") if sat else ("POSSIBLE", "IMPOSSIBLE")
        wkey = ("assignment",) if sat else ("rooms", "colouring", "coloring", "assignment")
        witness, has_w, used = _get(obj, *wkey)
        if used is not None and _norm_key(used) != _norm_key(wkey[0]):
            flags.append(f"witness_key_{used}")
        if not b:
            if witness not in (None, "", [], {}):
                flags.append("witness_given_with_negative_answer")
            if kind == "json_sat_core":
                return _core_answer(ctx, obj, flags)
            return Parse("ok", negative, flags=flags)
        values, status, detail = _sat_witness(ctx, witness, flags, generous) if sat else _col_witness(ctx, witness, flags)
        if ctx.decision:
            if status != "complete":
                flags.append(f"witness_{status}")
            return Parse("ok", values if status == "complete" else positive, detail=detail, flags=flags, witness=status)
        if status == "complete":
            return Parse("ok", values, flags=flags)
        return Parse("partial" if status in ("partial", "missing") else "parse_fail", detail=detail, flags=flags)
    if kind == "json_ent_open":
        if isinstance(value, str):
            if _fact_norm(value) in ("nothing", "none", "nothing follows"):
                return Parse("ok", "NOTHING", flags=flags)
            if re.search(r"\b(contradictory|inconsistent|contradiction)\b", value, re.I):
                # the members' "X" (no state satisfies the facts); the format has no other way to say it
                return Parse("ok", "X", flags=flags + ["contradiction_as_X"])
            flags.append("single_fact_as_string")
            value = [value]
        if not isinstance(value, list):
            return Parse("parse_fail", detail=f"conclusion is {type(value).__name__}", flags=flags)
        if not value:
            flags.append("empty_list_as_nothing")
            return Parse("ok", "NOTHING", flags=flags)
        if generous and len(value) == 1 and _fact_norm(str(value[0])) in ("nothing", "none", "nothing follows"):
            return Parse("ok", "NOTHING", flags=flags + ["nothing_in_list"])  # {"conclusion": ["NOTHING"]}
        facts, unknown = [], []
        for v in value:
            canon = ctx.open_vocabulary.get(_fact_norm(str(v)))
            if canon is None and generous:  # "Heater not on" for "the heater is not on" (`terse_fact`)
                canon = ctx.terse_vocabulary.get(_fact_norm(str(v)))
                if canon is not None and "terse_fact" not in flags:
                    flags.append("terse_fact")
            (unknown if canon is None else facts).append(str(v) if canon is None else canon)
        if unknown:
            return Parse("parse_fail", detail=f"unrecognised fact(s): {unknown[:5]}", flags=flags)
        if len(set(facts)) != len(facts):
            flags.append("repeated_fact")
        return Parse("ok", sorted(set(facts)), flags=flags)
    if kind == "json_ent_mc":
        labels = ctx.fmt.labels
        text = str(value).strip() if isinstance(value, (str, int)) else ""
        m = re.fullmatch(r"(?i)(?:option\s*)?\(?([A-Z])\)?[.:]?(?:\s.*)?", text, re.S)
        if m and m.group(1).upper() in labels:
            if text.upper() != m.group(1).upper():
                flags.append("choice_with_extra_text")
            return Parse("ok", chr(ord("A") + labels.index(m.group(1).upper())), flags=flags)
        if m:
            return Parse("parse_fail", detail=f"label {m.group(1)!r} is not shown ({labels})", flags=flags)
        return _declared_or_fail(ctx, text or repr(value), "choice is not an option label")
    if kind == "json_knap":
        if isinstance(value, str):
            flags.append("items_as_string")
            value = [v for v in re.split(r"[\s,;]+", value) if v]
        if not isinstance(value, list):
            return Parse("parse_fail", detail=f"items is {type(value).__name__}", flags=flags)
        if not value:
            flags.append("empty_selection")
            return Parse("ok", [], flags=flags)
        return _items_answer(ctx, [str(v) for v in value], flags)
    if kind == "json_tour":
        return _tour_answer(ctx, value, flags)
    raise AssertionError(kind)


def _tour_answer(ctx: ItemContext, value: Any, flags: list[str]) -> Parse:
    """D/F E7 tours: `{"tour": [0, 4, 3, ..., 0]}`. The stops must be the instance's city names
    (ints or strings), each once; a closing return to the first stop is dropped. Missing stops
    make it `partial`; unknown or repeated stops `parse_fail`. The answer is the canonical tour
    (from the first-listed city, direction by listing order), as the members write it."""
    if isinstance(value, str):
        flags.append("tour_as_string")
        value = [v for v in re.split(r"[\s,;\-–>→]+", value) if v]
    if not isinstance(value, list):
        return Parse("parse_fail", detail=f"tour is {type(value).__name__}", flags=flags)
    stops = [str(v).strip() for v in value]
    if len(stops) > 1 and stops[0] == stops[-1]:
        stops = stops[:-1]
    unknown = [s for s in stops if s not in ctx.name_map]
    if unknown:
        return Parse("parse_fail", detail=f"unknown stop(s): {', '.join(unknown[:10])}", flags=flags)
    names = [ctx.name_map[s] for s in stops]
    if len(set(names)) != len(names):
        return Parse("parse_fail", detail="a stop is visited twice", flags=flags)
    missing = [n for n in ctx.names if n not in set(names)]
    if missing:
        return Parse("partial", detail=f"missing {len(missing)} stop(s): {', '.join(missing[:10])}", flags=flags)
    if names[0] != ctx.names[0]:
        flags.append("tour_not_from_first_stop")
    return Parse("ok", canonical_tour(ctx.task.tsp, names, ctx.task.start), flags=flags)


def _clause_numbers(ctx: ItemContext, value: Any, flags: list[str]) -> tuple[list[int] | None, str]:
    """D/F clause references ("C17", "c17", 17, "17") -> 0-based indices, or None with a reason."""
    if isinstance(value, str):
        flags.append("clauses_as_string")
        value = [v for v in re.split(r"[\s,;]+", value.strip("[]")) if v]
    if not isinstance(value, list):
        return None, f"clause list is {type(value).__name__}"
    m = len(ctx.task.cnf.clauses)
    out = []
    for v in value:
        if isinstance(v, bool):
            return None, f"clause {v!r}"
        mt = re.fullmatch(r"\s*[Cc]?\s*(\d+)\s*", str(v)) if isinstance(v, (int, str)) else None
        if mt is None:
            return None, f"clause {v!r}"
        out.append(int(mt.group(1)) - 1)
    if any(not 0 <= i < m for i in out):
        flags.append("unknown_clause")
    if len(set(out)) != len(out):
        flags.append("repeated_clause")
    return out, ""


def _core_answer(ctx: ItemContext, obj: dict[str, Any], flags: list[str]) -> Parse:
    """D/F E5: UNSAT with a core is "UNSAT/valid-core" or "UNSAT/invalid-core" (valid: distinct
    clauses of the stated formula, at most 24, unsatisfiable together; `heuristics.df_b.core_valid`);
    UNSAT without one is "UNSAT". The listed clauses go to the parse detail."""
    from reasoning_heuristics.heuristics.df_b import INVALID, VALID, core_valid

    core, found, _ = _get(obj, "core")
    if not found or core in (None, "", []):
        flags.append("no_core")
        return Parse("ok", "UNSAT", flags=flags)
    ids, why = _clause_numbers(ctx, core, flags)
    if ids is None:
        return Parse("parse_fail", detail=f"core: {why}", flags=flags)
    ok = all(0 <= i < len(ctx.task.cnf.clauses) for i in ids) and core_valid(effective_cnf(ctx.task), ids)
    return Parse("ok", VALID if ok else INVALID, detail="core=" + ",".join(f"C{i + 1}" for i in ids), flags=flags)


def _violated_answer(ctx: ItemContext, value: Any, flags: list[str]) -> Parse:
    """D/F E6 verification probe: the violated clauses as "C3,C17" (sorted, distinct) or "NONE"."""
    if value in ([], "", None) or (isinstance(value, str) and value.strip().lower() in ("none", "[]")):
        return Parse("ok", "NONE", flags=flags)
    ids, why = _clause_numbers(ctx, value, flags)
    if ids is None:
        return Parse("parse_fail", detail=f"violated: {why}", flags=flags)
    if any(not 0 <= i < len(ctx.task.cnf.clauses) for i in ids):
        return Parse("parse_fail", detail="violated: a clause number outside the formula", flags=flags)
    return Parse("ok", ",".join(f"C{i + 1}" for i in sorted(set(ids))), flags=flags)


def _sat_witness(ctx: ItemContext, a: Any, flags: list[str], generous: bool = False) -> tuple[dict[str, bool] | None, str, str]:
    names = ctx.names
    if a is None or a == "":
        return None, "missing", "no assignment"
    if isinstance(a, list) and all(x in (0, 1, True, False, "0", "1") for x in a):
        flags.append("assignment_as_list")
        a = "".join("1" if x in (1, True, "1") else "0" for x in a)
    if isinstance(a, str):
        digits = re.sub(r"[\s,;|]", "", a)
        if re.fullmatch(r"[01]+", digits):
            if len(digits) == len(names):
                return {n: d == "1" for n, d in zip(names, digits)}, "complete", ""
            status = "partial" if len(digits) < len(names) else "malformed"
            return None, status, f"{len(digits)} digits for {len(names)} variables"
        pairs = re.findall(rf"(?<![\w])({ctx.name_pattern})\s*[:=]\s*(TRUE|FALSE|T|F|1|0)(?![\w])", a, flags=re.I)
        if pairs:
            flags.append("assignment_as_pairs")
            return _named_values(ctx, [(n, v.upper() in ("1", "T", "TRUE")) for n, v in pairs])
        if generous and _literal_rx(ctx).fullmatch(a.strip().strip("[]{}()").strip()):  # "x1 ¬x2 x3" (scorer-1.14.0)
            values, status, detail = _literal_values(ctx, a)
            if status == "complete":
                flags.append("literal_list")
                return values, status, detail
        return None, "malformed", f"assignment {a[:60]!r} is not a digit string"
    if isinstance(a, dict):
        flags.append("assignment_as_object")
        vals = []
        for k, v in a.items():
            b = _as_bool(v, flags) if not isinstance(v, str) or v.upper() not in ("T", "F") else v.upper() == "T"
            if b is None:
                return None, "malformed", f"value {v!r} for {k}"
            vals.append((str(k), b))
        return _named_values(ctx, vals)
    return None, "malformed", f"assignment is {type(a).__name__}"


def _col_witness(ctx: ItemContext, rooms: Any, flags: list[str]) -> tuple[dict[str, int] | None, str, str]:
    if rooms is None or rooms == {}:
        return None, "missing", "no rooms"
    if not isinstance(rooms, dict):
        return None, "malformed", f"rooms is {type(rooms).__name__}"
    vals = []
    for k, v in rooms.items():
        if isinstance(v, bool):
            return None, "malformed", f"room {v!r} for {k}"
        if isinstance(v, str) and re.fullmatch(r"\s*-?\d+\s*", v):
            flags.append("room_as_string")
            v = int(v)
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if not isinstance(v, int):
            return None, "malformed", f"room {v!r} for {k}"
        vals.append((str(k), v))
    return _named_values(ctx, vals)


def _named_values(ctx: ItemContext, pairs: list[tuple[str, Any]]) -> tuple[dict[str, Any] | None, str, str]:
    out: dict[str, Any] = {}
    unknown = []
    for raw, v in pairs:
        n = ctx.name_map.get(raw.strip().lower())
        if n is None:
            unknown.append(raw)
            continue
        if n in out and out[n] != v:
            return None, "malformed", f"{n} given two values"
        out[n] = v
    if unknown:
        return None, "malformed", f"unknown name(s): {', '.join(unknown[:10])}"
    missing = [n for n in ctx.names if n not in out]
    if missing:
        return None, "partial", f"missing {len(missing)}: {', '.join(missing[:10])}"
    return {n: out[n] for n in ctx.names}, "complete", ""


# --- scorer-1.14.0: generous reads ------------------------------------------------------------------------------------
#
# The strict parse above runs first, and whatever it reads stands. A finished reply that it leaves a parse failure (no
# answer block, or a block that does not parse), and that is not a refusal, is read again here; so is a partial C SAT
# assignment that ends "all other variables =F". A reading is taken only when it is unambiguous, and every reading
# taken here carries at least one flag of GENEROUS_FLAGS, so an analysis can be rerun strictly by treating the records
# that carry one as their 1.13.0 category (parse_fail, or partial for `default_for_rest`). Only the visible content is
# read, never the reasoning channel: a trace holds many trial answers.

# Words a model may write before its answer instead of the prompt's "ANSWER:", in any case, with or without a colon,
# "is" or a dash, with markdown, after "the", "my" or "final", on its own line or before the answer ("### Step 4: Final
# Answer", "**Solution:**", "The selected items are:", "ANSWER - SAT"). The one list: extend it here.
ANSWER_LABELS = ("answer", "solution", "result", "output", "assignment", "colouring", "coloring", "packing",
                 "selection", "selected items", "chosen items", "choice", "verdict", "conclusion")
GENEROUS_FLAGS = ("answer_before_marker", "label_variant", "no_answer_label", "answer_later_in_block",
                  "verdict_beside_answer", "answer_repeated", "table_rows", "html_tags", "angle_brackets", "trailing_remark",
                  "literal_list", "default_for_rest", "terse_fact", "nothing_in_list", "repaired_json")

_LABEL_WORDS = "|".join(w.replace(" ", r"\s+") for w in sorted(ANSWER_LABELS, key=len, reverse=True))
_LABEL = rf"(?:(?:the|my|our)\s+)?(?:final\s+)?(?:{_LABEL_WORDS})(?![\w])"
_LABEL_END = r"[ \t*_`]*(?:(?:is|are)(?![\w])[ \t*_`]*)?(?:[:：=]+|->|→|[-–—]+(?=\s|$))?[ \t*_`]*"
_LABEL_HEAD = re.compile(rf"(?i)^[^\w\n]*{_LABEL}{_LABEL_END}")  # a label opening the line, after any symbols
# a label later in the line needs "is", a colon, "=", an arrow or a dash after it, or the line's end
_LABEL_INLINE = re.compile(rf"(?i)(?<![\w]){_LABEL}[ \t*_`]*(?:(?:(?:is|are)(?![\w])[ \t*_`]*)(?:[:：]+[ \t*_`]*)?|[:：=]+[ \t*_`]*|(?:->|→|[-–—]+)\s+|$)")
_HTML_TAG = re.compile(r"(?i)</?(?:p|br|b|i|u|em|strong|code|pre|span|div|sup|sub)\b[^<>]*>")
_TABLE_RULE = re.compile(r"^\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?$")
_TABLE_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|?$")  # | v12 | 2 |  ->  v12: 2
_VERDICT_POS = re.compile(r"(?i)(?:the\s+(?:formula|instance|problem|graph|cnf)\s+is\s+)?(?:sat|satisfiable|possible"
                          r"|colou?rable|(?:\d+|three|two)-colou?rable|feasible|solvable)")
_VERDICT_NEG = re.compile(r"(?i)(?:the\s+(?:formula|instance|problem|graph|cnf)\s+is\s+)?(?:unsat|unsatisfiable|impossible"
                          r"|infeasible|unsolvable|uncolou?rable|not\s+(?:sat|satisfiable|possible|(?:\d+-)?colou?rable"
                          r"|feasible|solvable)|no\s+(?:valid\s+)?(?:solution|assignment|colou?ring))")
_DEFAULT_REST = re.compile(r"(?i)(?<![\w])(?:all\s+(?:the\s+)?(?:other|remaining|rest(?:\s+of\s+the)?)\s+(?:variables?|vars?)?"
                           r"|all\s+others|the\s+rest|every\s+other\s+variable)\s*(?:are\s+|is\s+|=\s*|:\s*|set\s+to\s+)"
                           r"(TRUE|FALSE|T|F|1|0)(?![\w])")
_WITNESS_KINDS = ("ans_col", "ans_sat", "ans_true_atoms")
_MERGED_KINDS = ("ans_col", "ans_sat", "ans_true_atoms", "ans_knap")  # an answer may span consecutive lines
_LAST_LINE_KINDS = ("ans_yn", "ans_tfu", "ans_letter", "ans_single_colour", "ans_single_value")


@dataclass
class _Row:
    start: int  # offset of the line in the text
    rest: str  # the line with its label and markdown removed
    label: str | None  # "standard" (a marker the strict parse takes), "variant" or None
    kind: str  # blank | answer | verdict+ | verdict- | prose
    flags: tuple[str, ...] = ()


def _split_label(line: str) -> tuple[str, str | None]:
    """The text after an answer label (a label opening the line, else a later one), and the label's kind: "standard"
    when every label removed is one the strict parse takes there (`_MARK_LINE`, `_MARK_HEAD`, `_MARK_INLINE`)."""
    label = None
    for _ in range(3):  # "**Final Answer:** The selected items are: A, C"
        head = _LABEL_HEAD.match(line)
        m = head or _LABEL_INLINE.search(line)
        if not m or m.end() == 0:
            break
        std = bool((head and (_MARK_LINE.match(line) or _MARK_HEAD.match(line))) or _MARK_INLINE.search(m.group(0)))
        label = "standard" if std and label in (None, "standard") else "variant"
        line = line[m.end():]
    return line, label


def _literal_rx(ctx: ItemContext) -> re.Pattern:
    """A line of literals and nothing else ("x1, ¬x2, x3", "x1 -x2 x3", "not x2"), with at least one negated."""
    lit = rf"(?:[¬~!-]\s*|not\s+)?(?:{ctx.name_pattern})"
    return re.compile(rf"(?i)(?=.*(?:[¬~!-]\s*|\bnot\s+)(?:{ctx.name_pattern}))(?:{lit}(?:\s*[,;]\s*|\s+|$))+")


def _literal_values(ctx: ItemContext, text: str) -> tuple[dict[str, bool] | None, str, str]:
    """An assignment written as literals, every variable once (`literal_list`): (values, "complete", "") or None with a
    reason ("partial" when variables are missing: a list of literals may leave out the ones it means as false)."""
    values: dict[str, bool] = {}
    for sign, raw in re.findall(rf"(?i)([¬~!-]\s*|\bnot\s+)?(?<![\w])({ctx.name_pattern})(?![\w])", text):
        name = ctx.name_map.get(raw.lower())
        if name is None:
            return None, "malformed", f"unknown variable {raw}"
        if values.setdefault(name, not sign) != (not sign):
            return None, "malformed", f"variable {name} given both values"
    missing = [n for n in ctx.names if n not in values]
    if missing:
        return None, "partial", f"missing {len(missing)} variable(s)"
    return {n: values[n] for n in ctx.names}, "complete", ""


def _generous_rows(ctx: ItemContext, text: str) -> list[_Row]:
    rows, pos = [], 0
    for raw in text.splitlines(keepends=True):
        start, pos = pos, pos + len(raw)
        # zero-width characters ("D​") go; a LaTeX subscript in a name is the name ("v_{17}" is v17)
        s = re.sub(r"\b([A-Za-z]+)_\{?(\d+)\}?", r"\1\2", re.sub(r"[​‌‍⁠﻿]", "", raw)).strip()
        flags: list[str] = []
        if re.fullmatch(r"(`{3,}|~{3,})[\w+-]*", s) or _TABLE_RULE.fullmatch(s):
            rows.append(_Row(start, "", None, "blank"))
            continue
        if _HTML_TAG.search(s):
            s, flags = _HTML_TAG.sub("", s).strip(), flags + ["html_tags"]
        if (ctx.names and any(len(n) > 1 for n in ctx.surface_names)  # not knapsack's letters ("<b>")
                and re.search(rf"(?i)<(?:{ctx.name_pattern})>", s)):  # "<s62>=F": the names in the prompt's brackets
            s, flags = re.sub(rf"(?i)<({ctx.name_pattern})>", r"\1", s), flags + ["angle_brackets"]
        if ctx.fmt.kind == "ans_sat":  # B1/G's placeholder, read positionally as the strict parse reads `<variable>=T`
            s = re.sub(r"(?i)<switch>", "<variable>", s)
        rest, label = _split_label(re.sub(r"^(?:\d+[.)])\s+", "", s))  # "2. Solution: ..."
        rest = rest.replace("**", "").replace("__", "").replace("`", "").strip()
        rest = re.sub(r"^(?:[-*•>]|\d+[.)]|#+)\s+", "", rest).strip()
        table = _TABLE_ROW.fullmatch(rest)
        if table:
            rest, flags = f"{table.group(1)}: {table.group(2)}", flags + ["table_rows"]
        remark = re.fullmatch(r"(.*?\S)\s*\(([^()]*)\)\s*\.?", rest) if ctx.fmt.kind in _MERGED_KINDS else None
        if (remark and not _pure_answer(ctx, [rest], generous=True) and _pure_answer(ctx, [remark.group(1)], generous=True)
                and not _names_an_element(ctx, remark.group(2))):  # "B,C,G,H,I (243 kg, 273 value)"
            rest, flags = remark.group(1), flags + ["trailing_remark"]
        if not rest:
            kind = "blank"
        elif _pure_answer(ctx, [rest], generous=True):
            kind = "answer"
        elif ctx.fmt.kind == "ans_sat" and _literal_rx(ctx).fullmatch(rest.rstrip(".")):
            kind, flags = "answer", flags + ["literal_list"]
        elif ctx.fmt.kind in _WITNESS_KINDS and _VERDICT_POS.fullmatch(rest.rstrip(".!")):
            kind = "verdict+"
        elif ctx.fmt.kind in _WITNESS_KINDS and _VERDICT_NEG.fullmatch(rest.rstrip(".!")):
            kind = "verdict-"
        else:
            kind = "prose"
        rows.append(_Row(start, rest, label, kind, tuple(flags) if kind == "answer" else ()))
    return rows


def _names_an_element(ctx: ItemContext, text: str) -> bool:
    """Whether a remark names a vertex, variable, atom or item of the instance (a knapsack's letters as capitals)."""
    if ctx.fmt.kind == "ans_true_atoms":
        return bool(re.search(r"\d", text)) if _numeric_atoms(ctx) else bool(
            re.search(rf"(?i)(?<![\w.])(?:{_atom_scheme(ctx)})(?![\w])", text))
    if all(len(n) == 1 for n in ctx.surface_names):
        return any(t.lower() in ctx.name_map for t in re.findall(r"(?<![A-Za-z])([A-Z])(?![A-Za-z])", text))
    return bool(re.search(rf"(?i)(?<![\w])(?:{ctx.name_pattern})(?![\w])", text))


def _generous_answer(ctx: ItemContext, text: str) -> Parse | None:
    """The one answer an `ANSWER:`-format reply states, wherever it stands and whatever label it carries, or None.

    The content is read line by line. A label (ANSWER_LABELS; also the prompt's own "ANSWER:") is a wrapper, not an
    anchor: it is removed with markdown, bullets, fences, HTML tags and table bars. A line that is then nothing but an
    answer in the item's format (the strict no-marker test, `_pure_answer`) is an answer line; consecutive answer lines
    form one block where the format spans lines (colourings, assignments, atoms, knapsack letters). Every block is parsed
    as an answer block, and the reply is read only when
      - every block parses, and all of them give the same answer (identical repeats are allowed, `answer_repeated`);
      - on the SAT and colouring formats, no line is a verdict that contradicts the answer ("UNSAT" beside an
        assignment; "SAT" beside UNSAT), and after an assignment or colouring no line says there is no solution; a
        verdict that agrees ("SAT" after an assignment) is allowed (`verdict_beside_answer`);
      - on the one-word formats (YES / NO, TRUE / FALSE / UNDETERMINED, a letter, one colour, one value) the answer is
        the reply's last line of text.
    Flags say where the answer stood: before the last label line (`answer_before_marker`: "x1=1 ... x18=0" then
    "ANSWER: SAT"), after a label the strict parse does not take (`label_variant`), or with no label anywhere
    (`no_answer_label`). I E7's three forms have no line test and are not read here."""
    kind = ctx.fmt.kind
    if kind in E7_KINDS:
        return None
    rows = _generous_rows(ctx, text)
    blocks: list[list[int]] = []
    for i, r in enumerate(rows):
        if r.kind != "answer":
            continue
        if kind in _MERGED_KINDS and blocks and blocks[-1][-1] == i - 1:
            blocks[-1].append(i)
        else:
            blocks.append([i])
    if not blocks:
        return None
    parsed: list[Parse] = []
    for b in blocks:
        lines = [rows[i].rest for i in b]
        literal = ["literal_list" in rows[i].flags for i in b]
        if any(literal):
            if not all(literal):
                return None  # literals run together with lines of another form
            values, status, detail = _literal_values(ctx, "\n".join(lines))
            res = Parse("ok", values) if status == "complete" else Parse("parse_fail", detail=detail)
        elif kind in ("ans_col", "ans_sat") and not _pure_answer(ctx, lines, generous=True):
            return None  # lines of two forms run together ("x1=T" lines and bare values)
        else:
            res = _parse_block(ctx, ", ".join(lines) if kind == "ans_knap" else "\n".join(lines))
        if res.status != "ok":
            return None  # a malformed, partial or give-up block beside any other: ambiguous
        parsed.append(res)
    if len({json.dumps(p.answer, sort_keys=True, default=str) for p in parsed}) > 1:
        return None
    final, last = parsed[-1], blocks[-1]
    after = [r for r in rows[last[-1] + 1:] if r.kind != "blank"]
    negative = final.answer in ("UNSAT", "IMPOSSIBLE")
    flags = list(final.flags)
    if kind in _LAST_LINE_KINDS and after:
        return None
    before = next((r for r in reversed(rows[:last[0]]) if r.kind != "blank" or r.label), None)
    if kind in ("ans_yn", "ans_tfu") and before is not None and before.rest.rstrip("*_ ").endswith("?") and not before.label:
        return None  # "Is there a counterexample?" then "Yes": the word may answer that question, not the item's
    if kind in _WITNESS_KINDS:
        if any(r.kind == ("verdict+" if negative else "verdict-") for r in rows):
            return None
        if any(r.kind in ("verdict+", "verdict-") for r in rows):
            flags.append("verdict_beside_answer")
    if not negative and any(_reopens(ctx, r.rest, final.answer) for r in after if r.kind == "prose"):
        return None
    first = rows[last[0]]
    # label lines: the prompt's marker however it is followed, a variant label alone or before an answer or verdict (not
    # "... check the answer: it satisfies C1", which is prose)
    labels = [i for i, r in enumerate(rows) if r.label == "standard" or (r.label and r.kind != "prose")]
    if labels and labels[-1] > last[-1]:
        flags.append("answer_before_marker")
    elif not labels:
        flags.append("no_answer_label")
    elif rows[labels[-1]].label == "variant":  # the nearest label above the answer, or on its lines
        flags.append("label_variant")
    elif labels[-1] < last[0]:  # in the final marker's block, past the line the strict parse reads
        flags.append("answer_later_in_block")
    if len(parsed) > 1:
        flags.append("answer_repeated")
    for i in (j for b in blocks for j in b):
        flags += [f for f in rows[i].flags if f not in flags]
    if not set(flags) & set(GENEROUS_FLAGS):
        return None  # nothing here that the strict parse did not already try
    return Parse("ok", final.answer, flags=flags, answer_start=first.start, n_blocks=len(parsed), witness=final.witness)


def _reopens(ctx: ItemContext, line: str, answer: Any) -> bool:
    """Whether a line of prose after a positive answer reopens it: it says there is no solution, or it gives a value of
    its own ("x2=T would also work" when the answer has x2=F, "v3: 2"; an unknown name; on knapsack an item the answer
    leaves out; on the atoms formats any atom). Such a reply is left unread."""
    kind = ctx.fmt.kind
    if kind in _WITNESS_KINDS and _NEGATIVE.search(line):
        return True
    if kind in ("ans_col", "ans_sat"):
        if kind == "ans_col":
            pairs = _pair_rx(ctx, rf"{_value_word_rx(ctx.fmt)}-?\d+", _name_word_rx(ctx.fmt)).findall(line)
            convert = lambda v: int(re.search(r"-?\d+$", v).group(0))  # noqa: E731
        else:
            pairs = _pair_rx(ctx, r"(?:TRUE|FALSE|T|F|1|0)").findall(line)
            convert = lambda v: v.upper() in ("T", "TRUE", "1")  # noqa: E731
        for raw, val in pairs:
            name = ctx.name_map.get(raw.lower())
            if name is None or not isinstance(answer, dict) or answer.get(name) != convert(val):
                return True
        return False
    if kind == "ans_true_atoms":
        return bool(re.search(rf"(?i)(?<![\w.])(?:{_atom_scheme(ctx)})(?![\w])", line)) if not _numeric_atoms(ctx) else bool(
            re.search(r"(?<![\w.])-?\d+(?:\s+-?\d+)+", line))
    if kind == "ans_knap":
        names = re.findall(r"(?<![A-Za-z])([A-Z])(?![A-Za-z])", line) if all(len(n) == 1 for n in ctx.names) else \
            re.findall(rf"(?<![\w])({ctx.name_pattern})(?![\w])", line, flags=re.I)
        return any(ctx.name_map.get(n.lower()) not in answer for n in names if ctx.name_map.get(n.lower()))
    return False


def _default_for_rest(ctx: ItemContext, text: str, strict: Parse) -> Parse | None:
    """A C SAT assignment that names some variables and gives the rest one value ("x20=T, x34=T, all other variables
    =F"; seen live, gpt-oss on C E1), which the strict parse leaves partial: complete, when the final answer block holds
    one such clause, or several that agree, and its pairs name only known variables, none twice with two values.
    Flagged `default_for_rest`."""
    marks, _ = answer_markers(text)
    if not marks:
        return None
    block = clean_block(text[marks[-1][1]:])
    defaults = {v.upper() in ("T", "TRUE", "1") for v in _DEFAULT_REST.findall(block)}
    if len(defaults) != 1:
        return None
    default = defaults.pop()
    values: dict[str, bool] = {}
    for raw, val in _pair_rx(ctx, r"(?:TRUE|FALSE|T|F|1|0)").findall(_DEFAULT_REST.sub(" ", block)):
        name, b = ctx.name_map.get(raw.lower()), val.upper() in ("T", "TRUE", "1")
        if name is None or values.setdefault(name, b) != b:
            return None
    if not values:
        return None
    flags = [f for f in strict.flags if f != "missing_only_fixed"] + ["default_for_rest"]
    return Parse("ok", {n: values.get(n, default) for n in ctx.names}, flags=flags, answer_start=strict.answer_start,
                 n_blocks=strict.n_blocks)


def generous_parse(ctx: ItemContext, text: str, strict: Parse | None) -> Parse | None:
    """A second reading of a reply the strict parse left unread (`strict` is its result: None when it found no answer
    block). None keeps the strict result."""
    if ctx.fmt.kind.startswith("json_"):
        if strict is None or strict.status == "parse_fail":
            res = _parse_json(ctx, text, generous=True)
            return res if res is not None and res.status == "ok" else None
        return None
    if strict is not None and strict.status == "partial":
        return _default_for_rest(ctx, text, strict) if ctx.fmt.kind == "ans_sat" else None
    if strict is None or strict.status == "parse_fail":
        return _generous_answer(ctx, text)
    return None


# --- validity and correctness ---------------------------------------------------------------------


def judge(ctx: ItemContext, ans: Any) -> tuple[bool | None, bool | None, bool | None]:
    """(correct, valid, optimal) of a parsed answer against the item's ground truth."""
    t, gt = ctx.task, ctx.item["ground_truth"]
    if isinstance(t, ColouringTask):
        if ans == "IMPOSSIBLE":
            return gt.get("colourable") is False, None, None
        if ans == "POSSIBLE":
            return gt.get("colourable") is True, None, None
        if ctx.fmt.kind == "ans_single_colour":
            return ans[ctx.fmt.target] == gt["answer"], None, None
        g = effective_graph(t)
        in_range = all(isinstance(c, int) and c >= 1 and (t.k is None or c <= t.k) for c in ans.values())
        fixed_ok = all(ans.get(v) == c for v, c in t.fixed)
        valid = in_range and fixed_ok and G.is_proper(g, ans)
        if ctx.decision:
            return gt["colourable"] is True, valid, None
        if t.k is None:
            optimal = valid and G.n_colours(ans) == gt["chromatic_number"]
            return optimal, valid, optimal
        return valid, valid, None
    if isinstance(t, SatTask):
        if ctx.fmt.kind == "json_violated":  # D/F E6 probe: the exact set of violated clauses
            return ans == gt["violated"], None, None
        if ans == "UNSAT":
            return gt["satisfiable"] is False, None, None
        if isinstance(ans, str) and ans.startswith("UNSAT/"):  # D/F E5: valid = the listed core is valid
            return gt["satisfiable"] is False, ans == "UNSAT/valid-core", None
        if ans == "SAT":
            return gt["satisfiable"] is True, None, None
        if ctx.fmt.kind == "ans_single_value":  # gt answer: "True" / "False" (backbone) or "either" (free)
            got = "True" if ans[ctx.fmt.target] else "False"
            return gt["answer"] in ("either", got), None, None
        fixed_ok = all(ans.get(v) == b for v, b in t.fixed)
        valid = fixed_ok and S.satisfies(effective_cnf(t), ans)
        if ctx.decision:
            return gt["satisfiable"] is True, valid, None
        return valid, valid, None
    if isinstance(t, KnapsackTask):
        kn = t.knapsack
        valid = kn.feasible(ans, covering=t.covering)
        optimal = valid and kn.value_of(ans) == gt["optimum"]
        return optimal, valid, optimal
    if isinstance(t, TspTask):
        optimal = t.tsp.tour_length(ans) == gt["optimal_length"]
        return optimal, True, optimal
    if isinstance(t, EntailmentTask):
        want = gt["answer"]
        if isinstance(want, list):
            want = sorted(want)
        return ans == want, None, None
    raise TypeError(type(t))


# --- the scored record ----------------------------------------------------------------------------------


def _set_valued(rec: dict[str, Any]) -> bool:
    return bool((rec.get("trace_features") or {}).get("set_valued"))


def outcome(ctx: ItemContext, ans: Any) -> tuple[str | None, str, list[str], list[str], list[str]]:
    """(channel value, outcome-class label, members matching on the channel, members with the same
    answer key, set-valued members whose solution set contains the answer)."""
    classes = ctx.item["extra"]["outcome_classes"]
    by_key = {v: k for k, v in classes.items()}
    other = by_key.get(OTHER, "answer = other")
    value = ctx.channel.key(ans) if ans is not None else None
    label = by_key.get(classify_answer(ctx.channel, set(by_key), ans), other)
    mine = answer_key(ctx.domain, ans)
    on_channel, same_key, in_sets = [], [], []
    sv = ctx.channel.set_valued
    for lbl, spec in sv.items():  # items with a serialised channel: unique solutions are deterministic
        if spec.class_counts is None and value is not None:
            if (spec.solution == value) if spec.size == 1 else spec.contains(ctx.channel.task, value):
                (on_channel if spec.size == 1 else in_sets).append(lbl)
    for lbl, rec in ctx.item["predictions"].items():
        if rec.get("answer") is None or (lbl in sv if "channel_spec" in ctx.item["extra"] else _set_valued(rec)):
            continue
        try:
            if value is not None and ctx.channel.key(rec["answer"]) == value:
                on_channel.append(lbl)
        except (KeyError, TypeError):  # a member answer the channel cannot read (e.g. a string on a bit channel)
            pass
        if mine is not None and answer_key(ctx.domain, rec["answer"]) == mine:
            same_key.append(lbl)
    return value, label, on_channel, same_key, in_sets


def score_response(item: dict[str, Any], view: ResponseView, ctx: ItemContext | None = None) -> dict[str, Any]:
    """Score one response to one item. Returns the per-response record (see docs/RUNNER.md)."""
    ctx = ctx or ItemContext(item)
    text, flags = visible_text(view.content)
    if not ctx.fmt.kind.startswith("json_"):
        plain = unlatex(text)
        if plain != text:
            text = plain
            flags.append("latex_unwrapped")
    truncated = view.finish_reason == "length" or view.native_finish_reason in ("length", "max_tokens", "MAX_TOKENS") or (
        view.max_tokens is not None and view.completion_tokens is not None and view.completion_tokens >= view.max_tokens)
    rec: dict[str, Any] = {
        "scorer_version": SCORER_VERSION,
        "item_id": item["item_id"], "content_hash": item["content_hash"], "presentation_hash": item["presentation_hash"],
        "base_hash": item["base_hash"], "source_hash": item.get("source_hash"), "set_id": item["set_id"],
        "pair_id": item.get("pair_id"), "vertical": item["vertical"], "eval_id": item["eval_id"], "cell": item["cell"],
        "domain": ctx.domain, "item_domain": item["domain"], "answer_format": item["answer_format"], "channel": ctx.channel_name,
        "model": view.model, "provider": view.provider, "generation_id": view.generation_id,
        "finish_reason": view.finish_reason, "native_finish_reason": view.native_finish_reason, "truncated": bool(truncated),
        "prompt_tokens": view.prompt_tokens, "completion_tokens": view.completion_tokens, "reasoning_tokens": view.reasoning_tokens,
        "cost_usd": view.cost, "reasoning_returned": bool(view.reasoning), "reasoning_chars": len(view.reasoning or ""),
        "content_chars": len(view.content or ""),
    }
    result: Parse | None = None
    if view.error is not None:
        category = "api_error"
        detail = view.error
    else:
        strict = result = parse(ctx, text)
        if result is None:
            tail = text[-600:]
            if not text.strip():
                result = Parse("parse_fail", detail="empty content")
                # only for a finished reply: a reasoning trace cut at the cap often just quotes the
                # prompt's answer format, which is not an answer
                if not truncated and view.reasoning and parse(ctx, visible_text(view.reasoning)[0]) is not None:
                    result.flags.append("answer_only_in_reasoning")
            elif (giveup := _giveup_phrase(ctx, tail)) is not None:
                result = Parse("declared_impossible", detail="no answer block; " + giveup.group(0))
            else:
                result = Parse("parse_fail", detail="no answer block")
                if ctx.fmt.kind == "ans_tfu" and _TFU_OPEN.search(tail):
                    result.flags.append("undetermined_without_answer_line")
        # scorer-1.14.0: a finished reply the strict parse leaves a parse failure (or a partial C SAT assignment) is read
        # again, generously; the strict reading of every other reply stands
        if (not truncated and text.strip() and not (view.finish_reason == "content_filter" or view.refusal)
                and ((result.status == "parse_fail" and not _REFUSAL.search(text)) or result.status == "partial")):
            generous = generous_parse(ctx, text, strict)
            if generous is not None:
                result = generous
        category, detail = result.status, result.detail
        if truncated:
            category = "truncated"
        elif view.finish_reason == "content_filter" or view.refusal:
            category = "refusal"
            detail = view.refusal or "finish_reason content_filter"
        elif category == "parse_fail" and _REFUSAL.search(text):
            category = "refusal"
            detail = _REFUSAL.search(text).group(0)
    parsed = result.answer if result is not None and result.status == "ok" else None
    rec.update({
        "category": category, "parse_status": result.status if result else None, "parse_detail": detail,
        "flags": sorted(set(flags + (result.flags if result else []))),
        "parsed": parsed, "answer_key": answer_key(ctx.domain, parsed) if parsed is not None else None,
        "witness": result.witness if result else None,
        "n_answer_blocks": result.n_blocks if result else 0,
        "pre_answer_tokens": tokens.count(text[: result.answer_start] if result and result.answer_start is not None else text),
        "channel_value": None, "outcome_class": None, "members_matched": [], "answer_key_matches": [],
        "sets_matched": [], "correct": None, "valid": None, "optimal": None,
    })
    if category == "ok":
        value, label, on_channel, same_key, in_sets = outcome(ctx, parsed)
        correct, valid, optimal = judge(ctx, parsed)
        rec.update({"channel_value": value, "outcome_class": label, "members_matched": on_channel,
                    "answer_key_matches": same_key, "sets_matched": in_sets, "correct": correct, "valid": valid,
                    "optimal": optimal})
    return rec
