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
```

This prints the jobs, what each one unlocks, and a valid order. It doesn't run anything yet.

To check that a job can run as a child process:

```
./runner/build/runner --jobs tests/dags/spawn.tsv --spawn-test --out tmp/spawn
```

This runs three tiny jobs (`echo`, `exit 3`, `sleep`) and prints each exit code. Output goes to a log file per job.

## Status

- [x] Job files for three sizes (small, medium, large) and both styles (staged, dependency)
- [x] Job file parser and dependency graph, with cycle and missing-prerequisite detection (Phase 2)
- [x] Run a job as a child process, with its own temp dir and log file (Phase 3)
- [ ] Sequential baseline (Phase 4)
- [ ] Correctness checker (Phase 5)
- [ ] Parallel scheduler (Phase 6)
- [ ] Runner stress tests (Phase 7)
- [ ] Measurements for all sizes (Phase 8)
- [ ] Full experiment and plots (Phase 9)

Details: `docs/CODING-PLAN.md`. Proposal: `test02.pdf`.
