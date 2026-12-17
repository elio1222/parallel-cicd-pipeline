# Job files

This folder describes the pipelines the runner executes. Each `.tsv` file is one complete pipeline: a list of jobs, the command each job runs, and which jobs it must wait for.

## What is in this folder

| file | what it is | used by |
|---|---|---|
| `small_staged.tsv`, `small_dep.tsv` | Small pipeline, 9 jobs: install, 3 checks, 3 unit test jobs, coverage, build | the runner |
| `medium_staged.tsv`, `medium_dep.tsv` | Medium pipeline, 11 jobs: small + 2 integration test jobs | the runner |
| `large_staged.tsv`, `large_dep.tsv` | Large pipeline, 12 jobs: medium + 1 end-to-end test job | the runner |
| `manual-job-times.csv` | Early hand-timed seconds for each job of the large pipeline: `run1_s` is the cold run, `run2_s` the warm run | nobody, kept as a record |

- **`_staged` (A):** tests wait for all three checks to finish.
- **`_dep` (B):** tests wait only for install, so they can run beside the checks.

To see a pipeline without running it, from the repo root: `./runner/build/runner --jobs jobs/large_dep.tsv --dry-run`.

## Format of the `.tsv` files

The six files come in pairs (A staged, B dependency), one pair per size. In each pair the ids, names and commands are identical and only the prerequisites of the test jobs differ. The files are **pure data**: no header, no comments, no blank lines, so a parser can read them line by line.

**Format:** one job per line, four fields separated by a single TAB: `id  name  prereqs  command`.
- `id`: 1..N in file order, no gaps (the runner stores job `id` at index `id-1`).
- `prereqs`: `-` for none, otherwise comma-separated ids with no spaces (`2,3,4`).
- `command`: run with `/bin/sh -c` inside `case-study/`. It may contain spaces, `=`, `&&` and `|`, but never a tab.

## Sizes

Sizes are nested. Install (1), ruff (2), mypy (3), bandit (4), coverage and build are in every size and come last, so their ids shift as test jobs are added.

| size | test jobs | N | coverage id | build id |
|---|---|---|---|---|
| small | unit_etl, unit_oura, unit_analytics (5-7) | 9 | 8 | 9 |
| medium | small + int_db, int_etl (5-9) | 11 | 10 | 11 |
| large | medium + e2e_api (5-10) | 12 | 11 | 12 |

| file | prereqs of the test jobs | what it models |
|---|---|---|
| `<size>_staged.tsv` (A) | `2,3,4` (all three checks) | Stage-based CI, the default in most CI tools: install, then checks, then tests, then coverage, then build. A job starts only when the whole previous stage has finished. |
| `<size>_dep.tsv` (B) | `1` (install only) | Real dependencies: a test needs only the installed environment, so it can run beside ruff, mypy and bandit. |

Coverage waits for every test job of its size, and build waits for the three checks and coverage, in both files.

## Purpose

The experiment asks how much faster the pipeline gets when independent jobs run on separate cores, and whether replacing stages with real dependencies adds anything on top.

- **A (staged)** is the optimization of running each stage in parallel, with a barrier between stages. The tests wait for the slowest check (mypy) even though they don't need it.
- **B (dependency)** removes those artificial edges, so each job starts as soon as its own prerequisites finish.

## How they are used in the test

1. **Baseline:** the sequential runner (1 thread) runs `<size>_dep.tsv` (one baseline per size, 1 warm-up and 5 timed runs). Both files have the same jobs, so one baseline serves both. Its log gives each job's solo duration, and `T_seq` is the sequential makespan.
2. **Parallel runs:** the parallel runner runs each file at p = 2, 4 and 8, repeated and interleaved randomly. Speedup is `T_seq / T_p`.
3. **Model (`W` and `L`):** from the solo durations, `W` is the sum of all jobs and `L` is the longest dependency chain in `<size>_dep.tsv`. B's ceiling is `min(p, W/L)`. A's ceiling is `T_seq` divided by the staged bound, which is the sum over stages of `max(longest job, stage work / p)`.
4. **Check:** the correctness checker validates every run against the file it used (every job once, no job before its prerequisites, never more than p at once, all exit codes 0).

## What the measured numbers say

Solo job times are medians of the 5 timed sequential runs of the large pipeline (`results/raw/exp/`). They replace the hand-timed values in `manual-job-times.csv`, which are kept only as a record.

- `W` is about 83.7 s and `L` is about 17.0 s (install, then `int_etl`, then coverage, then build), so B's ceiling at p = 8 is about 4.9x.
- The staged bound at p = 8 is about 20.1 s, so A's ceiling is about 4.2x.
- The two bounds differ by about 3.1 s, the solo duration of mypy. At p = 8, B was measured 2.9 s faster than A (21.4 s against 24.2 s).
- An earlier version of this file predicted a gap of only 0.2 s. That came from hand-timed run 2, where mypy reused its cache (0.18 s). Every measured run starts from a fresh project copy with no mypy cache, so mypy takes about 3 s.
