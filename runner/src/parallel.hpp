// parallel.hpp: the OpenMP scheduler (p >= 1 workers pulling from one shared queue).
#pragma once
#include <string>

#include "jobfile.hpp"
#include "runlog.hpp"

// Same contract as run_sequential, but with p worker threads. A job runs only
// after all its prerequisites finished; at most p jobs run at once. On the first
// failure no NEW job starts (running jobs finish). Jobs that never ran keep
// exit_code -1.
RunResult run_parallel(const Dag& dag, int p, const std::string& project_dir,
                       const std::string& run_dir, const std::string& log_dir);
