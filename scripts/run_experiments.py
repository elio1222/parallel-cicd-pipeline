#!/usr/bin/env python3
"""Runs the whole experiment: sizes x configs x (1 warm-up + REPS timed runs).

Configs: sequential baseline (p=1), A (staged) and B (dep) at p = 2, 4, 8.
Order: one unshuffled warm-up pass first (also gives each size its baseline for the
checker), then all timed runs in random (seeded) order so slow drift in the machine
does not favour one config. Every run is checked; every row is appended to results.csv
as soon as it finishes, so a crash loses nothing. Re-running skips finished runs.

  caffeinate -i python3 scripts/run_experiments.py            # full: 126 runs
  python3 scripts/run_experiments.py --sizes small --reps 1 --p-list 8 --out results/raw/smoke --csv results/smoke.csv
Needs only the standard library.
"""
import argparse
import csv
import random
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_makespan(run_dir):
    for line in (run_dir / "summary.txt").read_text().splitlines():
        if line.startswith("makespan_s="):
            return float(line.split("=")[1])
    raise ValueError("no makespan in " + str(run_dir))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", nargs="+", default=["small", "medium", "large"])
    ap.add_argument("--p-list", nargs="+", type=int, default=[2, 4, 8])
    ap.add_argument("--reps", type=int, default=5, help="timed runs per config (plus 1 warm-up)")
    ap.add_argument("--out", default="results/raw/exp")
    ap.add_argument("--csv", default="results/results.csv")
    ap.add_argument("--work-dir", default=str(Path(tempfile.gettempdir()) / "cicd-exp"))
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    out, csv_path, work = ROOT / a.out, ROOT / a.csv, Path(a.work_dir)
    out.mkdir(parents=True, exist_ok=True)
    configs = [("seq", "dep", 1)] + [(m, f, p) for m, f in (("A", "staged"), ("B", "dep"))
                                     for p in a.p_list]
    warm = [(s, c, "w") for s in a.sizes for c in configs]          # unshuffled, seq first
    timed = [(s, c, r) for s in a.sizes for c in configs for r in range(1, a.reps + 1)]
    random.Random(a.seed).shuffle(timed)
    plan = warm + timed

    fields = ["order", "size", "mode", "file", "p", "rep", "warmup", "makespan_s", "ok", "run_dir"]
    done = set()
    if csv_path.exists():
        with open(csv_path) as f:
            done = {r["run_dir"] for r in csv.DictReader(f)}
    else:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        csv_path.write_text(",".join(fields) + "\n")

    t_start = time.time()
    for i, (size, (mode, file, p), rep) in enumerate(plan, 1):
        name = f"{size}_{mode}_p{p}_{'warmup' if rep == 'w' else 'r' + str(rep)}"
        run = out / name
        if str(run.relative_to(ROOT)) in done:
            continue
        jobs = ROOT / "jobs" / f"{size}_{file}.tsv"
        if run.exists():
            shutil.rmtree(run)   # half-finished leftover from a crash

        r = subprocess.run([str(ROOT / "runner/build/runner"), "--jobs", str(jobs), "--threads",
                            str(p), "--out", str(run), "--work-dir", str(work)],
                           capture_output=True, text=True)
        ok, makespan = False, ""
        if (run / "summary.txt").exists():
            makespan = read_makespan(run)
            base = out / f"{size}_seq_p1_warmup"
            cmd = ["python3", str(ROOT / "scripts/check_run.py"), "--jobs", str(jobs),
                   "--run", str(run), "--p", str(p)]
            if run != base:
                cmd += ["--baseline", str(base)]
            c = subprocess.run(cmd, capture_output=True, text=True)
            ok = r.returncode == 0 and c.returncode == 0
            if not ok:
                (run / "check.txt").write_text(r.stdout + r.stderr + c.stdout + c.stderr)
        else:
            (run / "check.txt").parent.mkdir(parents=True, exist_ok=True)
            (run / "check.txt").write_text(r.stdout + r.stderr)

        # Free disk: each project copy has its own venv. Keep the three baseline copies,
        # because the checker reads their wheel files when checking later runs.
        is_base = mode == "seq" and rep == "w"
        if not is_base:
            shutil.rmtree(work / name, ignore_errors=True)

        with open(csv_path, "a", newline="") as f:
            csv.writer(f).writerow([i, size, mode, file, p, rep, rep == "w", makespan, ok,
                                    str(run.relative_to(ROOT))])
        el = (time.time() - t_start) / 60
        print(f"[{i}/{len(plan)}] {name}: {makespan}s {'ok' if ok else 'FAILED'}  ({el:.0f} min)",
              flush=True)

    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
