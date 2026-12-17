#!/usr/bin/env python3
"""Correctness checker for one runner run.

Usage:
  python3 scripts/check_run.py --jobs jobs/large_dep.tsv --run results/raw/run001 --p 1
  python3 scripts/check_run.py --jobs jobs/large_dep.tsv --run results/raw/run007 --p 8 \
                               --baseline results/raw/run001

Checks on the run's jobs.csv (the order matters, a wrong schedule is the worst bug):
  1. every job in the job file ran exactly once
  2. no job started before all its prerequisites ended
  3. never more than p jobs running at once
  4. every exit code is 0
With --baseline, also compare against the sequential run of the same size:
  5. same exit codes, same total test count, same coverage %, same wheel files

Exit code: 0 = PASS, 1 = FAIL. Needs only the Python standard library.
"""
import argparse
import csv
import re
import sys
import zipfile
from pathlib import Path


def parse_jobs(path):
    """Job file -> ({id: name}, [(prereq, job), ...]). Format: id TAB name TAB prereqs TAB command."""
    names, edges = {}, []
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        f = line.split("\t", 3)
        jid = int(f[0])
        names[jid] = f[1]
        if f[2] != "-":
            edges += [(int(u), jid) for u in f[2].split(",")]
    return names, edges


def load_log(run):
    """jobs.csv -> list of rows (a list, not a dict, so duplicates stay visible)."""
    with open(Path(run) / "jobs.csv") as f:
        return list(csv.DictReader(f))


def check_schedule(names, edges, rows, p):
    errors = []
    ids = [int(r["job_id"]) for r in rows]

    # 1. every job exactly once
    for j in sorted(set(names) - set(ids)):
        errors.append(f"job {j} ({names[j]}) never ran")
    for j in sorted(set(ids) - set(names)):
        errors.append(f"job {j} is in the log but not in the job file")
    for j in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f"job {j} ({names.get(j, '?')}) ran {ids.count(j)} times")
    log = {int(r["job_id"]): r for r in rows}  # last row wins if duplicated
    for j, r in log.items():
        if int(r["end_ns"]) < int(r["start_ns"]):
            errors.append(f"job {j} ({names.get(j, '?')}) ends before it starts")

    # 2. no job starts before its prerequisites end
    for u, v in edges:
        if u in log and v in log and int(log[v]["start_ns"]) < int(log[u]["end_ns"]):
            errors.append(f"job {v} ({names[v]}) started before its prerequisite "
                          f"{u} ({names[u]}) ended")

    # 3. never more than p jobs at once (sweep line over start/end events)
    events = []
    for r in log.values():
        events.append((int(r["start_ns"]), +1))
        events.append((int(r["end_ns"]), -1))
    events.sort(key=lambda e: (e[0], e[1]))  # at equal time, ends (-1) come before starts (+1)
    running = peak = 0
    for _, d in events:
        running += d
        peak = max(peak, running)
    if peak > p:
        errors.append(f"{peak} jobs ran at once, limit is {p}")

    # 4. all exit codes 0
    for j, r in sorted(log.items()):
        if r["exit_code"] != "0":
            errors.append(f"job {j} ({names.get(j, '?')}) exited with code {r['exit_code']}")
    return errors, peak


# ---- outputs compared with the sequential baseline ----

def test_count(run):
    """Sum every 'N passed' line in the job logs (only pytest jobs print one)."""
    total = 0
    for log in sorted((Path(run) / "logs").glob("*.log")):
        for m in re.finditer(r"^=*\s*(\d+) passed", log.read_text(errors="replace"), re.M):
            total += int(m.group(1))
    return total


def coverage_total(run):
    """The TOTAL line of the coverage report, e.g. '97.46%'."""
    f = Path(run) / "logs" / "coverage.log"
    if not f.exists():
        return None
    m = re.findall(r"^TOTAL\s.*?(\d+(?:\.\d+)?)%", f.read_text(errors="replace"), re.M)
    return m[-1] if m else None


def wheel_files(run):
    """Files inside dist/*.whl. The project copy lives outside the repo; setup.log names
    its path. If the copy was cleaned up, fall back to the wheel names in build.log."""
    setup, build = Path(run) / "setup.log", Path(run) / "logs" / "build.log"
    if setup.exists():
        m = re.search(r"file://(\S+?/project)", setup.read_text(errors="replace"))
        if m:
            wheels = sorted((Path(m.group(1)) / "dist").glob("*.whl"))
            if wheels:
                out = []
                for w in wheels:
                    out += [f"{w.name}:{n}" for n in zipfile.ZipFile(w).namelist()]
                return sorted(out)
    if build.exists():
        return sorted(re.findall(r"built (dist/\S+)", build.read_text(errors="replace")))
    return None


def check_baseline(run, base, names):
    errors = []
    a = {int(r["job_id"]): r["exit_code"] for r in load_log(run)}
    b = {int(r["job_id"]): r["exit_code"] for r in load_log(base)}
    if a != b:
        errors.append("exit codes differ from the baseline")
    for label, fn in (("test count", test_count), ("coverage %", coverage_total),
                      ("wheel files", wheel_files)):
        x, y = fn(run), fn(base)
        if x != y:
            errors.append(f"{label} differs from the baseline: {x} vs {y}")
    return errors


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--jobs", required=True, help="job file (.tsv)")
    ap.add_argument("--run", required=True, help="run folder containing jobs.csv and logs/")
    ap.add_argument("--p", type=int, required=True, help="worker threads the run used")
    ap.add_argument("--baseline", help="run folder of the sequential run, to compare outputs")
    a = ap.parse_args()

    names, edges = parse_jobs(a.jobs)
    rows = load_log(a.run)
    errors, peak = check_schedule(names, edges, rows, a.p)
    if a.baseline:
        errors += check_baseline(a.run, a.baseline, names)

    if errors:
        print(f"FAIL  {a.run}")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    extra = f", outputs match {a.baseline}" if a.baseline else ""
    print(f"PASS  {a.run}  ({len(names)} jobs, peak {peak} at once, limit {a.p}{extra})")


if __name__ == "__main__":
    main()
