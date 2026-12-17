// sequential.hpp: the p = 1 baseline runner.
#pragma once
#include <string>

#include "jobfile.hpp"
#include "runlog.hpp"

// Runs every job one at a time in topological order (lowest id first among
// ready jobs), stopping at the first non-zero exit code. Logs go to
// <log_dir>/<name>.log; per-job TMPDIRs go under <run_dir>/tmp. Writes no run
// log itself: the caller does that after the timer stops.
RunResult run_sequential(const Dag& dag, const std::string& project_dir,
                         const std::string& run_dir, const std::string& log_dir);
