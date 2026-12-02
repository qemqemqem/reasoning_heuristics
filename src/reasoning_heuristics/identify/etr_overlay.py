"""The erotetic theory (ETR) on items that do not list it: an analysis-time overlay (2026-12-02).

Andrew (2026-12-02): "We should also add the erotetic theory to the list of heuristics. That's what my ICLR paper
found. It suggests that reasoners incorrectly drop alternatives as a heuristic. We should put this in the mix."
(Richardson, Kearns, Moss, Wang-Maścianica & Koralus, ICLR 2026, arXiv 2506.11128.)

The zoo's ETR members are registered and listed on the items of thirteen evals (`analysis/etr_audit.py` lists them).
This overlay computes ETR members, from an item's instance, on the items whose committed predictions lack them:

| Items | Labels | Member and params |
|---|---|---|
| A/H E5 entailment (every framing) | `B4 ETR`, `B4 ETR-1p`, `B4 ETR (textbook reading)` | ETR-default; ETR-1p; ETR-default with "either ... or" read as inclusive whatever the prompt says (ETR plus A3 textbook transfer) |
| A/H E7 entailment | `B4 ETR`, `B4 ETR-1p` | ETR-default, ETR-1p (open format: the yes/no procedure asked of each literal) |
| A/H E1, E2 entailment items without an ETR row (the generators skip items over 8 atoms) | `B4 ETR` | ETR-default |
| B1/G E1, E3, E5 entailment; B1/G E2 cells T2-b3 and T2-b4 (n/c on the items) | `ETR (PyETR)`, `ETR-1p (PyETR)` | ETR/TFU with procedure "default", "1p" |
| B1/G E2 cells where ETR/TFU is listed | `ETR-1p (PyETR)` | ETR/TFU, procedure "1p" |
| SAT items asking for an assignment or SAT/UNSAT (not D/F E6's violated-clause probes or the forced-prefix specs) | `ETR-CNF` | ETR-CNF (the basic step over the clauses; default procedure, PyETR's bookkeeping) |

Each label carries the suffix " (ETR overlay)", so it never collides with a committed label. Still not computed,
by rule as in the generators: B4/C4 E3's exclusive chains with m >= 12 and I E5's colouring logic (PyETR does not
finish: B4/C4 E3's docstring, I §0.2 fact 5), and ETR-CNF above its state cap (heuristics/etr.py).

Why an overlay. CI regenerates the committed items byte for byte, and A/H E5, C E1, C E2, C E5 and I E6 feed the
pre-registration of 2026-12-02 (PR #91), whose items must not change. So no item file changes: `etr_records(item)`
returns the overlay's predictions shaped like an item's `predictions` records, and
`UnitModel(..., extra_members=etr_preds)` adds them as extra columns at analysis time, as `identify/templates.py`
does for the template members. Without that argument nothing changes. Everything here reads items and never writes
them, so it runs on the frozen pre-registration set as on committed sets; the pre-registration names it as an
exploratory analysis on A/H E5 (ETR-default, ETR-1p and the textbook reading, reported beside A3 TT[exact]; H4
unchanged). Listing these members on future items needs only the generator specs; `analysis/etr_audit.py` reports
what each one would add.

Usage. In a fit (the unit names are `make_units`'s, e.g. "AH_E5/ENT"):

    from reasoning_heuristics.identify.etr_overlay import etr_preds
    from reasoning_heuristics.identify.likelihood import UnitModel
    from reasoning_heuristics.identify.noise import NoiseModel
    from reasoning_heuristics.identify.units import load_items, make_units

    units = make_units(load_items("data/items/prereg-2026-12-02/AH_E5-ENT_dev_s20261202.jsonl.gz"))
    um = UnitModel(units["AH_E5/ENT"], noise=NoiseModel.parse("KEQ-r"), extra_members=etr_preds)
    # um.extra_labels: ['B4 ETR (ETR overlay)', 'B4 ETR-1p (ETR overlay)', 'B4 ETR (textbook reading) (ETR overlay)']
    # with the template overlay too:
    #   extra_members=lambda item, space: {**template_preds(item, space), **etr_preds(item, space)}

Members that tie on every item of a unit are merged into one column, as for listed members (on the four A/H E5
smoke items, ETR-1p ties with exact). From the shell, the overlay's answers for any item files, as JSON lines
(item id, cell, and each label's member, params and answer), read-only:

    PYTHONPATH=src python -m reasoning_heuristics.identify.etr_overlay \
        data/items/prereg-2026-12-02/AH_E5-ENT_dev_s20261202.jsonl.gz --out analysis/out/etr_overlay_prereg_ah_e5.jsonl

On the 160 items of that file it takes about 50 s (PyETR, about 0.3 s per item and member).
"""

from __future__ import annotations

from typing import Any, Callable

from reasoning_heuristics.identify.members import Pred, item_preds
from reasoning_heuristics.identify.spaces import Space, channel_of

SUFFIX = " (ETR overlay)"


def _has_etr(item: dict[str, Any]) -> bool:
    return any(r["member"].startswith("ETR") for r in item["predictions"].values())


Spec = tuple[str, str, dict[str, Any]]  # (label without suffix, member, params)
AH_OPEN: list[Spec] = [("B4 ETR", "ETR-default", {"rendering": "R1"}), ("B4 ETR-1p", "ETR-1p", {"rendering": "R1"})]
B1_TFU: list[Spec] = [("ETR (PyETR)", "ETR/TFU", {"procedure": "default"}), ("ETR-1p (PyETR)", "ETR/TFU", {"procedure": "1p"})]


def specs_for(item: dict[str, Any]) -> list[Spec]:
    """The overlay members computed on this item (empty if none applies)."""
    v, e, kind = item["vertical"], item["eval_id"], item["instance"]["kind"]
    if kind == "entailment_task":
        if (v, e) == ("A/H", "E5"):
            return AH_OPEN + [("B4 ETR (textbook reading)", "ETR-default", {"rendering": "R1", "reading": "textbook"})]
        if (v, e) == ("A/H", "E7"):
            return list(AH_OPEN)
        if (v, e) in (("A/H", "E1"), ("A/H", "E2")) and not _has_etr(item):
            return AH_OPEN[:1]
        if (v, e) in (("B1/G", "E1"), ("B1/G", "E3"), ("B1/G", "E5")):
            return list(B1_TFU)
        if (v, e) == ("B1/G", "E2"):
            return list(B1_TFU) if not _has_etr(item) else B1_TFU[1:]
        return []
    if kind == "sat_task" and channel_of(item) in ("decision", "answer") and "target" not in item["instance"] \
            and _asks_assignment_or_verdict(item):
        return [("ETR-CNF", "ETR-CNF", {"procedure": "default", "mode": "etr"})]
    return []


def _asks_assignment_or_verdict(item: dict[str, Any]) -> bool:
    """A SAT question answered by an assignment or SAT/UNSAT (a core in D/F E5, E10 is fine: UNSAT is on its
    channel). Not D/F E6's violated-clause probes, nor the spec items answered from a forced or prefilled prefix
    (A/H E8, C E6, D/F E8, E E6), whose answer is read in another item's context."""
    fmt = item.get("answer_format", "")
    return not fmt.startswith("violated") and "forced" not in fmt


def label(name: str) -> str:
    return name + SUFFIX


def etr_records(item: dict[str, Any], specs: Callable[[dict[str, Any]], list[Spec]] = specs_for) -> dict[str, dict[str, Any]]:
    """The overlay's predictions on the item, shaped like the item's `predictions` records. A member that is not
    computed on the item (ETR-CNF above its cap) is left out."""
    from reasoning_heuristics.heuristics import b1_a  # noqa: F401  (registers ETR/TFU, which base does not load)
    from reasoning_heuristics.heuristics.base import get, run
    from reasoning_heuristics.heuristics.tasks import load_task

    out: dict[str, dict[str, Any]] = {}
    task = None
    for name, member, params in specs(item):
        task = task or load_task(item["instance"])
        m = get(task.domain, member)
        p = run(task.domain, member, task, params)
        if p.answer is None:
            continue
        out[label(name)] = {"member": member, "family": m.family, "params": {**params, "overlay": "etr"},
                            "answer": p.answer, "distribution": None, "trace_features": p.trace_features, "cot": m.cot}
    return out


def etr_preds(item: dict[str, Any], space: Space) -> dict[str, Pred]:
    """The overlay's predictions on the item as `Pred`s (the `extra_members` hook of `UnitModel`)."""
    recs = etr_records(item)
    if not recs:
        return {}
    preds = item_preds({**item, "predictions": recs}, space)
    bad = [lbl for lbl, p in preds.items() if p.kind != "det"]
    if bad:
        raise ValueError(f"{item['item_id']}: ETR overlay members {bad} are not one answer on the channel")
    return preds


def main(argv: list[str] | None = None) -> int:
    """Write the overlay's answers for the given item files as JSON lines (to --out, or stdout). Read-only."""
    import argparse
    import gzip
    import json
    import sys
    from pathlib import Path

    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("files", nargs="+", help="item files (.jsonl or .jsonl.gz)")
    ap.add_argument("--out", help="output .jsonl path (default: stdout)")
    args = ap.parse_args(argv)
    out = open(args.out, "w", encoding="utf-8") if args.out else sys.stdout
    try:
        for path in map(Path, args.files):
            opener = gzip.open if path.suffix == ".gz" else open
            with opener(path, "rt", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    item = json.loads(line)
                    recs = etr_records(item)
                    if recs:
                        out.write(json.dumps({"item_id": item["item_id"], "cell": item["cell"], "file": str(path),
                                              "overlay": {lbl: {k: r[k] for k in ("member", "params", "answer")}
                                                          for lbl, r in recs.items()}},
                                             sort_keys=True, ensure_ascii=False) + "\n")
    finally:
        if args.out:
            out.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
