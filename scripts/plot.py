#!/usr/bin/env python3
"""Turns results/results.csv into Table 2 and Figures 1-3.

  uv run --with matplotlib --with numpy scripts/plot.py [--csv results/results.csv]

Warm-up and failed (not ok) runs are dropped. Medians everywhere; IQR in Table 2.
Outputs: results/table2.md, results/figures/fig{1_speedup,2_gantt,3_slowdown}.png
"""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import model

ROOT = Path(__file__).resolve().parent.parent
SIZES = ["small", "medium", "large"]
COLOR = {"A": "#d95f02", "B": "#1b9e77", "seq": "#555555"}   # staged, dependency, baseline


def load(csv_path):
    rows = []
    for r in csv.DictReader(open(csv_path)):
        if r["warmup"] == "True" or r["ok"] != "True":
            continue
        r["p"], r["T"] = int(r["p"]), float(r["makespan_s"])
        rows.append(r)
    return rows


def job_durations(run_dir):
    """{job_id: seconds} of one run."""
    return model.durations(ROOT / run_dir)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="results/results.csv")
    ap.add_argument("--figdir", default="results/figures")
    a = ap.parse_args()
    figdir = ROOT / a.figdir
    figdir.mkdir(parents=True, exist_ok=True)
    rows = load(ROOT / a.csv)

    T = defaultdict(list)   # (size, mode, p) -> makespans
    runs = defaultdict(list)   # same key -> (T, run_dir)
    for r in rows:
        T[(r["size"], r["mode"], r["p"])].append(r["T"])
        runs[(r["size"], r["mode"], r["p"])].append((r["T"], r["run_dir"]))
    med = {k: float(np.median(v)) for k, v in T.items()}
    ps = sorted({k[2] for k in T if k[1] != "seq"})
    sizes = [s for s in SIZES if (s, "seq", 1) in med]

    # Solo duration of each job = median over the timed sequential runs.
    solo = {}
    for s in sizes:
        per = defaultdict(list)
        for _, d in runs[(s, "seq", 1)]:
            for j, x in job_durations(d).items():
                per[j].append(x)
        solo[s] = {j: float(np.median(x)) for j, x in per.items()}

    # ---- limits from the model, using those solo durations ----
    lim = {}
    for s in sizes:
        names, edges = model.parse_jobs(ROOT / f"jobs/{s}_dep.tsv")
        pre = {v: [] for v in names}
        for u, v in edges:
            pre[v].append(u)
        W, L = model.work_and_span(solo[s], pre, model.topo(names, pre))
        lim[s] = {"W": W, "L": L,
                  "B": {p: min(p, W / L) for p in ps},
                  "A": {p: W / model.staged_bound(solo[s], model.stages_of(len(names)), p) for p in ps}}

    # ---- Table 2 ----
    def cell(k):
        x = np.array(T[k])
        q1, m, q3 = np.percentile(x, [25, 50, 75])
        return f"{m:.1f} [{q1:.1f}-{q3:.1f}] (n={len(x)})"
    lines = ["| size | baseline (s) | A staged, p=8 (s) | B dep, p=8 (s) | speedup A | speedup B | efficiency A | efficiency B |",
             "|---|---|---|---|---|---|---|---|"]
    for s in sizes:
        k8 = max(ps)
        if (s, "A", k8) not in med or (s, "B", k8) not in med:
            continue
        sa, sb = med[(s, "seq", 1)] / med[(s, "A", k8)], med[(s, "seq", 1)] / med[(s, "B", k8)]
        lines.append(f"| {s} | {cell((s, 'seq', 1))} | {cell((s, 'A', k8))} | {cell((s, 'B', k8))} | "
                     f"{sa:.2f} | {sb:.2f} | {sa/k8:.2f} | {sb/k8:.2f} |")
    lines += ["", "Median [Q1-Q3] makespan in seconds.", "",
              "All configs (median s):", "", "| size | baseline | " + " | ".join(f"{m} p={p}" for m in "AB" for p in ps) + " |",
              "|---|---|" + "---|" * (2 * len(ps))]
    for s in sizes:
        lines.append(f"| {s} | {med[(s, 'seq', 1)]:.1f} | " +
                     " | ".join(f"{med[(s, m, p)]:.1f}" if (s, m, p) in med else "-"
                                for m in "AB" for p in ps) + " |")
    (ROOT / "results/table2.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

    # ---- Figure 1: speedup vs p, with limits ----
    fig, axs = plt.subplots(1, len(sizes), figsize=(4.2 * len(sizes), 3.8), sharey=True, squeeze=False)
    for ax, s in zip(axs[0], sizes):
        for m, label in (("A", "A staged"), ("B", "B dependency")):
            pp = [p for p in ps if (s, m, p) in med]
            ax.plot(pp, [med[(s, "seq", 1)] / med[(s, m, p)] for p in pp], "o-", color=COLOR[m], label=label)
            ax.plot(ps, [lim[s][m][p] for p in ps], "--", color=COLOR[m], alpha=.6,
                    label=f"{m} limit")
        ax.plot(ps, ps, ":", color="#999999", label="ideal (p)")
        ax.set_title(f"{s} (W/L = {lim[s]['W'] / lim[s]['L']:.1f})")
        ax.set_xlabel("workers p")
        ax.set_xticks(ps)
        ax.grid(alpha=.3)
    axs[0][0].set_ylabel("speedup  T_seq / T_p")
    axs[0][-1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(figdir / "fig1_speedup.png", dpi=150)
    plt.close(fig)

    # ---- Figure 2: Gantt of the largest pipeline (run with the median makespan) ----
    s = sizes[-1]
    pmax = max(ps)
    panels = [("baseline (p=1)", (s, "seq", 1), "dep"), (f"A staged, p={pmax}", (s, "A", pmax), "staged"),
              (f"B dependency, p={pmax}", (s, "B", pmax), "dep")]
    panels = [x for x in panels if x[1] in runs]
    fig, axs = plt.subplots(len(panels), 1, figsize=(9, 2.6 * len(panels)), sharex=True, squeeze=False)
    cmap = plt.get_cmap("tab10")
    for ax, (title, key, f) in zip(axs[:, 0], panels):
        t_med, d = sorted(runs[key])[len(runs[key]) // 2]
        names, _ = model.parse_jobs(ROOT / f"jobs/{s}_{f}.tsv")
        with open(ROOT / d / "jobs.csv") as fh:
            recs = list(csv.DictReader(fh))
        for r in recs:
            st, en = int(r["start_ns"]) / 1e9, int(r["end_ns"]) / 1e9
            ax.barh(int(r["job_id"]), en - st, left=st, color=cmap(int(r["worker"])), edgecolor="white")
        ax.set_yticks(list(names))
        ax.set_yticklabels([names[j] for j in names], fontsize=7)
        ax.invert_yaxis()
        ax.set_title(f"{title}: {t_med:.1f} s   (colour = worker)", fontsize=9)
        ax.grid(axis="x", alpha=.3)
    axs[-1, 0].set_xlabel("seconds since first job started")
    fig.tight_layout()
    fig.savefig(figdir / "fig2_gantt.png", dpi=150)
    plt.close(fig)

    # ---- Figure 3: median per-job slowdown vs p ----
    fig, axs = plt.subplots(1, len(sizes), figsize=(4.2 * len(sizes), 3.6), sharey=True, squeeze=False)
    for ax, s in zip(axs[0], sizes):
        # Skip install/coverage/build-length noise: use every job but weight by median.
        for m in "AB":
            ys = []
            for p in ps:
                sl = []
                for _, d in runs.get((s, m, p), []):
                    for j, x in job_durations(d).items():
                        sl.append(x / solo[s][j])
                ys.append(float(np.median(sl)) if sl else np.nan)
            ax.plot(ps, ys, "o-", color=COLOR[m], label={"A": "A staged", "B": "B dependency"}[m])
        ax.axhline(1, color="#999999", ls=":")
        ax.set_title(s)
        ax.set_xlabel("workers p")
        ax.set_xticks(ps)
        ax.grid(alpha=.3)
    axs[0][0].set_ylabel("median per-job slowdown\n(parallel / solo duration)")
    axs[0][-1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(figdir / "fig3_slowdown.png", dpi=150)
    plt.close(fig)
    print("figures in", figdir)


if __name__ == "__main__":
    main()
