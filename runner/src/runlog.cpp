// runlog.cpp: writes the CSV and summary for one run.
#include "runlog.hpp"

#include <cstdio>
#include <filesystem>
#include <stdexcept>

void write_run_log(const std::string& out_dir, const Dag& dag, const RunResult& r) {
    std::filesystem::create_directories(out_dir);

    std::FILE* f = std::fopen((out_dir + "/jobs.csv").c_str(), "w");
    if (!f) throw std::runtime_error("cannot write " + out_dir + "/jobs.csv");
    std::fprintf(f, "job_id,name,worker,start_ns,end_ns,exit_code,duration_s\n");
    for (int id = 1; id <= dag.size(); ++id) {
        const JobRecord& rec = r.records[id];
        if (rec.exit_code == -1) continue;   // never started (an earlier job failed)
        std::fprintf(f, "%d,%s,%d,%lld,%lld,%d,%.3f\n", id, dag.job(id).name.c_str(), rec.worker,
                     (long long)rec.start_ns, (long long)rec.end_ns, rec.exit_code,
                     (rec.end_ns - rec.start_ns) / 1e9);
    }
    std::fclose(f);

    f = std::fopen((out_dir + "/summary.txt").c_str(), "w");
    if (!f) throw std::runtime_error("cannot write " + out_dir + "/summary.txt");
    std::fprintf(f, "makespan_ns=%lld\nmakespan_s=%.3f\nstatus=%s\n", (long long)r.makespan_ns,
                 r.makespan_ns / 1e9, r.ok ? "ok" : "failed");
    std::fclose(f);
}
