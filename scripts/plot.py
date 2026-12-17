#!/usr/bin/env python3
"""Turns results/results.csv into Table 2 and Figures 1-4.

  uv run --with matplotlib --with numpy scripts/plot.py [--csv results/results.csv]

Warm-up and failed (not ok) runs are dropped. Medians everywhere; IQR in Table 2.
Outputs: results/table2.md, results/figures/fig{1_speedup,2_gantt,3_slowdown,4_gap}.png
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
# Figures are drawn at print size (7 in wide), so these font sizes are what the reader sees.
plt.rcParams.update({"font.size": 8, "axes.titlesize": 8.5, "axes.spines.top": False,
                     "axes.spines.right": False, "savefig.dpi": 250})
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

    # Full results: one row per configuration. Correctness counts every timed run in the
    # CSV, including any that failed the checker (those are excluded from the medians).
    checked = defaultdict(list)
    for r in csv.DictReader(open(ROOT / a.csv)):
        if r["warmup"] != "True":
            checked[(r["size"], r["mode"], int(r["p"]))].append(r["ok"] == "True")
    impl = {"seq": "Sequential baseline", "A": "A: staged", "B": "B: dependency"}
    lines += ["", "Full results (speedup = baseline median / median; efficiency = speedup / p;",
              "correct = timed runs that passed every check in `check_run.py`):", "",
              "| size | implementation | p | median (s) | Q1-Q3 (s) | speedup | efficiency | correct |",
              "|---|---|---|---|---|---|---|---|"]
    for s in sizes:
        for m, p in [("seq", 1)] + [(m, p) for m in "AB" for p in ps]:
            if (s, m, p) not in med:
                continue
            q1, q3 = np.percentile(T[(s, m, p)], [25, 75])
            sp, c = med[(s, "seq", 1)] / med[(s, m, p)], checked[(s, m, p)]
            lines.append(f"| {s} | {impl[m]} | {p} | {med[(s, m, p)]:.2f} | {q1:.2f}-{q3:.2f} | "
                         f"{sp:.2f} | {sp / p:.2f} | {'PASS' if all(c) else 'FAIL'} ({sum(c)}/{len(c)}) |")
    (ROOT / "results/table2.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

    # ---- Figure 1: speedup vs p, with limits ----
    fig, axs = plt.subplots(1, len(sizes), figsize=(7, 2.15), sharey=True, squeeze=False)
    for ax, s in zip(axs[0], sizes):
        for m, label in (("A", "A staged"), ("B", "B dependency")):
            pp = [p for p in ps if (s, m, p) in med]
            ax.plot(pp, [med[(s, "seq", 1)] / med[(s, m, p)] for p in pp], "o-", color=COLOR[m], label=label)
            ax.plot(ps, [lim[s][m][p] for p in ps], "--", color=COLOR[m], alpha=.6,
                    label=f"{m} limit")
        ax.plot(ps, ps, ":", color="#999999", label="ideal (p)")
        ax.set_ylim(1, 5.3)   # the ideal line leaves the plot; the limits are what matter
        ax.set_title(f"{s} (W/L = {lim[s]['W'] / lim[s]['L']:.1f})")
        ax.set_xlabel("workers p")
        ax.set_xticks(ps)
        ax.grid(alpha=.3)
    axs[0][0].set_ylabel("speedup  T_seq / T_p")
    fig.legend(*axs[0][0].get_legend_handles_labels(), loc="upper center", ncol=5, fontsize=7, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, .93))
    fig.savefig(figdir / "fig1_speedup.png")
    plt.close(fig)

    # ---- Figure 2: Gantt of the largest pipeline (run with the median makespan) ----
    s = sizes[-1]
    pmax = max(ps)
    panels = [("baseline, p=1", (s, "seq", 1), "dep"), (f"A, p={pmax}", (s, "A", pmax), "staged"),
              (f"B, p={pmax}", (s, "B", pmax), "dep")]
    panels = [x for x in panels if x[1] in runs]
    # Panel widths follow their time ranges, so one second is equally wide in all panels.
    spans = [med[key] * 1.02 + 1 for _, key, _ in panels]
    fig, axs = plt.subplots(1, len(panels), figsize=(7, 2.3), sharey=True, squeeze=False,
                            gridspec_kw={"width_ratios": spans})
    kind = lambda n: ("#2a78d6" if n in ("ruff", "mypy", "bandit") else
                      "#777777" if n in ("install", "coverage", "build") else "#f2a600")
    for ax, span, (title, key, f) in zip(axs[0], spans, panels):
        t_med, d = sorted(runs[key])[len(runs[key]) // 2]
        names, _ = model.parse_jobs(ROOT / f"jobs/{s}_{f}.tsv")
        with open(ROOT / d / "jobs.csv") as fh:
            recs = list(csv.DictReader(fh))
        for r in recs:
            st, en = int(r["start_ns"]) / 1e9, int(r["end_ns"]) / 1e9
            ax.barh(int(r["job_id"]), en - st, left=st, color=kind(r["name"]), height=.8)
            if en - st > 4.5:
                ax.text(st + .5, int(r["job_id"]), f"w{r['worker']}", va="center", fontsize=6)
        ax.set_yticks(list(names), [names[j] for j in names], fontsize=7)
        ax.set_xlim(0, span)
        ax.set_xticks(range(0, int(span) + 1, 10))
        ax.set_title(f"{title}: {t_med:.1f} s", loc="left")
        ax.grid(axis="x", alpha=.3)
        ax.set_axisbelow(True)
    axs[0, 0].invert_yaxis()   # y is shared, so this flips every panel
    from matplotlib.patches import Patch
    axs[0, 0].legend(handles=[Patch(color="#2a78d6", label="check"), Patch(color="#f2a600", label="test"),
                              Patch(color="#777777", label="install, coverage, build")],
                     fontsize=7, loc="lower left", frameon=False)
    axs[0, 0].set_xlabel("seconds since first job started")
    fig.tight_layout()
    fig.savefig(figdir / "fig2_gantt.png")
    plt.close(fig)

    # ---- Figure 3: median per-job slowdown vs p ----
    fig, axs = plt.subplots(1, len(sizes), figsize=(7, 1.8), sharey=True, squeeze=False)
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
        ax.set_ylim(.97, 1.33)
        ax.set_title(s)
        ax.set_xlabel("workers p")
        ax.set_xticks(ps)
        ax.grid(alpha=.3)
    axs[0][0].set_ylabel("median slowdown\n(parallel / solo)")
    fig.legend(*axs[0][0].get_legend_handles_labels(), loc="upper center", ncol=2, fontsize=7, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, .92))
    fig.savefig(figdir / "fig3_slowdown.png")
    plt.close(fig)

    # ---- Figure 4: why each run of the largest pipeline misses its limit ----
    # limit -> simulated schedule with solo times (start order, idle workers) -> measured.
    s = sizes[-1]
    fig, ax = plt.subplots(figsize=(7, 1.75))
    keys = [(m, p) for m in "AB" for p in ps if (s, m, p) in med]
    for y, (m, p) in enumerate(keys):
        names, edges = model.parse_jobs(ROOT / f"jobs/{s}_{'staged' if m == 'A' else 'dep'}.tsv")
        pre = {v: [u for u, w in edges if w == v] for v in names}
        bound, t = lim[s]["W"] / lim[s][m][p], med[(s, m, p)]
        sim = model.simulate_fifo(solo[s], pre, p)
        print(f"{s} {m} p={p}: limit {bound:.1f}  simulated {sim:.1f}  measured {t:.1f}")
        parts = [(bound, "#b5b5b5", "limit"), (sim - bound, "#2a78d6", "start order and idle workers (simulated)"),
                 (t - sim, "#ee7fac", "jobs slowing each other down")]
        left = 0
        for width, color, label in parts:
            ax.barh(y, width, left=left, color=color, height=.7, edgecolor="white", linewidth=1,
                    label=label if y == 0 else None)
            if width > 1.4:
                ax.text(left + width / 2, y, f"{width:.1f}", ha="center", va="center", fontsize=7,
                        color="white" if color == "#2a78d6" else "black")
            left += width
        ax.text(left + .5, y, f"{t:.1f} s", va="center", fontsize=7)
    ax.set_yticks(range(len(keys)), [f"{m}, p={p}" for m, p in keys])
    ax.invert_yaxis()
    ax.set_xlim(0, 58)
    ax.set_xlabel("makespan (s)")
    fig.legend(loc="upper center", ncol=3, fontsize=7, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, .93))
    fig.savefig(figdir / "fig4_gap.png")
    plt.close(fig)
    print("figures in", figdir)


if __name__ == "__main__":
    main()
