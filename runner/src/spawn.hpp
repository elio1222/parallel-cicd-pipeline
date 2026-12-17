// spawn.hpp: run one job as a child process.
#pragma once
#include <string>
#include <vector>

#include "jobfile.hpp"

// Per-job environment entries ("KEY=value") that keep parallel jobs from
// sharing writable state: own TMPDIR (created here), one Rayon thread, fixed
// hash seed. (COVERAGE_FILE comes from the job file itself.) `run_dir` must be an absolute path.
std::vector<std::string> job_env(const Job& j, const std::string& run_dir);

// Runs `j.command` with `sh -c` inside `project_dir`, stdout+stderr -> log_path,
// stdin from /dev/null. Waits for it and returns the exit code
// (128 + signal if killed, 127 if it could not be started).
// Uses posix_spawn, never fork: fork in a multithreaded program copies only the
// calling thread and can deadlock on locks that other threads hold.
// Thread-safe: touches no shared state, so workers may call it with no lock held.
int run_job(const Job& j, const std::string& project_dir, const std::string& log_path,
            const std::vector<std::string>& extra_env);
