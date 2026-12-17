# Parallel CI/CD Pipeline Runner

A CI pipeline is a list of jobs (install, lint, tests, build). Many jobs don't depend on each other, yet most pipelines run them one after another. This project asks: **how much faster does a pipeline get if independent jobs run at the same time on separate CPU cores?**

## How it works

1. **A job file describes the pipeline.** Each line is a job with an id, a name, the jobs it must wait for, and a shell command. Together the jobs form a dependency graph (a DAG). See `jobs/`.
2. **The runner (C++ and OpenMP) reads the file and runs it.** It starts `p` worker threads. Each worker takes a job whose prerequisites are done, runs its command as a child process, and marks it finished, which may unlock other jobs.
3. **The pipeline being run** is a real Python project (`case-study/`): install, ruff, mypy, bandit, several test jobs, a coverage report, and a build.
4. **We compare runs** of the same pipeline, timed from the first job's start to the last job's end:
   - **Baseline:** one job at a time.
   - **A (staged):** parallel, but tests wait for all checks to finish.
   - **B (dependency):** parallel, and each job starts as soon as its own prerequisites finish.
5. **A checker** confirms every run was valid: every job ran once, none started early, never more than `p` at once, and results match the baseline.

## Try it

```
make
./runner/build/runner --jobs jobs/large_dep.tsv --dry-run
./runner/build/runner --jobs jobs/large_dep.tsv --out results/raw/run001
```

- `--dry-run` prints the jobs, what each one unlocks, and a valid order. It runs nothing.
- The second command is the **sequential baseline**: it makes a fresh copy of `case-study/` in the system temp folder, then runs the 12 jobs one at a time (about 90 s). Per-job logs, `jobs.csv` (start and end time of each job) and `summary.txt` (the makespan) land in `results/raw/run001/`. Only the jobs are timed, not the copy.
- Add `--threads 2|4|8` to run the same pipeline with that many workers (large pipeline: about 87 s sequential, 22 s at 8 threads). Then check it with `check_run.py ... --p 8 --baseline results/raw/run001`.
- `scripts/stress.sh` reruns small fake pipelines (`tests/dags/`) many times through the checker, to catch rare scheduling bugs. Takes about 35 s.
- `python3 scripts/model.py` prints Table 1 (work W, span L and the speedup limits for each size).
- `caffeinate -i python3 scripts/run_experiments.py` runs the whole experiment (126 runs, about 1.5 hours; plug in and close other apps), then `uv run --with matplotlib --with numpy scripts/plot.py` makes Table 2 and the three figures in `results/`.
- The runner stops at the first failing job and exits non-zero.
- `python3 scripts/check_run.py --jobs jobs/large_dep.tsv --run results/raw/run001 --p 1` checks a run and prints PASS or FAIL. Add `--baseline <run>` to also compare test counts, coverage and wheel files with the sequential run.

## Status

- [x] Job files for three sizes (small, medium, large) and both styles (staged, dependency)
- [x] Job file parser and dependency graph, with cycle and missing-prerequisite detection (Phase 2)
- [x] Run a job as a child process, with its own temp dir and log file (Phase 3)
- [x] Sequential baseline: copy the project, run every job one at a time, write a timing CSV (Phase 4)
- [x] Correctness checker: schedule rules plus baseline comparison (Phase 5)
- [x] Parallel scheduler: `--threads 2|4|8` runs p workers on one shared queue (Phase 6)
- [x] Runner stress tests: fast fake jobs run 300 times and checked (Phase 7)
- [x] Baselines and Table 1 for all sizes; every size and file passes the checker at p = 2, 4, 8 (Phase 8)
- [x] Experiment driver and plot scripts written and run: 126 runs, all passed the checker; Table 2 and Figures 1-3 are in `results/` (Phase 9)

Details: `docs/CODING-PLAN.md`. Proposal: `test02.pdf`.
