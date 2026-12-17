# Job files

Six files, one pair (A staged, B dependency) per size. In each pair the ids, names and commands are identical and only the prerequisites of the test jobs differ. The files are **pure data**: no header, no comments, no blank lines, so a parser can read them line by line.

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

1. **Baseline:** the sequential runner (1 thread) runs `<size>_dep.tsv` once (one baseline per size). Both files have the same jobs, so one baseline serves both. Its log gives each job's solo duration, and `T_seq` is the sequential makespan.
2. **Parallel runs:** the parallel runner runs each file at p = 2, 4 and 8, repeated and interleaved randomly. Speedup is `T_seq / T_p`.
3. **Model (`W` and `L`):** from the solo durations, `W` is the sum of all jobs and `L` is the longest dependency chain in `<size>_dep.tsv`. B's ceiling is `min(p, W/L)`. A's ceiling is `T_seq` divided by the staged bound, which is the sum over stages of `max(longest job, stage work / p)`.
4. **Check:** the correctness checker validates every run against the file it used (every job once, no job before its prerequisites, never more than p at once, all exit codes 0).

## What the hand-timed numbers predict (run 2, `job-times.md`)

- `W` is about 83.7 s and `L` is about 17.8 s (install, then `unit_oura`, then coverage, then build), so B's ceiling is about 4.7x.
- The staged bound is about 18.0 s (install 0.013, checks 0.181, tests 17.292, coverage 0.145, build 0.372), so A's ceiling is about 4.65x.
- A and B differ by only about 0.2 s, the duration of mypy, because the checks are so short next to the tests. Expect A and B to be close, and expect any larger gap in the measurements to come from noise or contention, not from the barrier.
- These are solo hand-timed values. The sequential runner's baseline replaces them in Table 1.
