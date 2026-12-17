// sequential.cpp: the p = 1 baseline. Every speedup is measured against this.
#include "sequential.hpp"

#include <filesystem>

#include "dag.hpp"
#include "spawn.hpp"

RunResult run_sequential(const Dag& dag, const std::string& project_dir,
                         const std::string& run_dir, const std::string& log_dir) {
    std::filesystem::create_directories(log_dir);
    std::vector<int> order = topo_order(dag);

    RunResult r;
    r.records.assign(dag.size() + 1, JobRecord{});   // slot 0 unused
    for (int id = 1; id <= dag.size(); ++id) r.records[id].id = id;

    // Everything we can prepare is done BEFORE t0; only the jobs are timed.
    Clock::time_point t0 = Clock::now();
    int64_t first_start = -1, last_end = 0;
    r.ok = true;

    for (int id : order) {
        const Job& j = dag.job(id);
        std::vector<std::string> env = job_env(j, run_dir);   // creates TMPDIR

        JobRecord& rec = r.records[id];
        rec.start_ns = now_ns(t0);
        rec.exit_code = run_job(j, project_dir, log_dir + "/" + j.name + ".log", env);
        rec.end_ns = now_ns(t0);

        if (first_start < 0) first_start = rec.start_ns;
        last_end = rec.end_ns;
        // Topological order guarantees every prerequisite already finished,
        // so no dependency check is needed here.
        if (rec.exit_code != 0) { r.ok = false; break; }   // failure: start nothing new
    }
    r.makespan_ns = last_end - (first_start < 0 ? 0 : first_start);
    return r;
}
