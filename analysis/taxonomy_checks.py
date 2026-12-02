"""Exploratory checks for docs/HEURISTIC_TAXONOMY.md §5: candidate members the zoo lacks, computed on
committed items and scored runs. No API calls, no fits; nothing here is pre-registered.

    python analysis/taxonomy_checks.py            # print the tables (also in analysis/out/taxonomy_checks.txt)

1. Knapsack (C E2, pc20, 300 packing items, n = 10):
   - SWAP-LS: start from RATIO-SKIP; repeatedly apply the best improving move (add an item that fits, or swap
     one packed item for one unpacked item of higher value that fits); stop at a local optimum.
   - BB: depth-first branch and bound in value/weight order, include-branch first, pruning by the LP
     (Dantzig) bound. Its first leaf is RATIO-SKIP; its last incumbent is an optimum. "Intermediate
     incumbents" are the improving leaves strictly in between.
   - Unmatched answers (no coded member gives them) are compared with SWAP-LS, the BB intermediates, and the
     second-best maximal packing (a chance comparison: near-optimal answers can match BB by accident).
2. Colouring (C E2, pc20, 300 fewest-colour items): SL (first fit in smallest-last order) and RLF (recursive
   largest first) against the coded members, and against unmatched answers.
3. Colouring decisions (A/H E1 + E2, dev, k = 3): do uncolourable graphs contain a 4-clique, and do models'
   verdicts on uncolourable graphs differ with and without one?
"""

from __future__ import annotations

import collections
import gzip
import json
import sys
from pathlib import Path

import networkx as nx

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
from reasoning_heuristics.heuristics.answers import colouring_key  # noqa: E402

RUNS = REPO / "data" / "runs"


def load(path: Path, kind: str) -> dict[str, dict]:
    out = {}
    for line in gzip.open(path, "rt"):
        it = json.loads(line)
        if it["instance"]["kind"] == kind:
            out[it["item_id"]] = it
    return out


def scored(pattern: str):
    for run in sorted(RUNS.glob(pattern)):
        f = run / "scored.jsonl.gz"
        if f.exists():
            yield run.name, [json.loads(line) for line in gzip.open(f, "rt")]


def as_list(x):
    if isinstance(x, str):
        return json.loads(x.replace("'", '"')) if x.startswith("[") else []
    return x or []


# --- 1. knapsack ------------------------------------------------------------------------------------


def kkey(names, S) -> str:
    return ",".join(sorted(names[i] for i in S))


def ratio_order(V, W):
    return sorted(range(len(V)), key=lambda i: (-V[i] / W[i], i))


def ratio_skip(V, W, C) -> set[int]:
    S, w = set(), 0
    for i in ratio_order(V, W):
        if w + W[i] <= C:
            S.add(i)
            w += W[i]
    return S


def swap_ls(V, W, C, start: set[int]) -> set[int]:
    S = set(start)
    while True:
        w = sum(W[i] for i in S)
        moves = [(V[j], -j, frozenset(), j) for j in range(len(V)) if j not in S and w + W[j] <= C]
        moves += [(V[j] - V[i], -j, frozenset([i]), j) for i in sorted(S) for j in range(len(V))
                  if j not in S and V[j] > V[i] and w - W[i] + W[j] <= C]
        if not moves:
            return S
        _, _, out, j = max(moves, key=lambda m: (m[0], m[1]))
        S = (S - out) | {j}


def bb_leaves(V, W, C) -> tuple[list[set[int]], int]:
    """Improving leaves of depth-first B&B (ratio order, include first, Dantzig bound), and the node count."""
    order = ratio_order(V, W)
    best, hist, nodes = [-1], [], [0]

    def bound(k, w, v):
        cap, b = C - w, v
        for i in order[k:]:
            if W[i] <= cap:
                cap -= W[i]
                b += V[i]
            else:
                return b + V[i] * cap / W[i]
        return b

    def dfs(k, w, v, S):
        nodes[0] += 1
        if k == len(order):
            if v > best[0]:
                best[0] = v
                hist.append(set(S))
            return
        if bound(k, w, v) <= best[0]:
            return
        i = order[k]
        if w + W[i] <= C:
            S.append(i)
            dfs(k + 1, w + W[i], v + V[i], S)
            S.pop()
        dfs(k + 1, w, v, S)

    dfs(0, 0, 0, [])
    return hist, nodes[0]


def maximal_packings(V, W, C, names) -> list[tuple[int, str]]:
    n, out = len(V), []
    for mask in range(1 << n):
        w = sum(W[i] for i in range(n) if mask >> i & 1)
        if w > C or any(w + W[j] <= C for j in range(n) if not mask >> j & 1):
            continue
        out.append((sum(V[i] for i in range(n) if mask >> i & 1), kkey(names, [i for i in range(n) if mask >> i & 1])))
    return sorted(out, reverse=True)


def knapsack() -> list[str]:
    items = load(REPO / "data/items/pc20/C_E2_dev_s1.jsonl.gz", "knapsack_task")
    st = collections.Counter()
    cand = {}
    for iid, it in items.items():
        k = it["instance"]["knapsack"]
        N, V, W, C = k["names"], k["values"], k["weights"], k["capacity"]
        coded = {",".join(sorted(as_list(r["output"]))) for r in it["hypotheses"].values() if str(r.get("output", "")).startswith("[")}
        exact = ",".join(sorted(it["ground_truth"]["optimal_set"]))
        g = kkey(N, ratio_skip(V, W, C))
        assert g == ",".join(sorted(as_list(it["hypotheses"]["RATIO-SKIP"]["output"]))), iid
        ls = kkey(N, swap_ls(V, W, C, ratio_skip(V, W, C)))
        leaves, nodes = bb_leaves(V, W, C)
        inter = {kkey(N, S) for S in leaves[1:-1]}
        mp = maximal_packings(V, W, C, N)
        second = next((key for _, key in mp if key != exact), None)
        st["items"] += 1
        st["bb finishes within 50 nodes"] += nodes <= 50
        if g != exact:
            st["ratio-skip suboptimal"] += 1
            st["  of which SWAP-LS = optimum"] += ls == exact
            st["  of which SWAP-LS = a packing no coded member gives"] += ls not in coded
        st["items with a BB intermediate incumbent no coded member gives"] += bool(inter - coded)
        st["  of which one intermediate is the second-best maximal packing"] += bool(inter - coded) and second in inter
        cand[iid] = (coded, ls, inter, second, {key for _, key in mp})
    lines = ["## 1. Knapsack (C E2, pc20)", ""] + [f"- {k}: {v}" for k, v in st.items()]
    lines += ["", "| Run | Answers | Unmatched | feasible & maximal | = second-best | = BB intermediate | = both | = SWAP-LS |",
              "|---|---|---|---|---|---|---|---|"]
    for name, recs in scored("*pc20*"):
        c = collections.Counter()
        for r in recs:
            if r.get("domain") != "knapsack" or r["item_id"] not in cand or r.get("parse_status") != "ok":
                continue
            coded, ls, inter, second, maximal = cand[r["item_id"]]
            a = r.get("answer_key")
            c["answers"] += 1
            if a in coded:
                continue
            c["unmatched"] += 1
            c["maximal"] += a in maximal
            c["second"] += a == second
            c["bb"] += a in inter
            c["both"] += a == second and a in inter
            c["ls"] += a == ls
        lines.append(f"| {name} | {c['answers']} | {c['unmatched']} | {c['maximal']} | {c['second']} | {c['bb']} | {c['both']} | {c['ls']} |")
    return lines


# --- 2. colouring constructions ------------------------------------------------------------------------


def graph_of(inst):
    verts = list(inst["answer_order"])
    A = {v: set() for v in verts}
    for u, v in inst["graph"]["edges"]:
        A[u].add(v)
        A[v].add(u)
    return verts, A


def first_fit(order, A) -> dict[str, int]:
    col = {}
    for v in order:
        used = {col[u] for u in A[v] if u in col}
        c = 1
        while c in used:
            c += 1
        col[v] = c
    return col


def smallest_last(verts, A) -> list[str]:
    pos, rem, seq = {v: i for i, v in enumerate(verts)}, set(verts), []
    while rem:
        v = min(rem, key=lambda x: (len(A[x] & rem), -pos[x]))
        seq.append(v)
        rem.remove(v)
    return seq[::-1]


def rlf(verts, A) -> dict[str, int]:
    pos, unc, col, c = {v: i for i, v in enumerate(verts)}, set(verts), {}, 0
    while unc:
        c += 1
        U, X, cls = set(unc), set(), []
        v = max(U, key=lambda x: (len(A[x] & unc), -pos[x]))
        while v is not None:
            cls.append(v)
            U.discard(v)
            X |= A[v] & U
            U -= A[v]
            v = max(U, key=lambda x: (len(A[x] & X), -len(A[x] & U), -pos[x])) if U else None
        for x in cls:
            col[x] = c
            unc.discard(x)
    return col


def colouring() -> list[str]:
    items = load(REPO / "data/items/pc20/C_E2_dev_s1.jsonl.gz", "coloring_task")
    st = collections.Counter()
    cand = {}
    for iid, it in items.items():
        verts, A = graph_of(it["instance"])
        coded = set()
        for r in it["hypotheses"].values():
            out = r.get("output") or ""
            if "|" in out and not out.startswith(("P(", "any of", "uniform")):
                coded.add(colouring_key({v: ci for ci, cls in enumerate(out.split("|")) for v in cls.split()}))
        sl_col, rlf_col = first_fit(smallest_last(verts, A), A), rlf(verts, A)
        sl, rl = colouring_key(sl_col), colouring_key(rlf_col)
        chi = it["ground_truth"]["chromatic_number"]
        st["items"] += 1
        st["SL gives a colouring no coded member gives"] += sl not in coded
        st["RLF gives a colouring no coded member gives"] += rl not in coded
        st["SL optimal"] += max(sl_col.values()) == chi
        st["RLF optimal"] += max(rlf_col.values()) == chi
        cand[iid] = (sl, rl)
    lines = ["## 2. Colouring constructions (C E2, pc20)", ""] + [f"- {k}: {v}" for k, v in st.items()]
    lines += ["", "| Run | Answers | Unmatched | = SL | = RLF |", "|---|---|---|---|---|"]
    for name, recs in scored("*pc20*"):
        c = collections.Counter()
        for r in recs:
            if r.get("domain") != "coloring" or r["item_id"] not in cand or r.get("parse_status") != "ok":
                continue
            c["answers"] += 1
            if as_list(r.get("members_matched")) or as_list(r.get("sets_matched")):
                continue
            c["unmatched"] += 1
            sl, rl = cand[r["item_id"]]
            c["sl"] += r.get("answer_key") == sl
            c["rlf"] += r.get("answer_key") == rl
        lines.append(f"| {name} | {c['answers']} | {c['unmatched']} | {c['sl']} | {c['rlf']} |")
    return lines


# --- 3. clique obstructions ------------------------------------------------------------------------------


def cliques() -> list[str]:
    info = {}
    for ev in ("AH_E1", "AH_E2"):
        for iid, it in load(REPO / f"data/items/dev/{ev}_dev_s1.jsonl.gz", "coloring_task").items():
            g = nx.Graph()
            g.add_edges_from(it["instance"]["graph"]["edges"])
            k = it["instance"]["k"]
            info[iid] = (it["ground_truth"]["colourable"], max(len(c) for c in nx.find_cliques(g)) > k)
    n = collections.Counter(info.values())
    lines = ["## 3. Clique obstructions (A/H E1 + E2 colouring decisions, dev, k = 3)", "",
             f"- uncolourable items: {n[(False, True)] + n[(False, False)]}, of which with a 4-clique: {n[(False, True)]}; "
             f"colourable items: {n[(True, False)] + n[(True, True)]}", "",
             "Verdicts on the uncolourable items (POSSIBLE = a false 'possible'; capped = no answer at the 32k cap):", "",
             "| Run | With a 4-clique: IMPOSSIBLE / POSSIBLE / capped | Without: IMPOSSIBLE / POSSIBLE / capped |",
             "|---|---|---|"]
    for name, recs in scored("2026-11-18-dev-*"):
        c = collections.Counter()
        for r in recs:
            if r["item_id"] not in info or info[r["item_id"]][0]:
                continue
            v = str(r.get("channel_value")).upper()
            cell = "IMPOSSIBLE" if v == "IMPOSSIBLE" else "POSSIBLE" if v == "POSSIBLE" else "capped" if r.get("truncated") in (True, "True") else "other"
            c[(info[r["item_id"]][1], cell)] += 1

        def row(w):
            s = f"{c[(w, 'IMPOSSIBLE')]} / {c[(w, 'POSSIBLE')]} / {c[(w, 'capped')]}"
            return s + (f" (+{c[(w, 'other')]} other)" if c[(w, "other")] else "")
        lines.append(f"| {name} | {row(True)} | {row(False)} |")
    return lines


def main() -> None:
    text = "\n".join(["# Taxonomy checks (exploratory; analysis/taxonomy_checks.py)", ""] + knapsack() + [""] + colouring() + [""] + cliques()) + "\n"
    out = REPO / "analysis" / "out" / "taxonomy_checks.txt"
    out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
