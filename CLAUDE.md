# CLAUDE.md

## What this project is

Course project for CSC475 Parallel Programming and HPC (Test 2; the proposal is `test02.pdf`).
We build a **C++20 / OpenMP CI/CD pipeline runner** and measure how much multi-core parallelism
speeds up a real CI pipeline on one machine (MacBook Pro M4 Pro, 8 performance cores).

**Central question:** does multi-core parallelism make a CI/CD pipeline faster, and how fast can it get, when its independent jobs each run on their own core of one machine?

- The runner reads a job file describing a **DAG** (edge `u -> v` means v waits for u).
- `p` OpenMP worker threads (p = 2, 4, 8) pull ready jobs from a shared queue. Each job is a
  **child process** (`posix_spawn`, never `fork`) that runs a real tool.
- We time only the runner executing one pipeline (the **makespan** `T_p`).

## The three pieces and where they live

| Piece | Location | Notes |
|---|---|---|
| Runner (C++) | `runner/src/`, built to `runner/build/runner` | **This is the code we are writing.** `make` at the root forwards to `runner/Makefile` (Homebrew `g++-16`; also `make debug`, `make tsan`, `make omp-check`). |
| Checker, model, driver, plots (Python, uv) | `scripts/` | `check_run.py`, `stress.sh`, `model.py`, `run_experiments.py`, `plot.py` (not written yet). |
| Test DAGs | `tests/dags/` | `cycle`, `missing`, `diamond`, `wide`, `fail` `.tsv`. |
| Results | `results/` | `raw/<run>/` (gitignored), `results.csv`, `figures/`. |
| Run copies of `case-study/` | outside the repo (`--work-dir`, default system temp) | Hundreds of fresh copies must not sit beside the pristine project. |
| Job files | `jobs/` | `{small,medium,large}_{dep,staged}.tsv`. `job-times.md` has hand-timed durations, `README.md` explains both files. |
| Case study (the project under test) | `case-study/` | A FastAPI + SQLAlchemy service (Oura Ring data) frozen at one commit. **Read-only for runner work.** It has its own `CLAUDE.md`. It is not tracked in this repo's git. |
| Docs | `docs/` | `CODING-PLAN.md` (the phase-by-phase plan and checklist), `CASE-STUDY-PLAN.md`, `CLAUDE_LOGS.md` (case-study prep log). |
| Scratch | `tmp/` (gitignored) | Proposal drafts and `test02_assignment.md` / `test02_requirements.md`. Handy to grep, never the source of truth. |

Source of truth for the goal is `test02.pdf`. Source of truth for what to build next is
`docs/CODING-PLAN.md`; tick its checkboxes only after the phase's "Done when" passes.

## The pipeline being measured (case study)

The large pipeline has 12 jobs, run inside `case-study/` with `PYTHONHASHSEED=0`:

```
install -> {ruff, mypy, bandit}                      (checks)
install -> {unit_etl, unit_oura, unit_analytics,     (tests; each writes its own COVERAGE_FILE)
            int_db, int_etl, e2e_api}
tests -> coverage (combine + report; the reduction step)
coverage + all checks -> build
```

Each size has two job files, **same jobs and commands, differing only in test-job prereqs**:

- **A, staged** (`<size>_staged.tsv`): tests wait for all three checks (`2,3,4`). Models stage-based CI.
- **B, dependency** (`<size>_dep.tsv`): tests wait only for install (`1`).

Sizes are nested: small = unit tests only (N=9); medium = + integration (N=11); large = + e2e
(N=12). Install, checks, coverage and build have the same commands in all sizes. All six files
exist. Files are pure data (no header or comments); format in `jobs/README.md`. **Ids are
1..N with no gaps**, so coverage and build ids shift by size. The runner stores job `id` at
index `id-1` and logs the file id.

## What "correct run" means (non-negotiable)

Every run must: run every job exactly once; never start a job before its prerequisites end;
never run more than `p` jobs at once; produce the same exit codes, test counts, coverage and
wheel file list as the sequential baseline. If any job fails, start no new jobs and report the
run as failed. Cycles and missing prereq IDs are rejected before anything runs.

## Design rules from the proposal

- **One lock** (`omp_lock_t`) guards the queue, `remaining[]` counters, `finished` and `failed`.
  The job itself runs with no lock held. Workers sleep 1 ms when the queue is empty.
- **Ready queue** is FIFO by when a job became ready, ties by lowest job ID.
- **Kahn's sort** (min-heap on ID) gives the sequential order and detects cycles.
- **One clock:** `std::chrono::steady_clock` with a single shared `t0`. Never mix clocks.
- **Timed:** first job start to last job end (including install and scheduling). **Not timed:**
  project copy, venv creation, job-file parsing, log writing.
- **Isolation per job:** own `TMPDIR` (create it first), own `COVERAGE_FILE`, `RAYON_NUM_THREADS=1`,
  `PYTHONHASHSEED=0`, no `pytest -n`. Jobs must not share ports, DBs or writable files.
- **Offline:** no job touches the network. Use `uv ... --offline` / `--no-sync` in job commands.
- Worker threads request a high QoS class (macOS cannot pin threads to cores).
- Out of scope: deploy, multiple machines, retries, network jobs, splitting test jobs,
  other scheduling policies.

## The experiment (what the code must ultimately produce)

- Configs per size: sequential baseline (p=1), A staged at p=2,4,8, B dependency at p=2,4,8.
- 3 sizes x 7 configs x 6 runs (1 untimed warm-up + 5 timed; the assignment asks for 5) = 126 runs,
  interleaved randomly, each on a fresh project copy. Report median and IQR; keep every raw run.
- Metrics: speedup `T_seq/T_p`, efficiency `speedup/p`, gap to limit (`min(p, W/L)` for B, the
  staged bound for A), per-job slowdown (parallel duration / solo duration).
- Bounds: `T_p >= max(W/p, L)`; staged bound = sum over stages of `max(longest job, stage work / p)`.
- Deliverables: Table 1 (N, j, W, L, W/L, staged limit), Table 2 (median makespan), Figures 1-3
  (speedup vs p with limits, Gantt of large pipeline, per-job slowdown vs p).
- Minimum viable scope: correct baseline + parallel runner + checker, both files at p=8 on all
  three sizes. Dropping p=2 is the fallback if time runs short.

## How to work here

- **After finishing each phase, update `README.md`:** tick the phase in its Status list and add or
  adjust the short "How it works" and "Try it" text for whatever now works. Keep it very short,
  simple and high level (no code, no internals). Do this in the same change as the phase's
  checkbox updates in `docs/CODING-PLAN.md`.
- Follow `docs/CODING-PLAN.md` one phase at a time. Each phase ends with something runnable.
- The user is learning: keep code simple and commented where the parallel reasoning is subtle,
  and explain the "why" of synchronization choices.
- Write the correctness checker before trusting any parallel result (Phase 5 before Phase 6).
- Do not edit `case-study/` or the job files' commands/prereqs without asking: results depend on
  the frozen project and on A and B differing only in test prereqs.
- Proposal says AI helped draft it; the user must be able to explain all code, so prefer
  clarity over cleverness.
