"""LLM coder for the reason a colouring trace gives before answering IMPOSSIBLE (C E5 3-colouring, pc40 runs).

    python analysis/giveup_coder.py --cap-usd 1.00     # paid: about $0.2 for all 1,303 traces; resumes from its output

The rule-based codes in analysis/trace_coding.py say whether a trace attempted a colouring, reached a dead end in its
own partial colouring, or revised. What they cannot read is the reason the trace states for IMPOSSIBLE, and whether it
claims the graph is not 3-colourable: that is prose. This script asks a cheap model (google/gemini-2.5-flash-lite,
temperature 0) one fixed question per trace and keeps only the two codes it returns.

- Input per trace: the whole reasoning if it is at most 3,600 characters, else its last 3,000 characters (the
  conclusion), with the total length stated.
- Output: analysis/out/giveup_coder.jsonl, one line per trace: run, item_id, sample, reason, states_impossible, the
  API-reported cost and the model. No trace text, no response bodies.
- Spend: the repo's client (evals/client.py) and cost guard (evals/cost.py) with a hard cap; the key is read from
  OPENROUTER_API_KEY by the client and never printed or stored. Add the API-reported total to data/runs/LEDGER.md.
- Validation: docs/TRACES.md compares these codes with 30 traces coded by hand before the coder was run.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from reasoning_heuristics.evals.client import OpenRouterClient
from reasoning_heuristics.evals.cost import CapReached, CostGuard
from reasoning_heuristics.evals.models import Pricing

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "analysis" / "out" / "giveup_coder.jsonl"
MODEL = "google/gemini-2.5-flash-lite"
PRICE = Pricing(0.10, 0.40, "OpenRouter model listing, 2026-12-01")
MAX_TOKENS = 80
REASONS = ("stuck_search", "structural_claim", "counting_claim", "guess", "other")
STATES = ("yes", "no", "unclear")

PROMPT = """A model was asked to colour a graph with 3 colours, or to answer IMPOSSIBLE if that cannot be done. It answered IMPOSSIBLE. Below is {which} of its reasoning ({n} characters in total).

Classify the reason the reasoning gives for answering IMPOSSIBLE:
- "stuck_search": it tried to build a colouring (assigning colours to vertices), reached a vertex or conflict it could not resolve, and then answered IMPOSSIBLE.
- "structural_claim": it asserts that a specific structure rules out 3 colours, such as a K4 (4-clique), a vertex adjacent to all three vertices of a triangle, or an odd wheel. Only checking whether such a structure exists does not count.
- "counting_claim": it asserts impossibility from counts, such as the numbers of edges or vertices, degrees or density.
- "guess": it made no real attempt at a colouring and answers IMPOSSIBLE as a guess, or because the problem is too hard or time is short.
- "other": none of these.

Also code whether the reasoning states that the graph cannot be coloured with 3 colours:
- "yes": it states impossibility as its conclusion (for example "therefore it is impossible", "the graph is not 3-colorable").
- "no": it says the graph is probably 3-colourable but answers IMPOSSIBLE anyway.
- "unclear": hedged or mixed.

Reply with exactly one line of JSON and nothing else: {{"reason": "...", "states_impossible": "..."}}

REASONING:
<<<
{text}
>>>"""


def excerpt(text: str) -> tuple[str, str]:
    if len(text) <= 3600:
        return "the whole", text
    return "the last 3,000 characters", text[-3000:]


def build_body(text: str) -> dict:
    which, ex = excerpt(text)
    return {
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT.format(which=which, n=len(text), text=ex)}],
        "temperature": 0,
        "max_tokens": MAX_TOKENS,
    }


def parse_codes(content: str) -> tuple[str | None, str | None]:
    s = content.strip().strip("`")
    if s.startswith("json"):
        s = s[4:]
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j < 0:
        return None, None
    try:
        d = json.loads(s[i:j + 1])
    except json.JSONDecodeError:
        return None, None
    r, st = d.get("reason"), d.get("states_impossible")
    return (r if r in REASONS else None), (st if st in STATES else None)


def targets(runs_root: Path) -> list[tuple[str, str, int, str]]:
    recs = [json.loads(l) for l in gzip.open(REPO / "analysis" / "out" / "trace_coding_traces.jsonl.gz", "rt", encoding="utf-8")]
    want: dict[str, set] = {}
    for r in recs:
        if r["unit"] == "C E5" and r["answer"] == "IMPOSSIBLE":
            want.setdefault(r["run"], set()).add((r["item_id"], r["sample"]))
    out = []
    for run, keys in sorted(want.items()):
        for line in gzip.open(runs_root / run / "raw.jsonl.gz", "rt", encoding="utf-8"):
            x = json.loads(line)
            if (x["item_id"], x["sample"]) in keys:
                text = (x["response"]["choices"][0]["message"].get("reasoning") or "")
                out.append((run, x["item_id"], x["sample"], text))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cap-usd", type=float, required=True)
    ap.add_argument("--runs-root", type=Path, default=REPO / "data" / "runs")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--limit", type=int, default=None, help="code at most this many new traces")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)

    done = set()
    if args.out.exists():
        for line in args.out.read_text().splitlines():
            d = json.loads(line)
            done.add((d["run"], d["item_id"], d["sample"]))
    todo = [t for t in targets(args.runs_root) if (t[0], t[1], t[2]) not in done]
    if args.limit is not None:
        todo = todo[:args.limit]
    print(f"{len(done)} already coded, {len(todo)} to code")
    guard = CostGuard(args.cap_usd, PRICE, MAX_TOKENS)
    client = OpenRouterClient()
    lock = threading.Lock()

    def one(t: tuple[str, str, int, str]) -> None:
        run, item_id, sample, text = t
        body = build_body(text)
        reserve = guard.worst_case(json.dumps(body))
        if not guard.reserve(reserve):
            return
        try:
            res = client.chat(body, on_failed_attempt=guard.book_failed_attempt)
        except Exception as e:  # noqa: BLE001 - recorded and surfaced, not hidden
            guard.release(reserve)
            print(f"call failed for {item_id}/{sample}: {type(e).__name__}", file=sys.stderr)
            return
        resp = res.response or {}
        cost = guard.settle(reserve, resp.get("usage"))
        content = ((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        reason, states = parse_codes(content)
        rec = {"run": run, "item_id": item_id, "sample": sample, "reason": reason, "states_impossible": states,
               "parsed": reason is not None and states is not None, "cost_usd": round(cost, 8), "model": resp.get("model") or MODEL}
        with lock:
            with args.out.open("a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")

    try:
        with ThreadPoolExecutor(args.workers) as ex:
            list(ex.map(one, todo))
    except CapReached as e:
        print(f"cap reached: {e}", file=sys.stderr)
    print(json.dumps(guard.to_json()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
