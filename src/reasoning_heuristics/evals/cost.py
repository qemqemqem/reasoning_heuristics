"""Cost estimates before a run (`--dry-run`) and the hard cap during it (`--cap-usd`).

Estimate = Σ over items of (prompt tokens × prompt price + assumed output tokens × completion
price), where

- prompt tokens come from the repo's tokenizer proxy (`tokens.py`, regex-digit-split-v1) over the
  system instruction and the prompt, plus `TEMPLATE_TOKENS` for the chat template;
- output tokens (reasoning + answer) per item are the per-eval assumptions below, taken from the
  vertical docs' dev-batch tables (SCOPE §2-3 are built from the same figures). Replace them with
  measured medians once a run exists (`report.py` prints them per eval);
- prices are the pinned endpoint's prices when the model has been probed, else SCOPE §1 list prices.

The cap: every request reserves its worst case (prompt bytes as a token upper bound, plus the
full `max_tokens` of output, times a safety factor) before it is sent, and settles to the
API-reported `usage.cost` when it returns. A request whose reservation would take the running
total past the cap is not sent, so the API-reported spend cannot pass the cap unless a provider
charges more than the configured price, which stops the run as an error.
"""

from __future__ import annotations

import gzip
import json
import statistics
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reasoning_heuristics import tokens
from reasoning_heuristics.evals.models import Condition, Pricing

TEMPLATE_TOKENS = 12

# (vertical, eval, kind) -> (thinking output tokens, direct output tokens) per item
OUTPUT_TOKENS: dict[tuple[str, str, str], tuple[int, int]] = {
    # docs/verticals/A_H_baselines.md §7, dev-batch rows (BE); direct: our assumption (JSON answer size)
    ("A/H", "E1", "SAT"): (18000, 60), ("A/H", "E1", "COL"): (14000, 150), ("A/H", "E1", "ENT"): (7000, 10),
    ("A/H", "E2", "SAT"): (16000, 60), ("A/H", "E2", "COL"): (12000, 150), ("A/H", "E2", "ENT"): (7000, 10),
    ("A/H", "E5", "SAT"): (10000, 60), ("A/H", "E5", "COL"): (7000, 150), ("A/H", "E5", "ENT"): (7000, 40),
    ("A/H", "E5", "KNAP"): (6000, 30),
    # A/H E3, E4, E9 (§7 rows; E4's one ENT key averages MC 8,000 and premise-order YN 6,000 over the study's
    # 1,600 : 900 items); direct sizes as for E1 / E2
    ("A/H", "E3", "SAT"): (15000, 60), ("A/H", "E3", "COL"): (12000, 150), ("A/H", "E4", "ENT"): (7300, 10),
    ("A/H", "E9", "SAT"): (15000, 60),
    # A/H E10 is not in §7: our assumption, below E5's rows (famous instances are small: n <= 14, <= 5 items)
    ("A/H", "E10", "COL"): (6000, 120), ("A/H", "E10", "KNAP"): (4000, 30),
    ("A/H", "E6", "ENT"): (7000, 10), ("A/H", "E6", "SAT"): (12000, 60),
    # E7: the renderings' rows (the echo items' 11,000 is not separated: kinds are per domain)
    ("A/H", "E7", "SAT"): (16000, 60), ("A/H", "E7", "COL"): (12000, 150), ("A/H", "E7", "ENT"): (8000, 40),
    # docs/verticals/C_constructive.md cost table (BE; ND = no thinking)
    ("C", "E1", "COL"): (7000, 100), ("C", "E1", "SAT"): (10000, 100),
    ("C", "E2", "COL"): (7000, 100), ("C", "E2", "SAT"): (11000, 100), ("C", "E2", "KNAP"): (6000, 70),
    ("C", "E3", "COL-U"): (14000, 450), ("C", "E3", "COL-I"): (6000, 8),
    ("C", "E4", "SAT"): (18000, 160), ("C", "E4", "COL"): (16000, 250),
    ("C", "E5", "COL"): (10000, 150), ("C", "E5", "SAT"): (18000, 160), ("C", "E5", "STATE"): (7000, 100),
    ("C", "E5", "ENT"): (3000, 5),
    # C E7 (solver-order answer lines) is not in the doc's cost table: C E1's colouring row, the same graphs and prompt form
    ("C", "E7", "COL"): (7000, 100),
    # docs/verticals/B4_C4_restrict_online.md cost table (BE; direct)
    ("B4/C4", "E1", "ENT"): (1800, 15), ("B4/C4", "E2", "ENT"): (1400, 10),
    ("B4/C4", "E3", "ENT"): (3500, 10), ("B4/C4", "E4", "ENT"): (1500, 10), ("B4/C4", "E5", "ENT"): (1600, 10),
    ("B4/C4", "E6", "COL"): (9000, 120), ("B4/C4", "E6", "SAT"): (9000, 120),
    # docs/verticals/B1_G_relax_decompose.md §6 (BE-32k; DIRECT ≈ 15)
    ("B1/G", "E1", "ENT"): (6000, 15), ("B1/G", "E2", "ENT"): (4500, 15), ("B1/G", "E3", "ENT"): (5000, 15),
    # docs/verticals/B1_G_relax_decompose.md §6 cost table (BE-32k); direct: our assumption (answer size). E5's
    # entailment arm answers in E1-E3's three-way format (TRUE / FALSE / UNDETERMINED, since #86), so its direct size is theirs
    ("B1/G", "E4", "COL"): (16000, 150), ("B1/G", "E4", "SAT"): (16000, 100),
    ("B1/G", "E5", "COL"): (8000, 150), ("B1/G", "E5", "SAT"): (8000, 100), ("B1/G", "E5", "ENT"): (8000, 15),
    ("B1/G", "E6", "KNAP"): (12000, 40),
    # docs/verticals/D_F_search.md §5 (BE; direct 60 as the doc gives for E1, assumed for E2 and E3)
    ("D/F", "E1", "SAT"): (16000, 60), ("D/F", "E2", "SAT"): (14000, 60), ("D/F", "E3", "SAT"): (12000, 60),
    # docs/verticals/D_F_search.md §5 compute table (BE; direct: our assumption, JSON answer size)
    ("D/F", "E4", "SAT"): (9000, 60), ("D/F", "E5", "SAT"): (17000, 120),
    ("D/F", "E6", "SAT"): (1500, 20), ("D/F", "E6", "COL"): (12200, 400),
    # docs/verticals/D_F_search.md §5 (BE; direct assumed from the JSON answer size). E8's BASE items share E7's SAT
    # assumption; its prefilled items are not runnable by run.py (forced: 80 tokens, resumed: 10k, per §5)
    ("D/F", "E7", "SAT"): (10000, 80), ("D/F", "E7", "COL"): (7000, 100), ("D/F", "E7", "TSP"): (9000, 60),
    ("D/F", "E8", "SAT"): (10000, 80),
    # D/F E9, docs/verticals/D_F_search.md §5's E9 rows (our assumption, nothing measured): C E2's knapsack 6,000 at
    # n = 10, scaled for E9's 16-20 items with near-proportional values; below B1/G E6's 12,000. Direct as C E2's
    ("D/F", "E9", "KNAP"): (10000, 70),
    # D/F E10 and E11 are not in §5: our assumption. E10 as E5 (the same core answers); E11 as A/H E1's colouring
    # decision (triples, rooms story) and SAT decision (pigeonhole CNF)
    ("D/F", "E10", "SAT"): (17000, 120), ("D/F", "E11", "COL"): (14000, 150), ("D/F", "E11", "SAT"): (16000, 60),
    # docs/verticals/E_message_passing.md §5 (think-hi priors; direct: a one-word or one-key JSON answer). E1 blends
    # E1-S (6,000) and E1-C (22,000) by their dev-batch item counts; E3 thinking runs use the think-8k figure.
    ("E", "E1", "SAT"): (10000, 4), ("E", "E2", "SAT"): (22000, 4),
    ("E", "E3", "COL"): (2500, 8), ("E", "E3", "SAT"): (2500, 8),
    # docs/verticals/E_message_passing.md §5 dev-batch rows (think-hi; E4's direct 180 is the doc's). E5 and E6 items
    # ask for a whole assignment, so their direct size is assumed from the answer (the doc's 3 is a one-token query)
    ("E", "E4", "SAT"): (21000, 180), ("E", "E5", "SAT"): (8000, 150), ("E", "E6", "SAT"): (8000, 150),
    # docs/verticals/I_cross_formalism.md §5 (BE; per eval, averaged over its encodings: E1 G/S 5,000 and C/L 12,000;
    # E2 6,000 / 10,000 / 12,000; E3 10,000-12,000); direct: our assumption (12 answer lines or 12 true variables)
    ("I", "E1", "COL"): (8500, 100), ("I", "E2", "COL"): (9300, 100), ("I", "E3", "COL"): (11000, 100),
    # docs/verticals/I_cross_formalism.md §5 (BE), averaged over each eval's encodings, which are all colouring tasks
    # (E4: G/S 8k, C/L 15k; E5: G/S 5k, C/L 10k; E6: C-XORD, L-XORD, L-XORD-OUT 12k). Direct: the answer's size
    ("I", "E4", "COL"): (11500, 100), ("I", "E5", "COL"): (7500, 5), ("I", "E6", "COL"): (12000, 100),
    # docs/verticals/I_cross_formalism.md cost table (BE; E7 is 8,000 on C and L-SW and 12,000 on G-GROUP, averaged
    # over the three encodings); direct: our assumption from the answer's size
    ("I", "E7", "SAT"): (9300, 80), ("I", "E8", "ENT"): (1500, 10),
}
SOURCES = {
    "A/H": "docs/verticals/A_H_baselines.md §7 (dev-batch rows, BE); direct sizes assumed from the JSON answer",
    "C": "docs/verticals/C_constructive.md cost table (BE and ND)",
    "B4/C4": "docs/verticals/B4_C4_restrict_online.md cost table (BE and direct)",
    "B1/G": "docs/verticals/B1_G_relax_decompose.md §6 (BE-32k and DIRECT; E4-E6 direct sizes assumed from the answer)",
    "D/F": "docs/verticals/D_F_search.md §5 compute budget (BE; E6 probes at CoT-2k; E9 assumed from C E2's knapsack row); "
           "direct assumed from E1's row and the answer size",
    "E": "docs/verticals/E_message_passing.md §5 compute budget (think-hi priors and dev-batch rows; E1 blends E1-S and "
         "E1-C); direct assumed from the answer size where the item asks for a whole assignment",
    "I": "docs/verticals/I_cross_formalism.md §5 cost table (BE, averaged over each eval's encodings); direct sizes "
         "assumed from the answer",
}


def kind_of(item: dict[str, Any]) -> str:
    d = item["domain"].lower()
    if item["vertical"] == "C" and item["eval_id"] == "E3":
        return "COL-I" if "only the colour number" in item["answer_format"] else "COL-U"
    if "partial" in d:
        return "STATE"
    if "entail" in d or d == "ent":
        return "ENT"
    if "sat" in d:
        return "SAT"
    if "col" in d:
        return "COL"
    if "knap" in d:
        return "KNAP"
    if "tsp" in d:
        return "TSP"
    raise KeyError(f"{item['item_id']}: no output-token assumption for domain {item['domain']!r}")


# An eval that no run has measured yet borrows a sibling's measured tokens when a dry run is priced from a run
# (--tokens-from): C E7 poses C E1's colouring task (the same graphs, prompt form and answer size) with other answer
# orders. Without the sibling in that run, the assumption above applies.
MEASURED_PROXY: dict[tuple[str, str, str], tuple[str, str, str]] = {("C", "E7", "COL"): ("C", "E1", "COL")}


def assumed_output_tokens(item: dict[str, Any], cond: Condition, measured: dict[tuple[str, str, str], float] | None = None) -> int:
    key = (item["vertical"], item["eval_id"], kind_of(item))
    if measured:
        for k in (key, MEASURED_PROXY.get(key)):
            if k in measured:
                return min(round(measured[k]), cond.max_tokens)
    think, direct = OUTPUT_TOKENS[key]
    return min(direct if cond.name == "direct" else think, cond.max_tokens)


def measured_output_tokens(scored_path: str | Path) -> dict[tuple[str, str, str], float]:
    """Mean API-reported completion tokens per (vertical, eval, kind) in a run's scored records
    (truncated responses count at the cap), to replace the assumptions once a run exists."""
    sums: dict[tuple[str, str, str], list[int]] = {}
    with gzip.open(scored_path, "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["category"] == "api_error" or r.get("completion_tokens") is None:
                continue
            key = (r["vertical"], r["eval_id"], kind_of({"vertical": r["vertical"], "eval_id": r["eval_id"],
                                                         "domain": r["item_domain"], "answer_format": r["answer_format"],
                                                         "item_id": r["item_id"]}))
            sums.setdefault(key, []).append(r["completion_tokens"])
    return {k: sum(v) / len(v) for k, v in sums.items()}


def prompt_tokens_proxy(item: dict[str, Any], cond: Condition) -> int:
    return tokens.count(item["prompt"] + cond.prompt_suffix) + tokens.count(cond.system_prompt or "") + TEMPLATE_TOKENS


@dataclass
class EvalEstimate:
    vertical: str
    eval_id: str
    items: int
    prompt_tokens: int
    output_tokens: int
    cost_usd: float
    worst_case_usd: float

    def to_json(self) -> dict[str, Any]:
        return self.__dict__ | {"cost_usd": round(self.cost_usd, 4), "worst_case_usd": round(self.worst_case_usd, 4)}


def estimate(items: list[dict[str, Any]], cond: Condition, price: Pricing, samples: int = 1,
             measured: dict[tuple[str, str, str], float] | None = None, measured_source: str | None = None) -> dict[str, Any]:
    by: dict[tuple[str, str], EvalEstimate] = {}
    for it in items:
        key = (it["vertical"], it["eval_id"])
        row = by.setdefault(key, EvalEstimate(it["vertical"], it["eval_id"], 0, 0, 0, 0.0, 0.0))
        p, o = prompt_tokens_proxy(it, cond) * samples, assumed_output_tokens(it, cond, measured) * samples
        row.items += samples
        row.prompt_tokens += p
        row.output_tokens += o
        row.cost_usd += price.cost(p, o)
        row.worst_case_usd += price.cost(p, cond.max_tokens * samples)
    rows = [by[k] for k in sorted(by)]
    return {
        "condition": cond.to_json(), "price": price.__dict__, "samples_per_item": samples,
        "per_eval": [r.to_json() for r in rows],
        "items": sum(r.items for r in rows),
        "prompt_tokens": sum(r.prompt_tokens for r in rows),
        "output_tokens": sum(r.output_tokens for r in rows),
        "cost_usd": round(sum(r.cost_usd for r in rows), 4),
        "worst_case_usd": round(sum(r.worst_case_usd for r in rows), 4),
        "assumptions": {"prompt_tokens": f"tokens.py proxy ({tokens.PROXY_NAME}) + {TEMPLATE_TOKENS} template tokens",
                        "output_tokens": (f"measured means per eval and kind from {measured_source} (vertical-doc "
                                          f"assumptions where it has none; {_proxy_note(items, measured)})")
                        if measured else SOURCES,
                        "price": price.source},
    }


def _proxy_note(items: list[dict[str, Any]], measured: dict[tuple[str, str, str], float]) -> str:
    keys = sorted({(it["vertical"], it["eval_id"], kind_of(it)) for it in items})
    used = [(k, MEASURED_PROXY[k]) for k in keys if k not in measured and MEASURED_PROXY.get(k) in measured]
    return "; ".join(f"{' '.join(k)} borrows {' '.join(p)}'s" for k, p in used) or "no borrowed measurements"


def format_estimate(est: dict[str, Any], title: str) -> str:
    out_label = "measured" if str(est["assumptions"]["output_tokens"]).startswith("measured") else "assumed"
    lines = [f"## {title}", "",
             f"Condition {est['condition']['label']}, max_tokens {est['condition']['max_tokens']}; "
             f"price ${est['price']['prompt']}/M prompt, ${est['price']['completion']}/M completion ({est['price']['source']}).", "",
             f"| Vertical | Eval | Items | Prompt tokens (proxy) | Output tokens ({out_label}) | Estimate (USD) | Worst case, all at max_tokens (USD) |",
             "|---|---|---|---|---|---|---|"]
    for r in est["per_eval"]:
        lines.append(f"| {r['vertical']} | {r['eval_id']} | {r['items']} | {r['prompt_tokens']:,} | {r['output_tokens']:,} | "
                     f"{r['cost_usd']:.3f} | {r['worst_case_usd']:.3f} |")
    lines.append(f"| **Total** | | **{est['items']}** | **{est['prompt_tokens']:,}** | **{est['output_tokens']:,}** | "
                 f"**{est['cost_usd']:.2f}** | **{est['worst_case_usd']:.2f}** |")
    if " borrows " in str(est["assumptions"]["output_tokens"]):
        lines += ["", "Output tokens: " + str(est["assumptions"]["output_tokens"]) + "."]
    return "\n".join(lines)


class CapReached(RuntimeError):
    pass


class PriceMismatch(RuntimeError):
    """A call cost more than its reserved worst case: the configured prices are wrong. Stop."""


class CostGuard:
    """Thread-safe running total of API-reported cost with worst-case reservations."""

    def __init__(self, cap_usd: float, price: Pricing, max_tokens: int, safety: float = 1.25):
        if cap_usd <= 0:
            raise CapReached(f"cap ${cap_usd:.4f} leaves nothing to spend")
        self.cap = cap_usd
        self.price = price
        self.max_tokens = max_tokens
        self.safety = safety
        self.spent = 0.0
        self.reserved = 0.0
        self.calls = 0
        self.refused = 0
        self.estimated_costs = 0  # calls whose usage carried no cost (settled at the configured price)
        self.failed_attempt_cost = 0.0  # API-reported cost of attempts that failed (e.g. an error body after generation)
        self.failed_attempts_charged = 0
        self._lock = threading.Lock()

    def worst_case(self, body_text: str) -> float:
        upper_prompt_tokens = len(body_text.encode("utf-8")) + 64  # a token is at least one byte
        return self.safety * self.price.cost(upper_prompt_tokens, self.max_tokens)

    def reserve(self, amount: float) -> bool:
        with self._lock:
            if self.spent + self.reserved + amount > self.cap:
                self.refused += 1
                return False
            self.reserved += amount
            return True

    def settle(self, reserved: float, usage: dict[str, Any] | None) -> float:
        """Release a reservation and book the call's API-reported cost. Returns the cost booked."""
        usage = usage or {}
        cost = usage.get("cost")
        with self._lock:
            self.reserved -= reserved
            if cost is None:
                self.estimated_costs += 1
                cost = self.price.cost(usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0)
            self.spent += float(cost)
            self.calls += 1
        if float(cost) > reserved + 1e-9:
            raise PriceMismatch(f"a call cost ${float(cost):.6f}, more than its reserved worst case ${reserved:.6f}; "
                                f"check the configured price {self.price}")
        return float(cost)

    def release(self, reserved: float) -> None:
        with self._lock:
            self.reserved -= reserved

    def book_failed_attempt(self, cost: float) -> bool:
        """Book the API-reported cost of a failed attempt; return whether the call may retry.

        The call still holds its reservation, which covers its next attempt, so a retry is allowed
        only while spend (now including this attempt) plus every reservation stays within the cap."""
        with self._lock:
            if cost:
                self.spent += float(cost)
                self.failed_attempt_cost += float(cost)
                self.failed_attempts_charged += 1
            return self.spent + self.reserved <= self.cap

    def to_json(self) -> dict[str, Any]:
        return {"cap_usd": self.cap, "spent_usd": round(self.spent, 6), "calls": self.calls,
                "refused_reservations": self.refused, "calls_without_reported_cost": self.estimated_costs,
                "failed_attempt_cost_usd": round(self.failed_attempt_cost, 6),
                "failed_attempts_charged": self.failed_attempts_charged,
                "safety_factor": self.safety, "price": self.price.__dict__}


def token_stats(values: list[int]) -> dict[str, Any]:
    vals = [v for v in values if v is not None]
    if not vals:
        return {"n": 0, "median": None, "mean": None, "max": None}
    return {"n": len(vals), "median": statistics.median(vals), "mean": round(statistics.fmean(vals), 1), "max": max(vals)}
