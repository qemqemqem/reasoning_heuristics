# Reasoning traces on colouring: processing order, first fit, give-ups

*2026-12-01. Step 1 of the evidence-strengthening plan for findings claim 1. Preliminary: dev items, one or two samples
per item, nothing pre-registered.*

**In short.**
- When the order the answer must be written in differs from the order the vertices are listed in (C E1, copies c3 and
  c4), the models' colourings follow first fit in the **answer order**, not the listing order. The clearest case is
  gpt-oss-120b at low effort: 14 of its 80 answers there equal first fit in the answer order and none equal first fit
  in the listing order, against about 0.2 expected by chance.
- The reasoning traces show this choice of order being made while reasoning, not only while writing the answer. On
  those copies, gpt-oss-120b's first colouring pass follows the answer order in 39 of 80 traces and the listing order in
  3. Its final answer is usually a colouring already written out in the trace: 417 of the 433 C E2 traces that reach a
  complete colouring.
- So the FF-LIST pattern in findings claim 1 is better described as first fit in the order the answer is requested in.
  It is a processing order, but one taken from the answer format. On C E2 the two orders are the same, so C E2 alone
  cannot tell them apart. The other models follow the same direction with smaller counts, and gpt-oss-20b's answers
  show no preference (4 and 4).
- Within a pass, the colour choices are mostly first fit: 85–92% of first-pass assignments for gpt-oss and 66–73% for
  Qwen3, against about 50% for a random proper colour.
  - Wrong C E2 colourings that equal FF-LIST's come from a first pass in list order that is all first fit (82 of 124 for
    gpt-oss-120b over both samples).
  - Most other wrong colourings also come from a list-order pass, but one with non-first-fit choices (23 of 350 are
    list order and all first fit).
- Before answering IMPOSSIBLE on a 3-colourable graph, the models do one of two things:
  - gpt-oss-20b at low effort mostly makes no attempt and guesses;
  - gpt-oss-120b and Qwen3 mostly try to colour, repair locally, get stuck and give up.

  Claimed structural obstructions (a K4 and the like) are rare: 14 of 950 traces, as coded by an LLM. The attempts are
  not list-order first fit: they rarely reach FF-LIST's own dead end. That is why the give-ups do not track the
  STUCK/CONTROL split.

## What was coded

**Traces.** Every response to a colouring item that carries reasoning text: 3,908 traces in all.

- **Units:**
  - C E2 colouring (pc20);
  - C E1 colouring (pc20);
  - C E5 3-colouring (pc40).
- **Settings:**
  - gpt-oss-20b and gpt-oss-120b at low effort, with two samples per item: the 2026-11-18 run plus the new sample of the
    2026-11-19 repeat run. The repeat run's sample 0 is the original response served from the cache (LEDGER.md), so it is
    dropped.
  - Qwen3-14B and Qwen3-32B in the thinking condition (one sample).
  - gpt-oss-20b and gpt-oss-120b at high effort on dev (one sample, C E1/C E2/C E5 dev items).

  Counts per setting and unit are in `analysis/out/trace_coding.md`.

**How.** `analysis/trace_parse.py` is a rule-based parser. It extracts the sequence of colour assignments a trace commits
to, in order, with restart cues.

- It handles both styles:
  - gpt-oss's terse style ("v26 adjacent v75, v44(1), v25. Can't use 1 ... assign 2.", bare vertex numbers, letter
    colours);
  - Qwen3's prose ("3. v52: neighbors are v55 (1), ... Assign 3.").
- Deliberation counts once ("choose 2? ... cannot 2. choose 3"). References such as "v44(1)" are never assignments.
- Degree lists are skipped.

`analysis/trace_coding.py` turns the assignments into codes.

- **First pass:** runs up to the first restart cue, or to the point where the pass's first vertex gets a new colour.
- **Commit order:** the order in which the first pass first colours each vertex. Its Kendall τ is taken with:
  - the listing order;
  - the label order;
  - the requested answer order (OUT);
  - the order the answer was written in (EMITTED, C E1 c5 only);
  - breadth-first order from the first listed vertex (BFS);
  - and, for C E5, edge-mention order.

  "Follows σ" means τ ≥ 0.8, the trace criterion in C_constructive.md, E1. For a random order of 16 vertices τ has
  standard deviation about 0.19, so τ ≥ 0.8 by chance is negligible.
- **First fit:** for each new assignment in the first pass, whether it is the lowest colour not on an already-coloured
  neighbour (by the true graph). The chance level for each assignment is the probability that a uniformly random proper
  colour from 1..(highest colour so far + 1) is the first-fit one.
- **Revisions:** a vertex given a different colour within a pass. **Passes** are counted too.
- **Final answer:**
  - whether the answer's partition is a complete colouring the trace reaches at some point;
  - whether it equals the first pass.
- **C E5:**
  - a structural give-up category: no attempt (fewer than 3 first-pass assignments), attempt with repair or restart,
    single attempt reaching a dead end in its own partial colouring, or attempt with no dead end found;
  - whether FF-LIST's stuck vertex is blocked (all 3 colours on its coloured neighbours) in the trace's first pass.

**The stated reason for IMPOSSIBLE** is prose, so it was coded by an LLM (`analysis/giveup_coder.py`).

- **Coder:** google/gemini-2.5-flash-lite, temperature 0, one fixed prompt returning JSON. The input is the whole trace
  if it is at most 3,600 characters, else its last 3,000 characters.
- **Reasons:**
  - stuck search;
  - structural claim (K4, a vertex adjacent to a triangle, odd wheel);
  - counting claim;
  - guess;
  - other.
- **Spend:** $0.161073 API-reported, against a $1.00 cap: 10 pilot calls plus 1,303 traces, of which 353 were the
  duplicated repeat-run responses. It is logged in `data/runs/LEDGER.md`. The key was read only by the repo's client.
- **Codes:** `analysis/out/giveup_coder.jsonl`, with no trace text.

**C E1 answers** (`analysis/order_source.py`). Each colouring is compared, as a partition, with first fit in each order.

- **Control:** first fit in an order that another copy of the same base graph presents, but this prompt does not (c4's
  random answer order, c6's relisting, c2's listing). It uses the same graph and the same rule, so it is a
  structure-matched chance level.
- **Second chance level:** the stored random-order first fit distribution (RO-FF).

## How well the codes can be trusted

**Self-consistency on every trace.** Traces often restate a colour in passing ("v44(1)"). Each such restatement is
checked against the parsed colouring at that point.

- They agree on 98–99.6% of checks on C E2 for the four low-effort and thinking settings, and 96% for the high-effort
  runs. For example, gpt-oss-20b low agrees on 31,792 of 32,335 and Qwen3-14B on 79,460 of 80,206.
- Mean coverage (the share of vertices the parser sees coloured) is 0.97–1.0 on C E2 and C E1.

**Hand validation** (`analysis/validation/`, `analysis/out/trace_validation.json`). Traces were read in full and coded by
hand: the first-pass sequence, all first fit, revision or restart, and whether the answer was reached.

- **Development set, 36 traces.** The parser was fixed after comparing on these traces, so these numbers are optimistic.
  - Before the fixes: list-order classification agreed on 27 of 32, all first fit on 25 of 32, revision on 24 of 29.
  - After the fixes: list order 31/32, answer order 9/10, all first fit 29/32, revision 28/29, answer reached 26/29,
    give-up category 7/7.
- **Fresh set (headline numbers).** 18 colouring traces drawn after the fixes and never used for tuning. Two of the 20
  drawn are excluded: one had been read during development and one was not coded.
  - Follows the listing order: 18/18.
  - Follows the answer order: 7/9.
  - Parser's first-pass sequence within τ ≥ 0.8 of the hand sequence: 15/18.
  - All first fit: 13/17.
  - Revision or restart: 14/16.
  - Answer reached in the trace: 12/17.
- **The errors lean one way.** Every all-first-fit disagreement (4) is a trace the hand code calls all first fit and the
  parser does not. This happens when the parser commits a tentative colour the trace then rejects. Every
  answer-reached disagreement (5) is the parser missing one assignment. So the first-fit counts and the answer-reached
  counts below are, if anything, low.

**LLM coder.** Checked against 30 IMPOSSIBLE traces coded by hand before it was run.

- The reason agreed on 28 of 30. One hand guess became a counting claim. One hand structural claim (a vertex adjacent to
  all three vertices of a triangle) became stuck search, so structural claims may be undercounted.
- Its second code, whether the trace states that the graph is not 3-colourable, agreed on only 15 of 30. It tends to read
  "I'll output IMPOSSIBLE" as a statement of impossibility. That code is not used.

## Results

### 1. Processing order in the traces

**C E2.** The listing order is also the answer order here. The first pass follows the listing order in:
- 320 of 593 coded traces for gpt-oss-20b low;
- 407 of 599 for gpt-oss-120b low;
- 131 of 298 for Qwen3-14B thinking;
- 127 of 286 for Qwen3-32B thinking.

Label order is followed in at most 3 traces per setting. Breadth-first order from the first vertex is followed in 49, 22,
4 and 2.

Qwen3 often starts elsewhere: it colours a claimed clique first, or goes by degree, then follows the list.

At high effort, gpt-oss rarely follows any of these orders: 5 of 56 and 5 of 74 traces follow the listing order.

**C E1, where the orders are pulled apart.** Counts are traces whose first pass follows each order, with coded traces as
the denominator. On c2 the answer order is the listing order; on c3 it is the label order; on c4 it is random.

| setting | c2: listing (= answer) | c3+c4: answer order | c3+c4: listing order |
|---|---|---|---|
| gpt-oss-20b low | 25/40 | 22/79 | 9/79 |
| gpt-oss-120b low | 30/40 | 39/80 | 3/80 |
| Qwen3-14B thinking | 8/19 | 11/39 | 3/39 |
| Qwen3-32B thinking | 10/20 | 9/40 | 4/40 |

On c4, the answer order (random) and the label order are different, so c4 alone separates the answer order from labels:
- gpt-oss-120b follows the answer order in 22 of 40 traces and the label order in 0;
- gpt-oss-20b follows them in 9 of 39 and 0 of 39.

On c5 the prompt lets the model choose the answer order. The answers are written in listing order in:
- 34 of 39 responses for gpt-oss-20b low;
- 37 of 40 for gpt-oss-120b;
- 20 of 20 for Qwen3-14B;
- 16 of 19 for Qwen3-32B.

The traces in some cases state the reason. Qwen3-32B on a c3 copy: "make a list of the vertices in the order required for
the answer and process them one by one". gpt-oss-120b: "try greedy. Order given." It then starts with the first vertex
of the requested answer order.

### 2. First fit in the traces

**Share of first-pass assignments that are first fit (C E2).**

| setting | first fit / assignments | % | expected for a random proper colour | traces whose first pass is all first fit |
|---|---|---|---|---|
| gpt-oss-20b low | 7,571/8,881 | 85% | 4,754.6 (54%) | 116/593 |
| gpt-oss-120b low | 8,493/9,224 | 92% | 5,050.6 (55%) | 209/599 |
| Qwen3-14B thinking | 2,797/3,844 | 73% | 1,962.9 (51%) | 115/298 |
| Qwen3-32B thinking | 2,433/3,698 | 66% | 1,787.5 (48%) | 120/286 |

C E1 and C E5 are similar (trace_coding.md).

Non-first-fit choices take three forms:
- a fresh colour for a vertex with no coloured neighbour ("choose color2");
- a colour forced by a misread edge, such as a hallucinated clique;
- a tentative colour later changed.

**What separates FF-LIST's wrong colourings from the other wrong colourings (C E2, sample 0, the runs in claim 1).**

| setting | group | responses | first pass in list order | first pass all first fit | both | answer = first pass |
|---|---|---|---|---|---|---|
| gpt-oss-20b low | equal FF-LIST | 40 | 37 | 29 | 29 | 26 |
| gpt-oss-20b low | other wrong | 216 | 101 | 13 | 4 | 118 |
| gpt-oss-120b low | equal FF-LIST | 64 | 55 | 47 | 42 | 44 |
| gpt-oss-120b low | other wrong | 173 | 109 | 29 | 9 | 118 |
| Qwen3-14B thinking | equal FF-LIST | 99 | 61 | 52 | 50 | 49 |
| Qwen3-14B thinking | other wrong | 102 | 37 | 26 | 17 | 9 |
| Qwen3-32B thinking | equal FF-LIST | 80 | 50 | 42 | 41 | 26 |
| Qwen3-32B thinking | other wrong | 104 | 33 | 31 | 19 | 10 |

For gpt-oss, the wrong colourings that are not FF-LIST's still mostly come from a list-order pass (101 of 214 and 109 of
172 coded). The difference is the colour rule: 13 of 214 and 29 of 172 of those passes are all first fit, against 29 of
40 and 47 of 64 for the FF-LIST group.

This explains the finding that most gpt-oss wrong colourings equal no member's. They are list-order greedy with
non-first-fit choices.

For Qwen3, the "other wrong" group mostly comes from later passes: the answer equals the first pass in 9 and 10 cases.

### 3. Revisions and the final answer (C E2)

**gpt-oss at low effort writes down what its trace computed.**
- In 417 of the 433 gpt-oss-120b traces that reach a complete colouring, the answer is one of the colourings the trace
  reached. For gpt-oss-20b it is 383 of 436.
- The answer equals the first pass in 401 of 427 and 337 of 404 traces whose first pass is complete.
- Revisions are moderate: 158 of 599 and 339 of 593 traces.

**Qwen3 in the thinking condition revises a great deal.**
- 245 of 298 and 256 of 286 traces revise.
- 259 of each run to two or more passes.
- The answer is a colouring reached in the trace in 297 of 298 and 285 of 286 traces, but equals the first pass in only
  80 of 152 and 53 of 137.

At high effort, gpt-oss revises too: 46 of 56 and 61 of 74 traces.

### 4. Reading vs writing: what the data can and cannot say

**Can say.**
- In C E1, the colourings and the traces both follow the requested answer order when it differs from the listing
  order.
  - The answer evidence is clear for gpt-oss-120b. Over 80 c3/c4 answers, 14 equal FF in the answer order and 0 equal FF
    in the listing order. On c4 alone it is 7 and 0, with 0 equal to FF in label order. The controls (first fit in orders
    the prompt does not present) give 0 matches, and RO-FF expects 0.17.
  - The trace evidence is the same: 39 of 80 first passes follow the answer order and 3 follow the listing order.
  - The order is taken up while reasoning (the first pass is in the reasoning, before any answer is written). The answer
    then copies a colouring from the trace.
  - It is not "process in reading order, then write in the requested order". That would produce FF-LIST colourings on
    c3/c4, and gpt-oss-120b gives none.
- For Qwen3-14B the answers point the same way: 9 against 2 of 40 c3/c4 answers, and 11 against 3 of 39 traces. For
  Qwen3-32B the counts are too small to separate the orders: 4 against 3 answers, and 9 against 4 traces.
- For gpt-oss-20b the answers do not separate the orders: 4 against 4 of 80. Its traces lean towards the answer order,
  22 against 9 of 79, but many follow neither.

**Cannot say.**
- Whether this holds on C E2 itself. There the two orders coincide. The C E1 graphs come from the same generator family
  and the same models, but are different items.
- Why the answer order wins. It could be a learned habit of solving in the order of the output. It could also be that the
  answer order is simply the last vertex list in the prompt, nearest the question. The counts are small: one or two
  samples on 40 c3/c4 items.
- Whether a first-fit pass reflects first fit as a procedure, or the trace's own narration of whatever it did. The trace
  is the model's written reasoning, not its computation.

### 5. What precedes IMPOSSIBLE on 3-colourable graphs (C E5)

The table gives counts of IMPOSSIBLE answers in two cells. In STUCK, list-order first fit gets stuck. In CONTROL, it
succeeds. The structural category is from the parser; the reason is from the LLM coder.

| setting | cell | IMPOSSIBLE / responses | no attempt | attempt, repair or restart | attempt, dead end | LLM: stuck search | LLM: guess | LLM: structural or counting |
|---|---|---|---|---|---|---|---|---|
| gpt-oss-20b low | STUCK | 304/320 | 182 | 98 | 9 | 134 | 163 | 5 |
| gpt-oss-20b low | CONTROL | 75/80 | 48 | 18 | 2 | 30 | 45 | 0 |
| gpt-oss-120b low | STUCK | 263/320 | 61 | 185 | 15 | 201 | 59 | 3 |
| gpt-oss-120b low | CONTROL | 55/80 | 8 | 44 | 2 | 47 | 8 | 0 |
| Qwen3-14B thinking | STUCK | 101/149 | 1 | 100 | 0 | 98 | 0 | 3 |
| Qwen3-14B thinking | CONTROL | 18/37 | 2 | 16 | 0 | 15 | 0 | 3 |
| Qwen3-32B thinking | STUCK | 109/157 | 3 | 106 | 0 | 107 | 0 | 2 |
| Qwen3-32B thinking | CONTROL | 25/40 | 0 | 25 | 0 | 23 | 0 | 2 |

The remaining parser category, attempt with no dead end found, is 15, 7, 2, 1 and 0 for the rest. "Other" from the LLM
coder is 2 (gpt-oss-20b STUCK) and 0 elsewhere.

**What the table shows.**
- gpt-oss-20b at low effort gives up mostly without trying. In 182 of 304 STUCK and 48 of 75 CONTROL traces it makes no
  real attempt. Typical: "Likely possible. Hard manually. ... I'll answer IMPOSSIBLE." The median trace before IMPOSSIBLE is
  422 characters long on STUCK and 384 on CONTROL. For gpt-oss-120b it is about 5,000; for Qwen3, about 39,000.
- gpt-oss-120b and Qwen3 give up after searching. They colour, repair locally, hit a vertex that sees all three colours,
  and conclude impossibility. Qwen3 usually concludes after several restarts: "Given the repeated conflicts in different
  assignment paths, it's likely that the graph is not 3-colorable".
- Claimed obstructions are rare. The LLM coder found 14 structural claims among 950 IMPOSSIBLE traces (4, 0, 6 and 4 by
  setting) and 4 counting claims. Qwen3 often checks for a K4 along the way without claiming one.
- The attempts are not list-order first fit, so they do not hit FF-LIST's dead end.
  - **gpt-oss-120b on STUCK.** 161 of 202 attempts follow the listing order, but only 34 are all first fit. FF-LIST's
    stuck vertex is blocked in the first pass of 35 of 202.
  - **The rest.** The same holds with smaller counts: 7, 23 and 15 all-first-fit attempts out of 122, 100 and 106.
  - **CONTROL.** These attempts get stuck as well, for the same reasons: non-first-fit choices and misread edges.
    gpt-oss-120b has 0 all-first-fit attempts among 47.
  - So the gap between STUCK and CONTROL that list-order first fit predicts does not appear.

UNSAT answers on satisfiable formulas (C E1 3-SAT, C E5 SAT) were not coded.

## What this means for findings claim 1

The counts in claim 1 stand. The traces confirm what the claim says can be confirmed: the matching wrong colourings come
from a list-order first-fit pass written out in the reasoning. Of the 64 gpt-oss-120b matches, 42 have a first pass that
is both in list order and all first fit. For Qwen3-14B it is 50 of 99.

The open question the claim names now has a partial answer. In C E1, where the orders are pulled apart, the order that
matters is the requested answer order, not the listing order: clearly for gpt-oss-120b, weakly for Qwen3, and not
separable for gpt-oss-20b. And it is taken up while reasoning, not only while writing.

The claim's wording "first fit in the listed vertex order" should be qualified accordingly. This document leaves
docs/results/findings.html unchanged.

## Reproducing

```bash
python analysis/trace_coding.py          # analysis/out/trace_coding.{json,md}, trace_coding_traces.jsonl.gz (~2 min)
python analysis/order_source.py          # analysis/out/order_source.{json,md}
python analysis/validation/check.py      # analysis/out/trace_validation.json
python analysis/giveup_coder.py --cap-usd 1.00   # paid; resumes, so re-running costs nothing once complete
pytest tests/test_trace_coding.py
```
