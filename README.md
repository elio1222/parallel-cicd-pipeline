
# Parallel CI/CD Pipeline Runner

A CI pipeline is a list of jobs (install, lint, tests, build). Many jobs don't depend on each other, yet most pipelines run them one after another. This project asks: **how much faster does a pipeline get if independent jobs run at the same time on separate CPU cores?**

## How it works

1. **A job file describes the pipeline.** Each line is a job with an id, a name, the jobs it must wait for, and a shell command. Together the jobs form a dependency graph (a DAG). See `jobs/`.
2. **The runner (C++ and OpenMP) reads the file and runs it.** It starts `p` worker threads. Each worker takes a job whose prerequisites are done, runs its command as a child process, and marks it finished, which may unlock other jobs. All the **C++** code is in `runner/`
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
- The second command is the **sequential baseline**: it makes a fresh copy of `case-study/` in the system temp folder, then runs the 12 jobs one at a time (about 84 s). Per-job logs, `jobs.csv` (start and end time of each job) and `summary.txt` (the makespan) land in `results/raw/run001/`. Only the jobs are timed, not the copy.
- Add `--threads 2|4|8` and a new `--out` folder to run the same pipeline with that many workers (large pipeline: about 84 s sequential, 21 s at 8 threads). Then check it with `check_run.py ... --p 8 --baseline results/raw/run001`.
- `scripts/stress.sh` reruns small fake pipelines (`tests/dags/`) many times through the checker, to catch rare scheduling bugs. Takes about 35 s.
- `python3 scripts/model.py` prints Table 1 (work W, span L and the speedup limits for each size), using the experiment's timed baseline runs.
- `caffeinate -i python3 scripts/run_experiments.py` runs the whole experiment (126 runs, about 1.5 hours; plug in and close other apps), then `uv run --with matplotlib --with numpy scripts/plot.py` makes Table 2 (with speedup and correctness for every configuration) and the four figures in `results/`. Runs already listed in `results/results.csv` are skipped, so to repeat the experiment, first move `results/results.csv` and `results/raw/exp/` somewhere else.
- `scripts/make_archive.sh` builds the submission archive, `tmp/submission.zip`. It adds the raw runs and `case-study/`, which are not in git, and leaves out virtual environments and caches.
- The runner stops at the first failing job and exits non-zero.
- `python3 scripts/check_run.py --jobs jobs/large_dep.tsv --run results/raw/run001 --p 1` checks a run and prints PASS or FAIL. Add `--baseline <run>` to also compare test counts, coverage and wheel files with the sequential run. Use a baseline you just ran yourself: the wheel check needs its project copy in the temp folder, so the saved runs in `results/raw/exp/` wrongly show FAIL as baselines.

## Environment

| | |
|---|---|
| Machine | MacBook Pro, Apple M4 Pro, 8 performance + 4 efficiency cores, 24 GB memory |
| OS | macOS 26.7.3 (build 25G342) |
| Compiler | Homebrew GCC 16.2.0 (`g++-16`), with its own OpenMP library (libgomp) |
| Build flags | `-std=c++20 -O2 -Wall -Wextra -fopenmp` |
| Pipeline tools | `uv` 0.13.13, Python 3.13; all other tool versions are pinned in `case-study/uv.lock` |
| Set for every job | `PYTHONHASHSEED=0`, `RAYON_NUM_THREADS=1`, its own `TMPDIR`; each test job also gets its own `COVERAGE_FILE` |
| Workers | `--threads` sets the count (not `OMP_NUM_THREADS`). macOS cannot pin threads to cores |

Jobs run offline, so fill the `uv` cache once, with network access, before the first run: `cd case-study && uv sync --frozen && uv build`.

## Data files

`results/results.csv` has one row per run:

| column | meaning |
|---|---|
| `order` | position in the run order (1-126) |
| `size` | `small`, `medium` or `large` |
| `mode` | `seq` (baseline), `A` (staged) or `B` (dependency) |
| `file` | job file used: `jobs/<size>_<file>.tsv` |
| `p` | number of workers |
| `rep` | `w` for the warm-up, `1`-`5` for timed runs |
| `warmup` | `True` for warm-up runs, which are left out of all results |
| `makespan_s` | first job start to last job end, in seconds |
| `ok` | `True` if the run succeeded and passed the checker |
| `run_dir` | folder with the run's raw files |

Each run folder has `summary.txt` (makespan in ns and s), `logs/` (output of each job) and `jobs.csv`, with one row per job: `job_id`, `name`, `worker` (worker thread number, not a CPU core), `start_ns` and `end_ns` (nanoseconds on one monotonic clock that starts just before the first job), `exit_code`, and `duration_s` (seconds).

## Report

Proposal: `test02.pdf`.
Final Report: `test03-final-report.pdf`
