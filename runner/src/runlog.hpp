// runlog.hpp: the one clock, the per-job record, and the run-log writer.
#pragma once
#include <chrono>
#include <cstdint>
#include <string>
#include <vector>

#include "jobfile.hpp"

// ONE clock for the whole program: monotonic, never jumps. Every timestamp is
// nanoseconds since a single shared t0, so start/end times are comparable.
using Clock = std::chrono::steady_clock;
inline int64_t now_ns(Clock::time_point t0) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - t0).count();
}

struct JobRecord {
    int id = 0;               // file id
    int worker = 0;           // which worker ran it (0 for the sequential runner)
    int64_t start_ns = 0, end_ns = 0;
    int exit_code = -1;       // -1 = never ran
};

struct RunResult {
    std::vector<JobRecord> records;   // indexed by FILE id, slot 0 unused
    int64_t makespan_ns = 0;          // first job start -> last job end
    bool ok = false;                  // every job ran and exited 0
};

// Writes <out_dir>/jobs.csv (header job_id,name,worker,start_ns,end_ns,exit_code,duration_s,
// one row per job that ran) and <out_dir>/summary.txt (makespan_ns, makespan_s, status).
// Call only AFTER the run: file writing must stay outside the timed region.
void write_run_log(const std::string& out_dir, const Dag& dag, const RunResult& r);
