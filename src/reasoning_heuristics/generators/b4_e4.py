"""B4/C4 E4: issue-structure minimal pairs in the monadic fragment ("Some A are B" vs "Some B are A").

Design (B4/C4 §2.5 E4, §2.10), per frame (two count nouns A, B and a person n):
    F  "Some of the A in the club are B" (SomeAB) | "Some of the B in the club are A" (SomeBA)
       | control "There is an A in the club, and there is a B in the club" (Ctrl)
    K  categorical "n is one of the A in the club" (catA) | "... of the B ..." (catB)
    O  quantified sentence first (Qf) | categorical first (cf)
    probe: n is the other noun ("Does it follow that n is a B?"); g = NO in all 12 cells.

Quantified sentences are stored as propositional groundings over the named person n and one
anonymous witness w (heuristics/b4_a.py states the encoding and why a two-element domain decides
every E4 question). So the ground truth, its independent recomputation (validate/independent.py:
CaDiCaL on the grounding) and the propositional members run unchanged, and the tests also check
every ground truth against a brute force over all monadic structures with up to four individuals.

Members (the library's E4 rows):
- ETR-default / ETR-1p: `ETR-MONADIC` (PyETR on the quantified views) with the pre-registered
  NL->issue map: the restrictor of the "some" sentence and the predicate of the categorical are at
  issue. ETR-noissue: the same views without marks (v1's effective setting).
- MATCH-A: the zoo's MATCH-A on the grounding, which keeps the disjunct of the "some" sentence
  that shares a literal with the categorical, i.e. instantiates the existential to n: this is
  the doc's MATCH-Q ("named MATCH-A so the weights pool", §2.5 E4).
- CW-MIN: `CW-DCA`, closed world with domain closure (only n exists), the doc's "CW + domain
  closure", listed under the label CW-MIN as the library does.
- A1/A2 cues, SAMPLE-3, EXACT and the nuisance nulls as in E1/E2. The rate members (SAMPLE-3,
  NOISY-EXACT, PERCEPTION-NOISE) read the grounding, so their rates differ from the library's
  scratch numbers (e.g. SAMPLE-3 P(YES) = 0.51 on a "some" cell, 0.30 on a control cell; the
  library has 0.58 and 0.36).

Readings of the doc:
- Nouns are hobby and craft roles ("painters", "sculptors") with no subset relation among them,
  usable as subject and as complement ("Some of the poets in the club are sailors"). The doc's
  judge prompt for world-knowledge subset relations is not run (no model calls); the pool was
  curated by hand instead (no "artist", "musician" or synonyms such as cook / chef).
- The lexicon units are the person's name, the singular noun (the atoms are "Ann@poet") and the
  witness's placeholder word, which never appears in a prompt; all three come from the split's
  lexicon partition.
- MM (mReasoner) has no row: the doc leaves it "to verify".

Set = one frame (12 cells). The base is SomeAB·catA·Qf and every other cell is derived from it.
The two "some" sentences use the same words (asserted: equal token multisets), the categorical
sentence is identical across F, and O variants are permutations; items that differ only in O or
in F share the premise content (`content_hash` and `pair_id`; the grounding of "Some A are B" and
"Some B are A" is the same formula up to conjunct order), so the F pairs are matched exactly.
"""

from __future__ import annotations

from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.counterfactual import surface
from reasoning_heuristics.generators import b4_a_util as U
from reasoning_heuristics.generators import b4_common as B
from reasoning_heuristics.generators.common import GenStats, content_hash, make_item, set_hash
from reasoning_heuristics.hashing import sha
from reasoning_heuristics.heuristics.tasks import EntailmentTask, load_task
from reasoning_heuristics.lexicon import lexicon
from reasoning_heuristics.problems.entailment import formula as F
from reasoning_heuristics.seeds import TIERS, base_seed, rng_for
from reasoning_heuristics.validate.truth import truth

VERTICAL, EVAL_ID = "B4/C4", "E4"
LEXICON_PARTITIONED = True
FORMS = ("SomeAB", "SomeBA", "Ctrl")
CATS = ("A", "B")
ORDERS = ("Qf", "cf")
# Count nouns for club members (singular, plural): roles with no subset relation among them.
NOUNS = [(w, w + "s") for w in (
    "painter sculptor singer dancer poet potter juggler climber swimmer cyclist runner rower golfer gardener baker "
    "knitter fencer archer drummer pianist violinist cellist guitarist sailor pilot hiker skier surfer diver boxer "
    "wrestler jockey tailor weaver carver glazier actor farmer fisher birdwatcher photographer chess-player"
).split() if "-" not in w]
WITNESS = ("someone", "somebody", "another", "other", "anyone", "stranger", "visitor", "guest")
CLUB = "the club"

SPECS = [
    ("EXACT", "EXACT", {}),
    ("ETR-default", "ETR-MONADIC", {"procedure": "default", "issue": "mapped"}),
    ("ETR-1p", "ETR-MONADIC", {"procedure": "1p", "issue": "mapped"}),
    ("ETR-noissue", "ETR-MONADIC", {"procedure": "default", "issue": "none"}),
    ("MATCH-A", "MATCH-A", {}),
    ("CW-MIN", "CW-DCA", {}),
    ("PRIMACY", "PRIMACY", {}),
    ("RECENCY", "RECENCY", {}),
    ("AFFIRM", "AFFIRM", {}),
    ("ALWAYS-YES", "ALWAYS-YES", {}),
    ("NONE", "NONE", {}),
    ("SAMPLE-3", "SAMPLE-m", {"m": 3}),
    ("NOISY-EXACT", "NOISY-EXACT", {"p": 0.01}),
    ("PERCEPTION-NOISE", "PERCEPTION-NOISE", {"p_d": 0.02, "p_f": 0.01}),
    ("RANDOM", "RANDOM", {}),
]


def cells(params: dict[str, Any]) -> list[str]:
    return [f"{f}·cat{k}·{o}" for f in FORMS for k in CATS for o in ORDERS]


def article(noun: str) -> str:
    return ("an " if noun[0] in "aeiou" else "a ") + noun


def build(person: str, witness: str, a: tuple[str, str], b: tuple[str, str], form: str, cat: str,
          order: str) -> tuple[EntailmentTask, list[str], str]:
    """The grounded task, its statements and the probe clause. a, b = (singular, plural)."""
    L = F.lit
    n = {x: f"{person}@{x}" for x in (a[0], b[0])}
    w = {x: f"{witness}@{x}" for x in (a[0], b[0])}
    if form == "Ctrl":
        q = F.conj(F.disj(L(n[a[0]]), L(w[a[0]])), F.disj(L(n[b[0]]), L(w[b[0]])))
        q_text = f"There is {article(a[0])} in {CLUB}, and there is {article(b[0])} in {CLUB}."
    else:
        r, p = (a, b) if form == "SomeAB" else (b, a)
        q = F.disj(F.conj(L(n[r[0]]), L(n[p[0]])), F.conj(L(w[r[0]]), L(w[p[0]])))
        q_text = f"Some of the {r[1]} in {CLUB} are {p[1]}."
    k, other = (a, b) if cat == "A" else (b, a)
    c, c_text = L(n[k[0]]), f"{person} is one of the {k[1]} in {CLUB}."
    premises, statements = ((q, c), [q_text, c_text]) if order == "Qf" else ((c, q), [c_text, q_text])
    return EntailmentTask(premises, L(n[other[0]]), "YN"), statements, f"{person} is {article(other[0])}"


def generate(tier: str, seed: int, per_cell: int | None = None, repeat_prompt: bool = False) -> tuple[list, dict]:
    per_cell = per_cell or TIERS[tier].default_per_cell
    split = TIERS[tier].split
    nouns = [nb for nb in NOUNS if U.in_split([nb[0]], split)]
    people = lexicon("names", split)
    witness = U.first_in_split(WITNESS, split)
    if witness is None:
        raise ValueError(f"no witness placeholder in the {split} partition")
    stats = GenStats()
    items = []
    attempt = 0
    used_bases: set[str] = set()
    while stats.accepted < per_cell:
        bseed = base_seed(tier, seed, attempt)
        attempt += 1
        stats.attempts += 1
        rng = rng_for(bseed, "B4-E4-is")
        ia, ib = (int(i) for i in rng.choice(len(nouns), 2, replace=False))
        a, b = nouns[ia], nouns[ib]
        person = U.draw(rng, people, 1, "names")[0]
        set_id = set_hash(bseed, "E4")
        base_hash = content_hash(build(person, witness, a, b, "SomeAB", "A", "Qf")[0])
        frame = {"person": person, "A": list(a), "B": list(b), "witness": witness, "place": CLUB}
        frame_items = []
        for form in FORMS:
            for cat in CATS:
                for order in ORDERS:
                    task, statements, question = build(person, witness, a, b, form, cat, order)
                    cell = f"{form}·cat{cat}·{order}"
                    gt = truth(task)
                    prompt = U.render_prompt(statements, question, repeat_prompt=repeat_prompt)
                    frame_items.append(make_item(
                        vertical=VERTICAL, eval_id=EVAL_ID, set_id=set_id, cell=cell, domain="entailment",
                        framing="club", prompt=prompt, answer_format=B.YN_ANSWER, task=task, ground_truth=gt,
                        specs=SPECS, channel=B.channel("YN"), seed=bseed, tier=tier, generator=__name__,
                        base_hash=base_hash, source_hash=None if cell == "SomeAB·catA·Qf" else base_hash,
                        pair_id=sha({"content": task.content_key(), "set": set_id}),
                        params={"F": form, "K": cat, "O": order, "frame": frame,
                                "restrictor_is_categorical": (form, cat) in (("SomeAB", "A"), ("SomeBA", "B")),
                                "grounding": "domain {person, witness}; see heuristics/b4_a.py",
                                "prompt_tokens": tokens.count(prompt), "tokenizer_proxy": tokens.PROXY_NAME,
                                "repeat_prompt": repeat_prompt},
                        notes="Issue-structure minimal pair. Quantified sentences are stored grounded over the named "
                              "person and one witness; ETR members read the quantified views back from the grounding.",
                        cell_note=f"Cell {cell}: the ground truth is {gt['answer']}.",
                    ))
        problems = check_set(frame_items)
        if problems:
            stats.reject("set invariant failed: " + problems[0][:60])
            continue
        bases = {it.base_hash for it in frame_items}
        if bases & used_bases:
            stats.reject("duplicate frame (a base already drawn)")
            continue
        used_bases |= bases
        items += frame_items
        stats.accepted += 1
    return items, stats.to_json()


def check_set(items: list) -> list[str]:
    errs = []
    by = {(it.params["F"], it.params["K"], it.params["O"]): it for it in items}
    for it in items:
        if it.ground_truth["answer"] != "NO":
            errs.append(f"{it.cell}: ground truth {it.ground_truth['answer']} (design: NO)")
    some = {f: load_task(by[(f, "A", "Qf")].instance).premises[0] for f in ("SomeAB", "SomeBA")}
    if not (F.entails([some["SomeAB"]], some["SomeBA"]) and F.entails([some["SomeBA"]], some["SomeAB"])):
        errs.append("the two 'some' sentences are not logically equivalent")
    for cat in CATS:
        for order in ORDERS:
            errs += surface.equal_token_multisets({f: by[(f, cat, order)].prompt for f in ("SomeAB", "SomeBA")})
        for form in FORMS:
            errs += surface.equal_token_multisets({o: by[(form, cat, o)].prompt for o in ORDERS})
        cat_lines = {f: by[(f, cat, "cf")].prompt.split("\n")[1] for f in FORMS}
        if len(set(cat_lines.values())) != 1:
            errs.append(f"cat{cat}: the categorical sentence differs across F")
    for (form, cat, order), it in by.items():
        issue = it.params["restrictor_is_categorical"]
        want = {"ETR-default": issue, "ETR-1p": issue and order == "Qf", "ETR-noissue": False,
                "MATCH-A": form != "Ctrl", "CW-MIN": True, "EXACT": False}
        for label, yes in want.items():
            if it.predictions[label]["answer"] != ("YES" if yes else "NO"):
                errs.append(f"{it.cell}: {label} answers {it.predictions[label]['answer']}, not the design's")
    return errs
