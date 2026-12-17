#!/usr/bin/env python3
"""Work/span model and Table 1.

W = total work (sum of solo job durations), L = span (critical path).
Any p-worker run obeys  T_p >= max(W/p, L).
Staged (file A) runs the stages one after another, so its bound is
  sum over stages of max(longest job in the stage, stage work / p).

Usage:  python3 scripts/model.py            # Table 1 from the baseline runs below
        python3 scripts/model.py --selftest # check the formulas on a tiny example
Stdlib only.
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check_run import parse_jobs  # same job-file parser as the checker

ROOT = Path(__file__).resolve().parent.parent
BASELINES = {"small": "results/raw/base_small", "medium": "results/raw/base_medium",
             "large": "results/raw/run001"}
P_VALUES = (2, 4, 8)


def durations(run_dir):
    """Solo duration (seconds) of each job from a sequential run's jobs.csv."""
    with open(Path(run_dir) / "jobs.csv") as f:
        return {int(r["job_id"]): (int(r["end_ns"]) - int(r["start_ns"])) / 1e9
                for r in csv.DictReader(f)}


def topo(names, prereqs):
    """Any topological order (Kahn, lowest id first)."""
    left = {v: len(prereqs[v]) for v in names}
    kids = {v: [] for v in names}
    for v in names:
        for u in prereqs[v]:
            kids[u].append(v)
    ready, order = sorted(v for v in left if left[v] == 0), []
    while ready:
        v = ready.pop(0)
        order.append(v)
        for w in kids[v]:
            left[w] -= 1
            if left[w] == 0:
                ready.append(w)
        ready.sort()
    return order


def work_and_span(dur, prereqs, order):
    """dur[v] = solo seconds, prereqs[v] = list, order = topological order."""
    W = sum(dur.values())
    finish = {}
    for v in order:   # finish[v] = longest path ending at v
        finish[v] = dur[v] + max((finish[u] for u in prereqs[v]), default=0)
    return W, max(finish.values())


def staged_bound(dur, stages, p):
    return sum(max(max(dur[v] for v in s), sum(dur[v] for v in s) / p) for s in stages)


def stages_of(n):
    """Fixed layout shared by all sizes: install | 3 checks | tests | coverage | build."""
    return [[1], [2, 3, 4], list(range(5, n - 1)), [n - 1], [n]]


def analyse(size, jobs_file, base_run):
    """Everything Table 1 needs for one size. Uses the B (dep) file for W and L."""
    names, edges = parse_jobs(jobs_file)
    prereqs = {v: [] for v in names}
    for u, v in edges:
        prereqs[v].append(u)
    dur = durations(base_run)
    W, L = work_and_span(dur, prereqs, topo(names, prereqs))
    n = len(names)
    return {"size": size, "N": n, "j": n - 6, "W": W, "L": L, "dur": dur,
            "staged": {p: staged_bound(dur, stages_of(n), p) for p in P_VALUES}}


def table1(rows):
    out = ["| size | N | j | W (s) | L (s) | W/L | staged bound p=8 (s) | B limit p=8 | A limit p=8 |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        w, l, sb = r["W"], r["L"], r["staged"][8]
        out.append(f"| {r['size']} | {r['N']} | {r['j']} | {w:.1f} | {l:.1f} | {w/l:.2f} | "
                   f"{sb:.1f} | {min(8, w/l):.2f} | {w/sb:.2f} |")
    return "\n".join(out)


def selftest():
    # install 1 -> {a 2, b 3} -> end 1.  W = 7, L = 1+3+1 = 5, W/2 = 3.5
    dur = {1: 1, 2: 2, 3: 3, 4: 1}
    pre = {1: [], 2: [1], 3: [1], 4: [2, 3]}
    assert work_and_span(dur, pre, topo(dur, pre)) == (7, 5)
    # stages [1],[2,3],[4] at p=2: 1 + max(3, 2.5) + 1 = 5 ;  at p=1: 1 + 5 + 1 = 7
    st = [[1], [2, 3], [4]]
    assert staged_bound(dur, st, 2) == 5 and staged_bound(dur, st, 1) == 7
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "results/table1.md"))
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    rows = [analyse(s, ROOT / f"jobs/{s}_dep.tsv", ROOT / b) for s, b in BASELINES.items()]
    t = table1(rows)
    print(t)
    Path(a.out).write_text(t + "\n")


if __name__ == "__main__":
    main()
