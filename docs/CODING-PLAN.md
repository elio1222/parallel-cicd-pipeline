# CI/CD Parallel Runner — Step-by-Step Coding Plan

Ten small steps take you from an empty folder to the full experiment. Each step ends with something you can run and see working before you move on. Build everything on the **medium** pipeline first, then add small and large.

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
  9 · 231 runs + plots
```

## Step 0 — Set up tools and prove OpenMP works

**Goal:** a compiler that understands `-fopenmp`, and a 10-line program that shows several threads running. Apple's built-in `clang` does not ship OpenMP, so you use Homebrew GCC.

- [x] Install tools: `brew install gcc uv`
- [x] Check the GCC version name: `ls /opt/homebrew/bin/g++-*` (e.g. `g++-14`). Use that name everywhere below.
- [x] Create the folder skeleton: `ci-runner/{runner/src,jobs,tests/dags,scripts,results}`
- [x] `git init` and commit after every step that works.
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

**Then** write a tiny `runner/Makefile` so you never retype flags:

```make
CXX      = g++-14
CXXFLAGS = -std=c++20 -O2 -Wall -Wextra -fopenmp
SRC      = $(wildcard src/*.cpp)
runner: $(filter-out src/hello_omp.cpp,$(SRC))
	$(CXX) $(CXXFLAGS) $^ -o $@
```

## Step 1 — Pick and freeze the Python project, write the job files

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

**Beginner tip:** IDs are numbers from 0 to N−1 in file order. That makes them array indexes later, which keeps the C++ simple.

## Step 2 — Parse the job file and build the DAG

**Goal:** `./runner --jobs jobs/medium_dep.tsv --dry-run` prints every job, its children, and a valid topological order, and refuses broken files.

- [ ] In `jobfile.hpp`, define the data:

```cpp
struct Job {
    int id;
    std::string name, command;
    std::vector<int> prereqs;
};

struct Dag {
    std::vector<Job> jobs;                // index == id
    std::vector<std::vector<int>> children; // children[u] = jobs waiting on u
    std::vector<int> indegree;              // number of prereqs per job
};
```

- [ ] Write `Dag load_jobs(const std::string& path)`: read line by line with `std::getline`, skip `#` lines, split on tabs, parse prereqs by splitting on commas. Throw `std::runtime_error` with the line number on any bad line.
- [ ] Fill `children` and `indegree`: for each job v and each prereq u, do `children[u].push_back(v)` and `indegree[v]++`. Reject a prereq that is not a valid ID.
- [ ] Write Kahn's sort in `dag.cpp`. Use a `std::priority_queue` with `std::greater<int>` so ties go to the lowest ID:

```cpp
std::vector<int> topo_order(const Dag& d) {
    auto rem = d.indegree;
    std::priority_queue<int, std::vector<int>, std::greater<int>> q;
    for (int v = 0; v < (int)rem.size(); ++v) if (rem[v] == 0) q.push(v);
    std::vector<int> order;
    while (!q.empty()) {
        int u = q.top(); q.pop();
        order.push_back(u);
        for (int w : d.children[u]) if (--rem[w] == 0) q.push(w);
    }
    if (order.size() != d.jobs.size())
        throw std::runtime_error("job file has a cycle");
    return order;
}
```

- [ ] Write `main.cpp` with simple argument parsing (`--jobs`, `--threads`, `--out`, `--dry-run`) and call the loader and sort.
- [ ] Make two broken files in `tests/dags/`: `cycle.tsv` (job 1 needs 2, job 2 needs 1) and `missing.tsv` (a prereq ID 99).

**Done when:** the medium file prints install first and build last, and both broken files exit with a clear error and a non-zero exit code.

**Why this matters:** Kahn's sort is both your sequential order and your cycle detector. If it cannot emit all N jobs, some jobs wait on each other forever.

## Step 3 — Run one job as a child process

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

- [ ] Put this in `spawn.cpp`. Build the per-job extras: `COVERAGE_FILE=.coverage.<name>`, `TMPDIR=<run dir>/tmp/<name>` (create it first with `std::filesystem::create_directories`), `PYTHONHASHSEED=0`, `RAYON_NUM_THREADS=1`.
- [ ] Make the job run inside the project copy. Easiest: prepend ` cd <project dir> &&  ` to the command string.
- [ ] Test with a throwaway job file: `echo hi`, then `exit 3`, then `sleep 1`.

**Done when:** `echo hi` writes "hi" into its log and returns 0, and `exit 3` returns 3.

**Watch out:** `posix_spawn_file_actions_addopen` paths must be absolute or relative to the runner's working directory, not the project's.

## Step 4 — Sequential baseline and run log

**Goal:** `./runner --jobs jobs/medium_dep.tsv --threads 1 --out results/run001` runs the whole pipeline one job at a time and writes a CSV with each job's start and end time. This is the number every speedup is measured against.

- [ ] Define a record per job and one clock for everything:

```cpp
struct JobRecord { int id; int worker; int64_t start_ns, end_ns; int exit_code; };

using Clock = std::chrono::steady_clock;   // monotonic: never jumps
inline int64_t now_ns(Clock::time_point t0) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - t0).count();
}
```

- [ ] In `sequential.cpp`: get `topo_order`, set `t0 = Clock::now()`, then for each job record `start_ns`, call `run_job`, record `end_ns` and the exit code. Stop at the first non-zero exit code.
- [ ] Keep records in a pre-sized `std::vector<JobRecord>(N)` and write the CSV only **after** the last job ends, so file writing is outside the timed region.
- [ ] Write `runlog.cpp`: header `job_id,name,worker,start_ns,end_ns,exit_code`, one row per job, plus a `summary.txt` with `makespan_ns` and `status=ok|failed`.
- [ ] Before each run, copy the project to a fresh folder (`cp -R project results/run001/project`) and run `uv sync` there. The proposal keeps this copy and venv creation outside the timer.

**Done when:** the CSV has N rows, all exit codes are 0, and the makespan is close to the sum of the times you measured by hand in Step 1.

**Save this run.** Its per-job durations are the "solo" times you will use for W and L in Step 8.

## Step 5 — Correctness checker

**Goal:** `python scripts/check_run.py --jobs jobs/medium_dep.tsv --run results/run001 --p 1` prints PASS or lists every failed check. Write it **before** the parallel runner, so you can trust your first parallel run the moment it finishes.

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

- [ ] Parse the job file in Python too (same tab format) to get `jobs` and `edges`.
- [ ] Add the baseline comparison: grep the pytest logs for the `N passed` line and sum them; read the total % from the coverage job's log; list files in `dist/*.whl` with `zipfile`. Compare all three with the baseline run of the same size.
- [ ] Exit with code 0 on PASS and 1 on FAIL, so other scripts can react.

**Done when:** your baseline run passes, and a hand-edited copy of its CSV (swap two start times) fails with a clear message.

## Step 6 — The OpenMP parallel scheduler

**Goal:** `--threads 2|4|8` runs the pipeline with p workers that pull ready jobs from one shared queue. This is the only truly parallel code in the project, so keep it small.

The idea in one sentence: each job counts how many prerequisites are still unfinished; when a job finishes, its children's counts go down by one, and any child that reaches 0 joins the ready queue.

```cpp
bool run_parallel(const Dag& d, int p, const RunCtx& ctx,
                  std::vector<JobRecord>& rec) {
    const int N = d.jobs.size();
    std::vector<int> remaining = d.indegree;
    std::deque<int> ready;
    for (int v = 0; v < N; ++v) if (remaining[v] == 0) ready.push_back(v);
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
            int code = run_job(d.jobs[v], ctx.log_for(v), ctx.env_for(v));
            rec[v].end_ns = now_ns(t0);
            rec[v].exit_code = code;

            omp_set_lock(&lock);
            finished += 1;
            if (code != 0) failed = true;
            else for (int w : d.children[v])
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
- With `--threads 1` this same function behaves like a sequential runner. You may still keep Step 4's version as the official baseline because it follows Kahn's order exactly.

* [ ] Implement `run_parallel` in `parallel.cpp` and call it from `main` when p > 1.
* [ ] Run the medium dependency file at p = 2, 4, 8 and pass each through the checker.
* [ ] Run the medium staged file the same way.

**Done when:** all six runs PASS the checker, and the makespan at p = 8 is clearly shorter than the baseline.

## Step 7 — Test the runner itself

**Goal:** confidence that the scheduler has no race conditions, using fast fake jobs instead of the slow real pipeline. Concurrency bugs are rare and random, so you need many runs to catch them.

- [ ] Write `tests/dags/diamond.tsv`: a small DAG of `sleep` jobs with a few branches, e.g. `0 → {1,2,3,4} → 5`, each `sleep 0.01`.
- [ ] Write `tests/dags/wide.tsv`: one root, 20 independent `sleep 0.005` jobs, one sink. This stresses the queue.
- [ ] Write `tests/dags/fail.tsv`: like diamond, but job 2 is `sleep 0.02; exit 1`.
- [ ] Write `scripts/stress.sh`:

```bash
#!/usr/bin/env bash
set -e
for dag in diamond wide; do
  for p in 2 4 8; do
    for i in $(seq 1000); do
      ./runner/runner --jobs tests/dags/$dag.tsv --threads $p --out /tmp/stress
      python scripts/check_run.py --jobs tests/dags/$dag.tsv --run /tmp/stress --p $p --no-baseline \
        || { echo "FAIL $dag p=$p iter=$i"; exit 1; }
    done
  done
done
echo "all stress runs passed"
```

- [ ] Run the failing DAG and confirm: summary says `failed`, job 5 never started, and no job started after job 2 ended (other than ones already running).
- [ ] Rerun the `cycle.tsv` and `missing.tsv` tests from Step 2.

**Done when:** 6000 stress runs pass, and the failure test behaves as described.

**If a stress run fails:** look at which check failed. "started before" usually means a child was queued too early (check `--remaining[w]` is under the lock). "more than p" usually means timing is recorded outside the job's real lifetime.

## Step 8 — All sizes, both job files, W and L

**Goal:** six job files (small, medium, large × staged, dependency), one baseline per size, and Table 1 of the proposal: N, j, W, L, W/L and the staged limit for each size.

- [ ] Write `small_*.tsv` (unit test jobs only) and `large_*.tsv` (add end-to-end jobs). Keep the six fixed jobs identical across sizes.
- [ ] Run a baseline for each size and check it. Confirm the large one takes roughly 1–3 minutes.
- [ ] Write `scripts/model.py`. It reads the baseline CSV for durations and a job file for edges:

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

- [ ] Print Table 1 for each size. B's ceiling is min(p, W/L); A's ceiling is T\_seq / staged\_bound.
- [ ] Sanity-check with the proposal's illustrative medium numbers: W = 45, L = 15 and a staged bound of 18 s at p ≥ 5.

**Done when:** Table 1 is filled from real measurements, and all 18 single runs (3 sizes × 2 files × p = 2, 4, 8) pass the checker.

**Milestone:** this is the proposal's minimum viable scope, if you run both files at p = 8. Commit and tag it.

## Step 9 — Experiment driver and plots

**Goal:** one command that runs all 231 runs overnight, checks each, and one more command that turns the results into Table 2 and Figures 1–3.

- [ ] Write `scripts/run_experiments.py`:

```python
import itertools, random, subprocess, shutil, csv

SIZES   = ["small", "medium", "large"]
CONFIGS = [("seq", "dep", 1)] + [(m, f, p) for (m, f) in [("A", "staged"), ("B", "dep")]
                                          for p in (2, 4, 8)]
REPS = 11                                  # 1 warm-up + 10 timed

plan = [(s, c, r) for s in SIZES for c in CONFIGS for r in range(REPS)]
random.seed(0)
random.shuffle(plan)                       # interleave configurations

for size, (mode, file, p), rep in plan:
    run_dir = fresh_project_copy()         # cp -R + uv sync, not timed
    subprocess.run(["./runner/runner", "--jobs", f"jobs/{size}_{file}.tsv",
                    "--threads", str(p), "--out", run_dir], check=True)
    ok = subprocess.run(["python", "scripts/check_run.py", ...]).returncode == 0
    append_result(size, mode, p, rep, read_makespan(run_dir), ok)
```

- [ ] Make the warm-up simple: run one unshuffled pass of every (size, config) first, mark those rows `warmup=True`, then shuffle and run the 10 timed reps. Drop warm-ups in analysis.
- [ ] Before a night run: plug in, turn Low Power Mode off, close other apps, and run `caffeinate -i python scripts/run_experiments.py` so the Mac does not sleep.
- [ ] Write `scripts/plot.py` with matplotlib:
  - **Table 2:** median makespan per size for baseline, A at p = 8, B at p = 8.
  - **Figure 1:** speedup vs p, one line per (size, A/B), with dashed lines for both limits.
  - **Figure 2:** Gantt chart of the large pipeline: one horizontal bar per job from start to end, coloured by worker, for baseline, A and B at p = 8 (`ax.barh`).
  - **Figure 3:** median per-job slowdown (parallel duration / solo duration) vs p.
- [ ] Report median and IQR (`numpy.percentile(x, [25, 50, 75])`), and keep every raw run.

**Done when:** the figures exist, every run in the results CSV is marked `ok`, and you can state for each hypothesis whether the prediction held.

**Time check:** if the full matrix will not fit, drop p = 2 and use 5 repetitions, as the proposal allows.

## Tips when you get stuck

- **One change at a time.** Build, run, check, commit. If something breaks, `git diff` shows exactly what changed.
- **Print before you debug.** Add `--verbose` that prints `[worker 3] start mypy` / `[worker 3] end mypy rc=0`. Most scheduling bugs are obvious in that log.
- **`uv run` may try to sync.** Inside job commands use `uv run --frozen --offline` (or call `.venv/bin/ruff` directly) so no job touches the network or the lock file.
- **Tests clash when run together?** That is a shared database, port, or file. Give each job its own `TMPDIR` and port range, as in Step 3, and never let two jobs write the same path.
- **Thread sanitizer.** If you suspect a race, build once with `-fsanitize=thread` and run the stress test. It slows things down but names the exact lines that race.
- **Clock confusion.** Only use `steady_clock` with one shared `t0`. Mixing clocks makes the checker report impossible orderings.
- **Stuck forever?** A worker loop that never exits means `finished` never reached N: usually a failure that did not set `failed`, or a job that never became ready because of a bad edge (Step 2's checks should catch that).

| Step | Main file(s) | Proposal week |
| --- | --- | --- |
| 0–1 | Makefile, `jobs/medium_*.tsv` | Week 1 |
| 2–4 | `jobfile.cpp`, `dag.cpp`, `spawn.cpp`, `sequential.cpp`, `runlog.cpp` | Week 1 |
| 5–7 | `check_run.py`, `parallel.cpp`, `stress.sh` | Week 1 |
| 8 | `small_*`, `large_*` job files, `model.py` | Week 2 |
| 9 | `run_experiments.py`, `plot.py` | Week 3 |
