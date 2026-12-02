"""The erotetic theory (ETR) in the zoo: where its members predict, whether they discriminate, and how often smoke-run
answers match them (docs/HEURISTIC_TAXONOMY.md §3.3; 2026-12-02). No API calls.

    python analysis/etr_audit.py items [--workers 3]          # parts 1-3, every committed item file: analysis/out/etr_audit_items.{txt,json}
    python analysis/etr_audit.py runs RUN_DIR ... --out NAME  # part 4, scored or raw runs: analysis/out/NAME.{txt,json}

The committed outputs: `runs` on the three 2026-12-02 smoke runs of the new evals (etr_audit_smoke:
data/runs/2026-12-02-smoke-new-{gpt-oss-20b,gpt-oss-120b}-thinking-low-deepinfra and -qwen3-14b-thinking-high, #97)
and on the pilot runs (etr_audit_pilot: data/runs/2026-11-18-pc20-* and -pc40-*).

Part 1, committed items. Every prediction an item lists whose member is an ETR member (ETR-default, ETR-1p, ETR/TFU,
ETR-MONADIC), per item file and label. "Unique" means no listed member outside ETR gives an answer that the item's
scoring channel files with ETR's (the scorer's own matching, `evals.scoring.outcome`: deterministic answers on the
channel, and set-valued members whose solution set holds the answer); "tie" means at least one does. "Wrong" is
against the ground truth on the channel. The nearest member is the one that ties most often; "confounded" marks a
label that ties with one member on every item. Items of a file that list ETR elsewhere but not on this item are n/c.

Part 2, the overlay (`identify/etr_overlay.py`): the same columns for ETR members computed post hoc on items that do
not list them, including ETR-CNF on SAT items.

Part 3, ETR-CNF's variants on SAT items (dev and pilot tiers): how often each answers UNSAT, by the formula's truth,
and how often its answer is the constant give-up's (ALWAYS-UNSAT).

Part 4, model runs: for each run, on items where an ETR member predicts (listed or overlay), the ok responses, the
wrong ones, the wrong ones that equal an ETR prediction, and those that equal an ETR prediction and no other member's.
Scored runs are read as scored; a raw run without scored.jsonl.gz is scored here with the current scorer, on the
committed items (checked against each response's content hash).
"""

from __future__ import annotations

import argparse
import collections
import gzip
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
OUT = REPO / "analysis" / "out"
ITEMS = REPO / "data" / "items"
ETR_MEMBERS = ("ETR-default", "ETR-1p", "ETR/TFU", "ETR-MONADIC", "ETR-CNF")


def is_etr(member: str) -> bool:
    return member in ETR_MEMBERS


def _ctx(item):
    from reasoning_heuristics.evals.scoring import ItemContext

    return ItemContext(item)


def matches(ctx, ans: Any) -> tuple[list[str], bool | None]:
    """Non-ETR members whose prediction the scorer files with `ans`, and whether `ans` is wrong on the channel."""
    from reasoning_heuristics.evals.scoring import outcome

    value, _, on_channel, _, in_sets = outcome(ctx, ans)
    preds = ctx.item["predictions"]
    same = sorted({lbl for lbl in on_channel + in_sets if lbl in preds and not is_etr(preds[lbl]["member"])})
    truth = ctx.item["ground_truth"].get("answer")
    if truth is None and "satisfiable" in ctx.item["ground_truth"]:
        truth = "SAT" if ctx.item["ground_truth"]["satisfiable"] else "UNSAT"
    wrong = None
    try:
        from reasoning_heuristics.evals.scoring import judge

        correct = judge(ctx, ans)[0]
        wrong = None if correct is None else not correct
        if ctx.task.domain == "entailment" and value is not None and truth is not None:
            wrong = value != ctx.channel.key(truth)  # "X" is NO on a yes/no channel
    except Exception:  # noqa: BLE001  (an answer the judge cannot read is reported as unknown)
        wrong = None
    return same, wrong


def key_matches(item: dict[str, Any], ans: Any) -> tuple[list[str], bool | None]:
    """`matches` for items the scorer does not score (the spec evals: A/H E8, B4/C4 E7, C E6, D/F E8, E E6): the
    same test on the zoo's answer keys (`heuristics.answers.answer_key`) instead of the channel."""
    from reasoning_heuristics.heuristics.answers import answer_key

    dom = {"entailment_task": "entailment", "sat_task": "sat", "coloring_task": "coloring",
           "knapsack_task": "knapsack"}[item["instance"]["kind"]]
    mine = answer_key(dom, ans)
    same = sorted(lbl for lbl, r in item["predictions"].items()
                  if not is_etr(r["member"]) and r.get("answer") is not None and answer_key(dom, r["answer"]) == mine)
    gt = item["ground_truth"]
    truth = gt.get("answer", ("SAT" if gt["satisfiable"] else "UNSAT") if "satisfiable" in gt else None)
    if dom == "sat" and isinstance(ans, dict) and "satisfiable" in gt:
        wrong = not gt["satisfiable"]  # every ETR-CNF assignment satisfies the formula
    else:
        wrong = None if truth is None else answer_key(dom, ans) != answer_key(dom, truth)
    return same, wrong


def item_rows(path_str: str) -> list[dict[str, Any]]:
    """Per (item, ETR label) rows for one item file: listed predictions (part 1) and overlay ones (part 2)."""
    from reasoning_heuristics.identify.etr_overlay import etr_records

    path = Path(path_str)
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        items = [json.loads(line) for line in fh if line.strip()]
    listed_kinds: dict[str, set[str]] = collections.defaultdict(set)  # label -> instance kinds of the items listing it
    for it in items:
        for lbl, r in it["predictions"].items():
            if is_etr(r["member"]):
                listed_kinds[lbl].add(it["instance"]["kind"])
    for it in items:
        base = {"file": f"{path.parent.name}/{path.name}", "tier": path.parent.name, "vertical": it["vertical"],
                "eval": it["eval_id"], "kind": it["instance"]["kind"], "cell": it["cell"], "item_id": it["item_id"]}
        try:
            ctx = _ctx(it)
            compare = lambda ans, ctx=ctx: matches(ctx, ans)  # noqa: E731
        except Exception as ex:  # noqa: BLE001  (a spec item the scorer does not score: compare answer keys)
            rows.append({**base, "part": "error", "error": f"{type(ex).__name__}: {ex}"[:200]})
            compare = lambda ans, it=it: key_matches(it, ans)  # noqa: E731
        for lbl in sorted(lbl for lbl, kinds in listed_kinds.items() if it["instance"]["kind"] in kinds):
            rec = it["predictions"].get(lbl)
            if rec is None:
                rows.append({**base, "part": "listed", "label": lbl, "nc": True})
                continue
            same, wrong = compare(rec["answer"])
            rows.append({**base, "part": "listed", "label": lbl, "member": rec["member"], "nc": False, "same": same,
                         "wrong": wrong, "answer": _short(rec["answer"])})
        t0 = time.time()
        try:
            recs = etr_records(it)
        except Exception as ex:  # noqa: BLE001
            rows.append({**base, "part": "error", "error": f"overlay {type(ex).__name__}: {ex}"[:200]})
            continue
        dt = time.time() - t0
        from reasoning_heuristics.identify.etr_overlay import specs_for

        wanted = {name for name, _, _ in specs_for(it)}
        for lbl, rec in recs.items():
            same, wrong = compare(rec["answer"])
            rows.append({**base, "part": "overlay", "label": lbl, "member": rec["member"], "nc": False, "same": same,
                         "wrong": wrong, "answer": _short(rec["answer"]), "seconds": round(dt, 2),
                         "peak_states": rec["trace_features"].get("peak_states")})
        for name in sorted(wanted - {lbl.rsplit(" (ETR overlay)", 1)[0] for lbl in recs}):
            rows.append({**base, "part": "overlay", "label": name + " (ETR overlay)", "nc": True})
    return rows


def _short(a: Any) -> Any:
    if isinstance(a, dict):
        return "assignment"
    return a


def variant_rows(path_str: str) -> list[dict[str, Any]]:
    """Part 3: ETR-CNF's variants on the file's SAT items where the overlay computes ETR-CNF."""
    from reasoning_heuristics.heuristics.base import run
    from reasoning_heuristics.heuristics.tasks import load_task
    from reasoning_heuristics.identify.etr_overlay import specs_for

    path = Path(path_str)
    rows = []
    variants = [("etr", "default"), ("etr", "1p"), ("filter", "default"), ("absorb", "default")]
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            it = json.loads(line)
            if not any(member == "ETR-CNF" for _, member, _ in specs_for(it)):  # the overlay's own rule
                continue
            task = load_task(it["instance"])
            sat = it["ground_truth"].get("satisfiable")
            unsat_members = sorted(lbl for lbl, r in it["predictions"].items() if r["member"] == "ALWAYS-UNSAT")
            for mode, proc in variants:
                p = run("sat", "ETR-CNF", task, {"mode": mode, "procedure": proc})
                ans = "n/c" if p.answer is None else ("UNSAT" if p.answer == "UNSAT" else "SAT")
                rows.append({"file": f"{path.parent.name}/{path.name}", "vertical": it["vertical"], "eval": it["eval_id"],
                             "variant": f"{mode}/{proc}", "truth": "SAT" if sat else "UNSAT" if sat is False else "?",
                             "answer": ans, "has_always_unsat": bool(unsat_members)})
    return rows


# --- summaries ------------------------------------------------------------------------------------------------------


def summarise(rows: list[dict[str, Any]], part: str) -> list[dict[str, Any]]:
    groups: dict[tuple, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in rows:
        if r.get("part") == part:
            groups[(r["tier"], r["vertical"], r["eval"], r["kind"] if part == "overlay" else "", r["label"])].append(r)
    out = []
    for (tier, v, e, kind, lbl), rs in sorted(groups.items(), key=lambda kv: (VORDER.index(kv[0][1]), int(kv[0][2][1:]), kv[0])):
        done = [r for r in rs if not r["nc"]]
        partners = collections.Counter(m for r in done for m in r["same"])
        n = len(done)
        nearest = partners.most_common(1)[0] if partners else (None, 0)
        out.append({
            "tier": tier, "vertical": v, "eval": e, "kind": kind, "label": lbl, "items": len(rs), "computed": n,
            "nc": len(rs) - n, "unique": sum(not r["same"] for r in done), "tie": sum(bool(r["same"]) for r in done),
            "wrong": sum(r["wrong"] is True for r in done), "wrong_unique": sum(r["wrong"] is True and not r["same"] for r in done),
            "nearest": nearest[0], "nearest_ties": nearest[1], "confounded": bool(n) and nearest[1] == n,
            "top_partners": partners.most_common(4),
        })
    return out


VORDER = ["A/H", "C", "B4/C4", "B1/G", "D/F", "E", "I"]


def fmt_table(summary: list[dict[str, Any]], title: str) -> list[str]:
    lines = [title, "", "| Tier | Eval | Kind | Label | Items | n/c | Unique | Tie | Wrong | Wrong & unique | Nearest member (ties) |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in summary:
        near = f"{s['nearest']} ({s['nearest_ties']}){' = on every item' if s['confounded'] else ''}" if s["nearest"] else "-"
        kind = s["kind"].replace("_task", "")
        lines.append(f"| {s['tier']} | {s['vertical']} {s['eval']} | {kind} | {s['label']} | {s['items']} | {s['nc']} | "
                     f"{s['unique']} | {s['tie']} | {s['wrong']} | {s['wrong_unique']} | {near} |")
    return lines + [""]


def cmd_items(args) -> int:
    files = sorted(str(p) for p in ITEMS.glob("*/*.jsonl.gz"))
    t0 = time.time()
    with ProcessPoolExecutor(args.workers) as ex:
        rows = [r for rs in ex.map(item_rows, files) for r in rs]
        vfiles = [f for f in files if "/smoke/" not in f]
        vrows = [r for rs in ex.map(variant_rows, vfiles) for r in rs]
    listed, overlay = summarise(rows, "listed"), summarise(rows, "overlay")
    errors = [r for r in rows if r.get("part") == "error"]
    var = collections.Counter((r["variant"], r["truth"], r["answer"]) for r in vrows)
    var_by_eval = collections.Counter((r["vertical"], r["eval"], r["variant"], r["truth"], r["answer"]) for r in vrows)
    lines = ["# ETR audit: committed items and the overlay", "",
             f"*Written by `python analysis/etr_audit.py items` ({len(files)} item files, {time.time() - t0:.0f} s). "
             "Definitions in the script's docstring. No API calls.*", ""]
    lines += fmt_table(listed, "## Part 1. ETR predictions listed on committed items")
    lines += fmt_table(overlay, "## Part 2. ETR members computed post hoc (identify/etr_overlay.py)")
    lines += ["## Part 3. ETR-CNF variants on SAT items (dev and pilot tiers)", "",
              "| Variant (mode/procedure) | Truth | Answers UNSAT | Answers SAT | n/c |", "|---|---|---|---|---|"]
    for variant in ("etr/default", "etr/1p", "filter/default", "absorb/default"):
        for truth in ("SAT", "UNSAT"):
            c = {a: var[(variant, truth, a)] for a in ("UNSAT", "SAT", "n/c")}
            lines.append(f"| {variant} | {truth} | {c['UNSAT']} | {c['SAT']} | {c['n/c']} |")
    lines += ["", "By eval (etr/default):", "", "| Eval | Truth SAT: UNSAT / SAT / n/c | Truth UNSAT: UNSAT / SAT / n/c |", "|---|---|---|"]
    evals = sorted({(r["vertical"], r["eval"]) for r in vrows}, key=lambda ve: (VORDER.index(ve[0]), int(ve[1][1:])))
    for v, e in evals:
        cells = []
        for truth in ("SAT", "UNSAT"):
            cells.append(" / ".join(str(var_by_eval[(v, e, "etr/default", truth, a)]) for a in ("UNSAT", "SAT", "n/c")))
        lines.append(f"| {v} {e} | {cells[0]} | {cells[1]} |")
    by_file = collections.Counter((r["file"], r["error"].split(":")[0]) for r in errors)
    lines += ["", f"Items the scorer does not score ({len(errors)}; compared on answer keys instead, by file and reason):"]
    lines += [f"- {f}: {n} ({why})" for (f, why), n in sorted(by_file.items())]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "etr_audit_items.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "etr_audit_items.json").write_text(json.dumps(
        {"listed": listed, "overlay": overlay, "variants": [list(k) + [v] for k, v in sorted(var_by_eval.items())],
         "errors": errors}, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print("\n".join(lines[:6]))
    print(f"wrote {OUT / 'etr_audit_items.txt'}")
    return 0


# --- part 4: model runs ---------------------------------------------------------------------------------------------


def _scored_records(run_dir: Path, items: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    scored = run_dir / "scored.jsonl.gz"
    if scored.exists():
        with gzip.open(scored, "rt", encoding="utf-8") as fh:
            recs = [json.loads(line) for line in fh if line.strip()]
        versions = ", ".join(f"{v} ({n})" for v, n in sorted(collections.Counter(r.get("scorer_version") for r in recs).items()))
        return recs, f"the run's scored.jsonl.gz, scorer {versions}"
    from reasoning_heuristics.evals.scoring import ResponseView, score_response

    out = []
    with gzip.open(run_dir / "raw.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            it = items.get(r["item_id"])
            if it is None or (r.get("content_hash") and r["content_hash"] != it["content_hash"]):
                continue
            resp = r.get("response")
            view = ResponseView.from_api(resp, max_tokens=(r.get("request") or {}).get("max_tokens"),
                                         error=None if resp is not None else (r.get("error") or "no response"))
            try:
                out.append(score_response(it, view))
            except Exception as ex:  # noqa: BLE001  (an item the current scorer cannot read)
                out.append({"item_id": r["item_id"], "category": f"scorer_error: {type(ex).__name__}"})
    from reasoning_heuristics.evals.scoring import SCORER_VERSION

    return out, f"raw.jsonl.gz scored here with {SCORER_VERSION}"


def cmd_runs(args) -> int:
    from reasoning_heuristics.identify.etr_overlay import etr_records

    runs = [Path(r) for r in args.runs]
    wanted: set[str] = set()
    for run_dir in runs:  # the items these runs answered
        src = run_dir / ("scored.jsonl.gz" if (run_dir / "scored.jsonl.gz").exists() else "raw.jsonl.gz")
        with gzip.open(src, "rt", encoding="utf-8") as fh:
            wanted |= {json.loads(line)["item_id"] for line in fh if line.strip()}
    items: dict[str, dict[str, Any]] = {}
    for p in sorted(ITEMS.glob("*/*.jsonl.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            for line in fh:
                it = json.loads(line)
                if it["item_id"] in wanted:
                    items[it["item_id"]] = it
    overlay = {iid: etr_records(it) for iid, it in items.items()}
    ctxs: dict[str, Any] = {}
    report = {}
    lines = [f"# ETR audit: model runs ({args.out})", "",
             f"*Written by `python analysis/etr_audit.py runs ... --out {args.out}`. Descriptive counts, one sample per item "
             "(smoke items: about 1-5 per cell). No API calls.*", ""]
    for run_dir in runs:
        recs, source = _scored_records(run_dir, items)
        table: dict[tuple, collections.Counter] = collections.defaultdict(collections.Counter)
        examples = []
        for rec in recs:
            it = items.get(rec["item_id"])
            if it is None:
                continue
            listed = {lbl: r for lbl, r in it["predictions"].items() if is_etr(r["member"])}
            extra = overlay[rec["item_id"]]
            if not listed and not extra:
                continue
            key = (it["vertical"], it["eval_id"], it["instance"]["kind"].replace("_task", ""))
            c = table[key]
            c["responses"] += 1
            if rec.get("category") != "ok":
                continue
            c["ok"] += 1
            ctx = ctxs.get(it["item_id"]) or ctxs.setdefault(it["item_id"], _ctx(it))
            from reasoning_heuristics.evals.scoring import outcome

            parsed = rec["parsed"]
            value, _, on_channel, _, in_sets = outcome(ctx, parsed)
            matched = set(on_channel + in_sets)
            etr_hit = sorted(lbl for lbl in matched if lbl in listed)
            for lbl, r in extra.items():  # overlay ETR members: the same channel test the scorer applies
                try:
                    if value is not None and ctx.channel.key(r["answer"]) == value:
                        etr_hit.append(lbl)
                except (KeyError, TypeError):
                    pass
            others = sorted(lbl for lbl in matched if lbl not in listed)
            correct = rec.get("correct")
            if correct is True:
                c["correct"] += 1
                c["correct_etr"] += bool(etr_hit)
            elif correct is False:
                c["wrong"] += 1
                c["wrong_etr"] += bool(etr_hit)
                c["wrong_etr_only"] += bool(etr_hit) and not others
                if etr_hit and len(examples) < 12:
                    examples.append({"item_id": rec["item_id"], "answer": _short(parsed), "etr": etr_hit, "others": others})
        report[run_dir.name] = {"source": source, "by_eval": {" ".join(k): dict(v) for k, v in sorted(table.items())},
                                "examples": examples}
        lines += [f"## {run_dir.name}", "", f"Source: {source}.", "",
                  "| Eval | Kind | Responses | ok | Correct (ETR's answer too) | Wrong | Wrong = an ETR answer | ... and no other member's |",
                  "|---|---|---|---|---|---|---|---|"]
        tot = collections.Counter()
        for k, v in sorted(table.items(), key=lambda kv: (VORDER.index(kv[0][0]), int(kv[0][1][1:]), kv[0][2])):
            tot.update(v)
            lines.append(f"| {k[0]} {k[1]} | {k[2]} | {v['responses']} | {v['ok']} | {v['correct']} ({v['correct_etr']}) | "
                         f"{v['wrong']} | {v['wrong_etr']} | {v['wrong_etr_only']} |")
        lines.append(f"| **All** | | {tot['responses']} | {tot['ok']} | {tot['correct']} ({tot['correct_etr']}) | {tot['wrong']} | "
                     f"{tot['wrong_etr']} | {tot['wrong_etr_only']} |")
        if examples:
            lines += ["", "Wrong answers equal to an ETR prediction (first 12): "
                      + "; ".join(f"`{e['item_id']}` ({', '.join(e['etr'])}; also {', '.join(e['others']) or 'no other member'})"
                                  for e in examples)]
        lines.append("")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{args.out}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / f"{args.out}.json").write_text(json.dumps(report, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("items")
    a.add_argument("--workers", type=int, default=3)
    b = sub.add_parser("runs")
    b.add_argument("runs", nargs="+")
    b.add_argument("--out", required=True, help="output name under analysis/out/ (etr_audit_smoke, etr_audit_pilot)")
    args = ap.parse_args(argv)
    return cmd_items(args) if args.cmd == "items" else cmd_runs(args)


if __name__ == "__main__":
    sys.exit(main())
