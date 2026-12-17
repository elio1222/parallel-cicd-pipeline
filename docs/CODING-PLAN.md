# CI/CD Parallel Runner — Phase-by-Phase Coding Plan

Ten small phases take you from an empty folder to the full experiment. Each phase ends with something you can run and see working before you move on. Build everything on the **large** pipeline first (its job files exist from Phase 1), then derive small and medium in Phase 8.

## Directory layout

```
parallel-cicd-pipeline/
├── Makefile            # forwards to runner/Makefile
├── docs/  jobs/  case-study/  tmp/
├── runner/
│   ├── Makefile        # builds runner/build/runner (+ debug and tsan variants)
│   ├── src/            # main, jobfile, dag, spawn, runlog, sequential, parallel
│   └── build/          # gitignored
├── tests/dags/         # cycle, missing, diamond, wide, fail
├── scripts/            # check_run.py, stress.sh, model.py, run_experiments.py, plot.py
└── results/            # raw/<run>/ (logs, CSV), results.csv, figures/
```

The runner binary is `runner/build/runner`. Per-run copies of `case-study/` live **outside** the repo, in a work dir (`--work-dir`, default under the system temp folder), so 126 copies never sit next to the pristine project.

## Roadmap

```
  0 · Tools + OpenMP hello
  1 · Project + job files
  2 · Job file to DAG
  3 · Spawn one job
  4 · Sequential baseline
  5 · Correctness checker
  6 · Parallel scheduler        <- the only truly parallel code
  7 · Stress-test the runner
  8 · All sizes, W and L
  9 · 126 runs + plots
```

## Phase 0 — Set up tools and prove OpenMP works

**Goal:** a compiler that understands `-fopenmp`, and a 10-line program that shows several threads running. Apple's built-in `clang` does not ship OpenMP, so you use Homebrew GCC.

- [x] Install tools: `brew install gcc uv`
- [x] Check the GCC version name: `ls /opt/homebrew/bin/g++-*` (e.g. `g++-14`). Use that name everywhere below.
- [x] Create the folder skeleton: `runner/{src,build}`, `jobs/`, `tests/dags/`, `scripts/`, `results/` (see Directory layout above; the root is the repo, not a `ci-runner/` folder)
- [x] `git init` and commit after every phase that works.
- [x] Write `runner/src/hello_omp.cpp` and run it.

```cpp
#include <cstdio>
#include <omp.h>
int main() {
    #pragma omp parallel num_threads(4)
    {
        std::printf("hello from thread %d of %d\n",
                    omp_get_thread_num(), omp_get_num_threads());
    }
}
```

```
g++-14 -std=c++20 -O2 -fopenmp runner/src/hello_omp.cpp -o hello && ./hello
```

**Done when:** you see four "hello" lines in a random order. The random order is the point: threads really run at the same time.

**Then** write a tiny `runner/Makefile` so you never retype flags (the real one uses `g++-16`; `make CXX=g++-N` overrides):

```make
CXX      ?= g++-16
CXXFLAGS ?= -std=c++20 -O2 -Wall -Wextra -fopenmp
SRC      := $(filter-out src/hello_omp.cpp,$(wildcard src/*.cpp))
build/runner: $(SRC) $(wildcard src/*.hpp)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(SRC) -o $@
```

## Phase 1 — Pick and freeze the Python project, write the job files

**Goal:** a Python project you can run every CI command on by hand, and two medium job files that describe those commands. No C++ yet: you need to know the pipeline works before you automate it.

- [x] Choose a pure-Python project with tests split by area (e.g. `tests/unit/api`, `tests/integration/db`). Clone it into `case-study/`.
- [x] Pin tools: add ruff, mypy, bandit, pytest, coverage as dev dependencies and run `uv lock`. 
- [x] Run every job by hand, in order, and time each with `time` (results in `jobs/job-times.md`):

```
cd project
uv sync --frozen
uv run ruff check src
uv run mypy src
uv run bandit -r src -q
COVERAGE_FILE=.coverage.unit_api uv run coverage run -m pytest tests/unit/api
# ... one line per test job ...
uv run coverage combine && uv run coverage report
uv build
```

- [x] Write down each job's time
- [x] Write the dependency job file: one line per job, tab-separated `id  name  prereqs  command`, prereqs as `-` or `2,3,4`. Done as `jobs/large_dep.tsv` (ids 1-12; the project is the "large" pipeline, so there is no separate medium file).
- [x] Copy it to `jobs/large_staged.tsv` and change only the test jobs' prereqs to `2,3,4` (all three checks: ruff, mypy, bandit).

**Done when:** every job has a time written down, and the two files list the same jobs and commands and differ only in the prereqs column (`diff` them to check).

**Beginner tip:** IDs are numbers from 1 to N in file order, with no gaps. The runner stores job `id` at array index `id-1`, which keeps the C++ simple. Job files are pure data (no header or comments); the format is documented in `jobs/README.md`. All six files (small, medium, large × staged, dependency) already exist.

## Phase 2 — Parse the job file and build the DAG

**Goal:** `runner/build/runner --jobs jobs/large_dep.tsv --dry-run` prints every job, its children, and a valid topological order, and refuses broken files.

- [x] In `jobfile.hpp`, define the data:

```cpp
struct Job {
    int id;
    std::string name, command;
    std::vector<int> prereqs;
};

// Everything outside jobfile.cpp talks in FILE IDS (1..N). The "id - 1" offset
// lives only inside this struct, so no other code ever writes "-1".
struct Dag {
    int size() const { return (int)jobs_.size(); }                 // N
    const Job& job(int id) const { return jobs_[id - 1]; }
    const std::vector<int>& children_of(int id) const { return children_[id - 1]; } // ids waiting on id
    int indegree_of(int id) const { return indegree_[id - 1]; }    // number of prereqs

    // filled by load_jobs; stored at index id - 1
    std::vector<Job> jobs_;
    std::vector<std::vector<int>> children_;   // holds child ids, not indexes
    std::vector<int> indegree_;
};

// Rule for your own per-job arrays (remaining, records, finish times...):
// make them size N + 1 and index them by file id. Slot 0 is simply unused.
```

- [x] Write `Dag load_jobs(const std::string& path)`: read line by line with `std::getline`, skip blank and `#` lines (the real job files have none, but test files may), split into exactly four fields on tabs, parse prereqs by splitting on commas (`-` means none). Throw `std::runtime_error` with the line number on any bad line: wrong field count, a non-numeric id, an `id` that is not the next one in 1..N order (this catches gaps and duplicates), a duplicate prereq in one list, or a job that lists itself.
- [x] Keep `Job::id` as the **file id** (1..N) and always use `id - 1` to index the vectors. Print and log file ids (the CSV `job_id` column and the checker use them), never raw indexes.
- [x] Fill `children` and `indegree` after all lines are read (a prereq may name a later job): for each job id v and each prereq id u, do `children_[u-1].push_back(v)` and `indegree_[v-1]++`. This is the only place that writes `-1`. Reject a prereq outside 1..N.
- [x] Write Kahn's sort in `dag.cpp`. Use a `std::priority_queue` with `std::greater<int>` so ties go to the lowest ID:

```cpp
// Returns FILE IDS in a valid order, so callers can print or log them directly.
std::vector<int> topo_order(const Dag& d) {
    const int N = d.size();
    std::vector<int> rem(N + 1);               // index by id, slot 0 unused
    for (int v = 1; v <= N; ++v) rem[v] = d.indegree_of(v);
    std::priority_queue<int, std::vector<int>, std::greater<int>> q;
    for (int v = 1; v <= N; ++v) if (rem[v] == 0) q.push(v);
    std::vector<int> order;
    while (!q.empty()) {
        int u = q.top(); q.pop();
        order.push_back(u);
        for (int w : d.children_of(u)) if (--rem[w] == 0) q.push(w);
    }
    if ((int)order.size() != N)
        throw std::runtime_error("job file has a cycle");
    return order;
}
```

- [x] Write `main.cpp` with simple argument parsing (`--jobs`, `--threads`, `--out`, `--dry-run`) and call the loader and sort.
- [x] Two broken files already exist in `tests/dags/`: `cycle.tsv` (jobs 2 and 3 wait on each other, so Kahn's sort stalls after job 1) and `missing.tsv` (job 3 needs prereq 99). Both must exit non-zero with a clear message.

**Done when:** the large file prints install first and build last, and both broken files exit with a clear error and a non-zero exit code.

**Why this matters:** Kahn's sort is both your sequential order and your cycle detector. If it cannot emit all N jobs, some jobs wait on each other forever.

## Phase 3 — Run one job as a child process

**Goal:** a function `run_job(job, log_path, extra_env)` that starts the job's shell command, sends its output to a log file, waits, and returns the exit code.

Use `posix_spawn`, not `fork` + `exec`. In a program with several threads, `fork` copies only the calling thread and can deadlock on locks held by others; `posix_spawn` avoids that.

```cpp
#include <spawn.h>
#include <sys/wait.h>
#include <fcntl.h>
extern char** environ;

int run_job(const Job& j, const std::string& log_path,
            const std::vector<std::string>& extra_env) {
    posix_spawn_file_actions_t fa;
    posix_spawn_file_actions_init(&fa);
    // stdout and stderr -> log file
    posix_spawn_file_actions_addopen(&fa, 1, log_path.c_str(),
                                     O_WRONLY | O_CREAT | O_TRUNC, 0644);
    posix_spawn_file_actions_adddup2(&fa, 1, 2);

    // environment = parent env + per-job extras (COVERAGE_FILE=..., TMPDIR=...)
    std::vector<std::string> env_s;
    for (char** e = environ; *e; ++e) env_s.emplace_back(*e);
    env_s.insert(env_s.end(), extra_env.begin(), extra_env.end());
    std::vector<char*> envp;
    for (auto& s : env_s) envp.push_back(s.data());
    envp.push_back(nullptr);

    std::string cmd = j.command;
    char* argv[] = {(char*)"/bin/sh", (char*)"-c", cmd.data(), nullptr};

    pid_t pid;
    int rc = posix_spawn(&pid, "/bin/sh", &fa, nullptr, argv, envp.data());
    posix_spawn_file_actions_destroy(&fa);
    if (rc != 0) return 127;              // could not start

    int status = 0;
    while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128;
}
```

- [x] Put this in `spawn.cpp`. Build the per-job extras: `TMPDIR=<run dir>/tmp/<name>` (create it first with `std::filesystem::create_directories`), `PYTHONHASHSEED=0`, `RAYON_NUM_THREADS=1`.
- [x] Make the job run inside the project copy. Easiest: prepend ` cd <project dir> &&  ` to the command string.
- [x] Test with a throwaway job file: `echo hi`, then `exit 3`, then `sleep 1`.

**Done when:** `echo hi` writes "hi" into its log and returns 0, and `exit 3` returns 3.

**Watch out (found in Phase 4):** do not set `COVERAGE_FILE` in the runner's per-job env. The job files already set it inline for each test job, and setting it for the `coverage` job too makes `coverage combine` look for `.coverage.coverage.*` and fail with "No data to combine".

**Watch out:** `posix_spawn_file_actions_addopen` paths must be absolute or relative to the runner's working directory, not the project's.

## Phase 4 — Sequential baseline and run log

**Goal:** `runner/build/runner --jobs jobs/large_dep.tsv --threads 1 --out results/raw/run001` runs the whole pipeline one job at a time and writes a CSV with each job's start and end time. This is the number every speedup is measured against.

- [x] Define a record per job and one clock for everything:

```cpp
struct JobRecord { int id; int worker; int64_t start_ns, end_ns; int exit_code; };

using Clock = std::chrono::steady_clock;   // monotonic: never jumps
inline int64_t now_ns(Clock::time_point t0) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - t0).count();
}
```

- [x] In `sequential.cpp`: get `topo_order`, set `t0 = Clock::now()`, then for each job record `start_ns`, call `run_job`, record `end_ns` and the exit code. Stop at the first non-zero exit code.
- [x] Keep records in a pre-sized `std::vector<JobRecord>(N + 1)` (indexed by file id, slot 0 unused) and write the CSV only **after** the last job ends, so file writing is outside the timed region.
- [x] Write `runlog.cpp`: header `job_id,name,worker,start_ns,end_ns,exit_code`, one row per job, plus a `summary.txt` with `makespan_ns` and `status=ok|failed`.
- [x] Before each run, copy the project to a fresh folder in the work dir (`--work-dir`, default under the system temp folder, e.g. `cp -R case-study $WORK/run001/project`; or `git clone` at the frozen commit) and run `uv sync` there. The proposal keeps this copy and venv creation outside the timer.

**Done when:** the CSV has N rows, all exit codes are 0, and the makespan is close to the sum of the times you measured by hand in Phase 1.

**Save this run.** Its per-job durations are the "solo" times you will use for W and L in Phase 8.

## Phase 5 — Correctness checker

**Goal:** `python scripts/check_run.py --jobs jobs/large_dep.tsv --run results/raw/run001 --p 1` prints PASS or lists every failed check. Write it **before** the parallel runner, so you can trust your first parallel run the moment it finishes.

The four checks on the run log, in plain Python:

```python
import csv, sys

def load(path):
    with open(path) as f:
        return {int(r["job_id"]): r for r in csv.DictReader(f)}

def check(jobs, edges, log, p):
    errors = []
    # 1. every job exactly once
    if sorted(log) != sorted(jobs):
        errors.append("job set differs from job file")
    # 2. no job starts before its prerequisites end
    for u, v in edges:
        if int(log[v]["start_ns"]) < int(log[u]["end_ns"]):
            errors.append(f"{v} started before {u} ended")
    # 3. never more than p jobs at once (sweep line)
    events = []
    for r in log.values():
        events.append((int(r["start_ns"]), +1))
        events.append((int(r["end_ns"]), -1))
    events.sort(key=lambda e: (e[0], e[1]))   # ends before starts at same time
    running = peak = 0
    for _, d in events:
        running += d
        peak = max(peak, running)
    if peak > p:
        errors.append(f"{peak} jobs ran at once, limit {p}")
    # 4. all exit codes 0
    if any(r["exit_code"] != "0" for r in log.values()):
        errors.append("a job failed")
    return errors
```

- [x] Parse the job file in Python too (same tab format) to get `jobs` and `edges`.
- [x] Add the baseline comparison: grep the pytest logs for the `N passed` line and sum them; read the total % from the coverage job's log; list files in `dist/*.whl` with `zipfile`. Compare all three with the baseline run of the same size.
- [x] Exit with code 0 on PASS and 1 on FAIL, so other scripts can react.

**Done when:** your baseline run passes, and a hand-edited copy of its CSV (swap two start times) fails with a clear message.

## Phase 6 — The OpenMP parallel scheduler

**Goal:** `--threads 2|4|8` runs the pipeline with p workers that pull ready jobs from one shared queue. This is the only truly parallel code in the project, so keep it small.

The idea in one sentence: each job counts how many prerequisites are still unfinished; when a job finishes, its children's counts go down by one, and any child that reaches 0 joins the ready queue.

```cpp
bool run_parallel(const Dag& d, int p, const RunCtx& ctx,
                  std::vector<JobRecord>& rec) {
    const int N = d.size();
    std::vector<int> remaining(N + 1);          // by file id, slot 0 unused
    for (int v = 1; v <= N; ++v) remaining[v] = d.indegree_of(v);
    std::deque<int> ready;
    for (int v = 1; v <= N; ++v) if (remaining[v] == 0) ready.push_back(v);
    int finished = 0;
    bool failed = false;

    omp_lock_t lock;
    omp_init_lock(&lock);
    auto t0 = Clock::now();

    #pragma omp parallel num_threads(p)
    {
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED, 0);
        const int me = omp_get_thread_num();
        while (true) {
            omp_set_lock(&lock);
            if (finished == N || failed) { omp_unset_lock(&lock); break; }
            if (ready.empty()) {
                omp_unset_lock(&lock);
                std::this_thread::sleep_for(std::chrono::milliseconds(1));
                continue;                      // others are still running
            }
            int v = ready.front(); ready.pop_front();
            omp_unset_lock(&lock);

            // ---- long part: no lock held ----
            rec[v].id = v;  rec[v].worker = me;
            rec[v].start_ns = now_ns(t0);
            int code = run_job(d.job(v), ctx.log_for(v), ctx.env_for(v));
            rec[v].end_ns = now_ns(t0);
            rec[v].exit_code = code;

            omp_set_lock(&lock);
            finished += 1;
            if (code != 0) failed = true;
            else for (int w : d.children_of(v))
                if (--remaining[w] == 0) ready.push_back(w);
            omp_unset_lock(&lock);
        }
    }
    omp_destroy_lock(&lock);
    return !failed;
}
```

Notes for a beginner:

- `rec[v]` is written without the lock. That is safe because only the one worker that took job v ever touches `rec[v]`.
- The ready queue is FIFO (`std::deque`, `push_back` / `pop_front`). Seed it in ID order so ties go to the lowest ID, matching the proposal.
- Add `#include <pthread/qos.h>` for the QoS call; it asks macOS to prefer performance cores.
- With `--threads 1` this same function behaves like a sequential runner. You may still keep Phase 4's version as the official baseline because it follows Kahn's order exactly.

* [x] Implement `run_parallel` in `parallel.cpp` and call it from `main` when p > 1.
* [x] Run the large dependency file at p = 2, 4, 8 and pass each through the checker.
* [x] Run the large staged file the same way.

**Done when:** all six runs PASS the checker, and the makespan at p = 8 is clearly shorter than the baseline.

## Phase 7 — Test the runner itself

**Goal:** confidence that the scheduler has no race conditions, using fast fake jobs instead of the slow real pipeline. Concurrency bugs are rare and random, so you need many runs to catch them.

- [x] Write `tests/dags/diamond.tsv`: a small DAG of `sleep` jobs with a few branches, e.g. `1 → {2,3,4,5} → 6` (ids are 1..N), each `sleep 0.01`.
- [x] Write `tests/dags/wide.tsv`: one root, 20 independent `sleep 0.005` jobs, one sink. This stresses the queue.
- [x] Write `tests/dags/fail.tsv`: like diamond, but job 2 is `sleep 0.02; exit 1`.
- [x] Write `scripts/stress.sh`:

```bash
#!/usr/bin/env bash
set -e
for dag in diamond wide; do
  for p in 2 4 8; do
    for i in $(seq 1000); do
      runner/build/runner --jobs tests/dags/$dag.tsv --threads $p --out /tmp/stress
      python scripts/check_run.py --jobs tests/dags/$dag.tsv --run /tmp/stress --p $p --no-baseline \
        || { echo "FAIL $dag p=$p iter=$i"; exit 1; }
    done
  done
done
echo "all stress runs passed"
```

- [x] Run the failing DAG and confirm: summary says `failed`, job 5 never started, and no job started after job 2 ended (other than ones already running).
- [x] Rerun the `cycle.tsv` and `missing.tsv` tests from Phase 2.

**Done when (scaled down to 50 runs per DAG and p: 300 total):** stress runs pass, and the failure test behaves as described.

**If a stress run fails:** look at which check failed. "started before" usually means a child was queued too early (check `--remaining[w]` is under the lock). "more than p" usually means timing is recorded outside the job's real lifetime.

## Phase 8 — All sizes, both job files, W and L

**Goal:** one baseline per size (the six job files exist from Phase 2), and Table 1 of the proposal: N, j, W, L, W/L and the staged limit for each size.

- [x] `small_*.tsv` (unit tests only), `medium_*.tsv` (+ integration) and `large_*.tsv` (+ e2e) already exist (see `jobs/README.md`). The six fixed jobs have identical commands in every size; their ids shift because ids must stay 1..N. Re-check that `diff` of each `_dep`/`_staged` pair shows only the test jobs' prereqs.
- [x] Run a baseline for each size and check it. Confirm the large one takes roughly 1–3 minutes.
- [x] Write `scripts/model.py`. It reads the baseline CSV for durations and a job file for edges:

```python
def work_and_span(dur, prereqs, order):
    """dur[v] = solo seconds, prereqs[v] = list, order = topological order."""
    W = sum(dur.values())
    finish = {}
    for v in order:                        # longest path ending at v
        finish[v] = dur[v] + max((finish[u] for u in prereqs[v]), default=0)
    L = max(finish.values())
    return W, L

def staged_bound(dur, stages, p):
    # stages = list of lists of job IDs, e.g. [[install],[ruff,mypy,bandit],[tests...],[coverage],[build]]
    return sum(max(max(dur[v] for v in s), sum(dur[v] for v in s) / p) for s in stages)
```

- [x] Print Table 1 for each size. B's ceiling is min(p, W/L); A's ceiling is T\_seq / staged\_bound.
- [x] (done as `--selftest` on a tiny hand-computed DAG, since the proposal DAG is not reproducible) Sanity-check with the proposal's illustrative medium numbers: W = 45, L = 15 and a staged bound of 18 s at p ≥ 5.

**Done when:** Table 1 is filled from real measurements, and all 18 single runs (3 sizes × 2 files × p = 2, 4, 8) pass the checker.

**Milestone:** this is the proposal's minimum viable scope, if you run both files at p = 8. Commit and tag it.

## Phase 9 — Experiment driver and plots

**Goal:** one command that runs all 126 runs, checks each, and one more command that turns the results into Table 2 and Figures 1–3.

- [x] Write `scripts/run_experiments.py`:

```python
import itertools, random, subprocess, shutil, csv

SIZES   = ["small", "medium", "large"]
CONFIGS = [("seq", "dep", 1)] + [(m, f, p) for (m, f) in [("A", "staged"), ("B", "dep")]
                                          for p in (2, 4, 8)]
REPS = 6                                   # 1 untimed warm-up + 5 timed (the assignment asks for 5)

plan = [(s, c, r) for s in SIZES for c in CONFIGS for r in range(REPS)]
random.seed(0)
random.shuffle(plan)                       # interleave configurations

for size, (mode, file, p), rep in plan:
    run_dir = fresh_project_copy()         # into the work dir (outside the repo); cp -R + uv sync, not timed
    subprocess.run(["runner/build/runner", "--jobs", f"jobs/{size}_{file}.tsv",
                    "--threads", str(p), "--out", run_dir], check=True)
    ok = subprocess.run(["python", "scripts/check_run.py", ...]).returncode == 0
    append_result(size, mode, p, rep, read_makespan(run_dir), ok)
```

- [x] Make the warm-up simple: run one unshuffled pass of every (size, config) first, mark those rows `warmup=True`, then shuffle and run the 5 timed reps. Drop warm-ups in analysis.
- [x] Before a night run: plug in, turn Low Power Mode off, close other apps, and run `caffeinate -i python scripts/run_experiments.py` so the Mac does not sleep.
- [x] Write `scripts/plot.py` with matplotlib:
  - **Table 2:** median makespan per size for baseline, A at p = 8, B at p = 8.
  - **Figure 1:** speedup vs p, one line per (size, A/B), with dashed lines for both limits.
  - **Figure 2:** Gantt chart of the large pipeline: one horizontal bar per job from start to end, coloured by worker, for baseline, A and B at p = 8 (`ax.barh`).
  - **Figure 3:** median per-job slowdown (parallel duration / solo duration) vs p.
- [x] Report median and IQR (`numpy.percentile(x, [25, 50, 75])`), and keep every raw run.

**Done when:** the figures exist, every run in the results CSV is marked `ok`, and you can state for each hypothesis whether the prediction held.

**Time check:** if the full matrix will not fit, drop p = 2 (the 5 timed repetitions already follow the assignment).

## Tips when you get stuck

- **One change at a time.** Build, run, check, commit. If something breaks, `git diff` shows exactly what changed.
- **Print before you debug.** Add `--verbose` that prints `[worker 3] start mypy` / `[worker 3] end mypy rc=0`. Most scheduling bugs are obvious in that log.
- **`uv run` may try to sync.** Inside job commands use `uv run --frozen --offline` (or call `.venv/bin/ruff` directly) so no job touches the network or the lock file.
- **Tests clash when run together?** That is a shared database, port, or file. Give each job its own `TMPDIR` and port range, as in Phase 3, and never let two jobs write the same path.
- **Thread sanitizer.** If you suspect a race, build once with `-fsanitize=thread` and run the stress test. It slows things down but names the exact lines that race.
- **Clock confusion.** Only use `steady_clock` with one shared `t0`. Mixing clocks makes the checker report impossible orderings.
- **Stuck forever?** A worker loop that never exits means `finished` never reached N: usually a failure that did not set `failed`, or a job that never became ready because of a bad edge (Phase 2's checks should catch that).

| Phase | Main file(s) | Proposal week |
| --- | --- | --- |
| 0–1 | `Makefile`, `runner/Makefile`, `jobs/large_*.tsv` | Week 1 |
| 2–4 | `runner/src/`: `jobfile.cpp`, `dag.cpp`, `spawn.cpp`, `sequential.cpp`, `runlog.cpp` | Week 1 |
| 5–7 | `scripts/check_run.py`, `runner/src/parallel.cpp`, `scripts/stress.sh` | Week 1 |
| 8 | `jobs/small_*`, `jobs/medium_*`, `scripts/model.py` | Week 2 |
| 9 | `scripts/run_experiments.py`, `scripts/plot.py` | Week 3 |
