"""The tables of docs/TEMPLATES.md: the 24 gated fits under KEQ-r without and with the exploratory template
members (identify/templates.py).

    python analysis/templates_report.py               # print the tables
    python analysis/templates_report.py --write-doc   # splice them into docs/TEMPLATES.md
    python analysis/templates_report.py --check       # do the doc's tables match the results?

Without templates: the committed KEQ-r fits, analysis/out/noise_model/fits_KEQ-r.json (knapsack and A/H E5
SAT) and, where KEQ-r's reach is 6 and it equals KEQ (colouring, C E5 SAT), fits_KEQ.json, as
docs/NOISE_MODEL.md reads them; their recurrence from recurrence_KEQ-r.json and recurrence_M0_KEQ.json.
With templates: analysis/out/templates/fits_KEQ-r.json and recurrence_KEQ-r.json, from
`bash analysis/noise_model_run.sh templates:KEQ-r templates-recurrence:KEQ-r` (the box).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
NM = REPO / "analysis" / "out" / "noise_model"
TM = REPO / "analysis" / "out" / "templates"
DOC = REPO / "docs" / "TEMPLATES.md"
sys.path.insert(0, str(REPO / "analysis"))
from noise_model_tables import SHORT, UNITS, md, run_label  # noqa: E402

Q = "unexplained (q)"
SUFFIX = " (A1 template)"
COND_ORDER = ("direct", "thinking", "low effort")


def short(label: str) -> str:
    return label.replace(SUFFIX, "")


def load() -> dict[str, Any]:
    before = json.loads((NM / "fits_KEQ.json").read_text())["fits"]
    for u, runs in json.loads((NM / "fits_KEQ-r.json").read_text())["fits"].items():
        before[u].update(runs)
    after_doc = json.loads((TM / "fits_KEQ-r.json").read_text())
    assert after_doc["templates"] and after_doc["noise"] == "KEQ-r", "analysis/out/templates/fits_KEQ-r.json is not KEQ-r + templates"
    rec_before: dict[str, Any] = {}
    for f, cand in (("recurrence_M0_KEQ.json", "KEQ"), ("recurrence_KEQ-r.json", "KEQ-r")):
        doc = json.loads((NM / f).read_text())
        for u, runs in doc["predicted"][cand].items():
            if cand == "KEQ-r" or u not in ("C_E2/knapsack", "AH_E5/SAT"):  # KEQ-r's own where its reach is below 6
                rec_before.setdefault(u, {}).update(runs)
    rec_after = json.loads((TM / "recurrence_KEQ-r.json").read_text())
    return {"before": before, "after": after_doc["fits"], "rec_before": rec_before,
            "rec_after": rec_after["predicted"]["KEQ-r"], "observed": rec_after["observed"],
            "settings": after_doc["settings"], "pairs": rec_after["pairs"]}


def rows(data: dict[str, Any]) -> list[tuple[str, str]]:
    """(unit, run) of every fit, direct condition first, then thinking, then low effort."""
    out = [(u, r) for u in UNITS for r in sorted(data["after"][u])]
    return sorted(out, key=lambda t: (COND_ORDER.index(run_label(t[1]).split(" ", 1)[1]), UNITS.index(t[0]), t[1]))


def w(rep: dict[str, Any], lab: str) -> tuple[float, float, float] | None:
    v = rep["fit"]["weights"].get(lab)
    return None if v is None or not isinstance(v["pi"], (int, float)) else (v["pi"], v["lo"], v["hi"])


def fw(x: tuple[float, float, float] | None) -> str:
    return "–" if x is None else f"{x[0]:.2f} [{x[1]:.2f}, {x[2]:.2f}]"


def labels_of(rep: dict[str, Any]) -> list[str]:
    return rep["templates"]["labels"]


def moved(b: dict[str, Any], a: dict[str, Any], tol: float = 0.05) -> str:
    """The zoo's weights (q excluded) that move by at least `tol`, before → after."""
    out = []
    for lab, v in b["fit"]["weights"].items():
        if lab == Q or not isinstance(v["pi"], (int, float)):
            continue
        x = w(a, lab)
        if x is not None and abs(x[0] - v["pi"]) >= tol:
            out.append(f"{lab} {v['pi']:.2f} → {x[0]:.2f}")
    return "; ".join(out) or "none"


def checks(rep: dict[str, Any]) -> str:
    f = rep["ppc"]["fails"]
    return ", ".join(f) if f else "pass"


def eps(rep: dict[str, Any]) -> str:
    return f"{rep['fit']['eps']:.2f}" + (" (cap)" if rep["fit"]["eps_at_cap"] else "")


def table_matches(data: dict[str, Any]) -> str:
    out = []
    for u, r in rows(data):
        a = data["after"][u][r]
        eq = a["templates"]["answers_equal"]
        out.append([SHORT[u], run_label(r), a["fit"]["n_rows"], " · ".join(f"{short(k)} {v}" for k, v in eq.items())])
    return md(["Unit", "Run", "Answers fitted", "Answers equal to each template's"], out)


def table_direct(data: dict[str, Any]) -> str:
    out = []
    for u, r in rows(data):
        if not r.endswith("-direct"):
            continue
        b, a = data["before"][u][r], data["after"][u][r]
        tw = "<br>".join(f"{short(lab)} {fw(w(a, lab))}" for lab in labels_of(a))
        dl = a["fit"]["loglik"] - b["fit"]["loglik"]
        dp = a["fit"]["n_params"] - b["fit"]["n_params"]
        out.append([SHORT[u], run_label(r), tw, f"{fw(w(b, Q))} → {fw(w(a, Q))}", f"{eps(b)} → {eps(a)}",
                    moved(b, a), f"{checks(b)} → {checks(a)}", f"{dl:+.0f} ({dp:+d})"])
    return md(["Unit", "Run", "Template weights [95%]", "π₀ (q): KEQ-r → + templates", "ε", "Zoo weights moving ≥ 0.05",
               "Predictive checks failed", "Δ log L (Δ params)"], out)


def table_others(data: dict[str, Any]) -> str:
    out = []
    for u, r in rows(data):
        if r.endswith("-direct"):
            continue
        b, a = data["before"][u][r], data["after"][u][r]
        ws = [(w(a, lab), lab) for lab in labels_of(a)]
        top = max(ws, key=lambda t: t[0][0] if t[0] else -1)
        tot = sum(x[0] for x, _ in ws if x)
        dl = a["fit"]["loglik"] - b["fit"]["loglik"]
        out.append([SHORT[u], run_label(r), f"{short(top[1])} {fw(top[0])}", f"{tot:.2f}",
                    f"{w(b, Q)[0]:.2f} → {w(a, Q)[0]:.2f}", moved(b, a, 0.02), f"{checks(b)} → {checks(a)}", f"{dl:+.0f}"])
    return md(["Unit", "Run", "Largest template weight [95%]", "All templates", "π₀", "Zoo weights moving ≥ 0.02",
               "Predictive checks failed", "Δ log L"], out)


def table_recurrence(data: dict[str, Any]) -> str:
    """Per fit with repeats: items whose two answers are the same wrong answer matching no zoo member, observed
    and expected (the sum over items of the fitted model's probability) without and with templates; of the
    observed, those that are a template's answer, by template, with the template fit's expectation."""
    out = []
    for u, r in rows(data):
        ob = data["observed"].get(u, {}).get(r)
        if ob is None:
            continue
        items = list(ob)
        rb, ra = data["rec_before"][u][r], data["rec_after"][u][r]
        ib = {iid: j for j, iid in enumerate(rb["items"])}
        ia = {iid: j for j, iid in enumerate(ra["items"])}
        unm = [iid for iid in items if ob[iid]["same_wrong"] and ob[iid]["class"] == "unmatched"]
        e_b = sum(rb["p_same_wrong"]["unmatched"][ib[i]] for i in items)
        e_a = sum(ra["p_same_wrong"]["unmatched"][ia[i]] for i in items)
        tmpl = ra.get("p_same_wrong_template", {})
        by = []
        k_any = 0
        for lab, p in tmpl.items():
            k = sum(1 for i in unm if lab in ob[i]["templates"])
            by.append(f"{short(lab)} {k} / {sum(p[ia[i]] for i in items):.1f}")
        k_any = sum(1 for i in unm if ob[i]["templates"])
        e_any = sum(sum(p[ia[i]] for i in items) for p in tmpl.values())
        mem = sum(1 for i in items if ob[i]["same_wrong"] and ob[i]["class"] == "member")
        out.append([SHORT[u], run_label(r), len(items), f"{len(unm)} / {e_b:.1f} / {e_a:.1f}", f"{k_any} / {e_any:.1f}",
                    "<br>".join(by),
                    f"{mem} / {sum(rb['p_same_wrong']['member'][ib[i]] for i in items):.1f} / "
                    f"{sum(ra['p_same_wrong']['member'][ia[i]] for i in items):.1f}"])
    return md(["Unit", "Run", "Items answered twice", "Unmatched repeats: observed / KEQ-r / + templates",
               "… a template's answer: observed / + templates", "By template: observed / expected",
               "Member's answer repeats: observed / KEQ-r / + templates"], out)


def settings_line(data: dict[str, Any]) -> str:
    st = data["settings"]
    refit = f"refitted with {st['recovery_boot']} draws each" if st["recovery_boot"] else "not refitted"
    return (f"With templates: {st['n_boot']} cluster-bootstrap draws per fit, {st['recovery_reps']} fake data sets per fit "
            f"for the predictive checks ({refit}), {data['pairs']} simulated pairs per item for the recurrence check. "
            "Without templates (the committed KEQ-r fits): 2000 draws, 100 fake data sets refitted with 200 draws each, "
            "400 pairs.")


def tables(data: dict[str, Any]) -> dict[str, str]:
    return {"settings": settings_line(data), "matches": table_matches(data), "direct": table_direct(data), "others": table_others(data),
            "recurrence": table_recurrence(data)}


def splice(doc: str, tabs: dict[str, str]) -> str:
    def sub(m: "re.Match[str]") -> str:
        name = m.group(1)
        if name not in tabs:
            raise KeyError(f"no table {name!r} for the doc")
        return f"<!-- BEGIN tm:{name} -->\n{tabs[name]}\n<!-- END tm:{name} -->"

    return re.sub(r"<!-- BEGIN tm:([\w-]+) -->.*?<!-- END tm:\1 -->", sub, doc, flags=re.S)


def main(argv: list[str]) -> int:
    tabs = tables(load())
    if "--write-doc" in argv or "--check" in argv:
        doc = DOC.read_text()
        new = splice(doc, tabs)
        if "--check" in argv:
            if new != doc:
                print("docs/TEMPLATES.md's tables differ from the results; rerun with --write-doc", file=sys.stderr)
                return 1
            print("TEMPLATES.md tables up to date")
            return 0
        DOC.write_text(new)
        print(f"wrote the tables of {DOC}")
        return 0
    for name, t in tabs.items():
        print(f"## {name}\n\n{t}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
