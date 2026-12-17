// parallel.cpp: the only truly parallel code in the project, so it is kept small.
//
// Idea: every job counts its unfinished prerequisites (remaining[]). When a job
// ends, each child's count drops by one; a child that reaches 0 joins the ready
// queue. p workers loop: take a ready job, run it, report it done.
#include "parallel.hpp"

#include <omp.h>
#include <pthread/qos.h>

#include <chrono>
#include <deque>
#include <exception>
#include <filesystem>
#include <thread>

#include "spawn.hpp"

RunResult run_parallel(const Dag& dag, int p, const std::string& project_dir,
                       const std::string& run_dir, const std::string& log_dir) {
    std::filesystem::create_directories(log_dir);
    const int N = dag.size();

    RunResult r;
    r.records.assign(N + 1, JobRecord{});   // slot 0 unused
    for (int id = 1; id <= N; ++id) r.records[id].id = id;

    // ---- shared state: ALL of it is guarded by `lock` ----
    std::vector<int> remaining(N + 1);
    std::deque<int> ready;   // FIFO by when a job became ready; seeded in id order
    for (int id = 1; id <= N; ++id) {
        remaining[id] = dag.indegree_of(id);
        if (remaining[id] == 0) ready.push_back(id);
    }
    int finished = 0;        // jobs that have ended (ok or failed)
    bool failed = false;
    omp_lock_t lock;
    omp_init_lock(&lock);

    Clock::time_point t0 = Clock::now();   // the one shared clock origin

    #pragma omp parallel num_threads(p)
    {
        // macOS cannot pin threads to cores; ask for the performance cores instead.
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED, 0);
        const int me = omp_get_thread_num();

        while (true) {
            // ---- take a job (lock held only for this short part) ----
            omp_set_lock(&lock);
            if (failed || finished == N) { omp_unset_lock(&lock); break; }
            if (ready.empty()) {
                // Nothing ready, but other workers are still running jobs that
                // may unlock more. Release the lock (or they could never report
                // done) and look again in 1 ms.
                omp_unset_lock(&lock);
                std::this_thread::sleep_for(std::chrono::milliseconds(1));
                continue;
            }
            int v = ready.front();
            ready.pop_front();
            omp_unset_lock(&lock);

            // ---- run the job: NO lock held, so other workers run at the same time ----
            // rec is written without the lock: only the one worker that popped v ever
            // touches records[v]. The end of the parallel region makes it visible to main.
            JobRecord& rec = r.records[v];
            const Job& j = dag.job(v);
            rec.worker = me;
            rec.start_ns = now_ns(t0);
            int code;
            try {
                std::vector<std::string> env = job_env(j, run_dir);   // creates TMPDIR
                code = run_job(j, project_dir, log_dir + "/" + j.name + ".log", env);
            } catch (const std::exception&) {
                code = 126;   // could not even set the job up: count as a failure
            }
            rec.end_ns = now_ns(t0);
            rec.exit_code = code;

            // ---- report done: unlock children. Must be under the lock, or two workers
            // finishing parents of the same child could both see a stale count. ----
            omp_set_lock(&lock);
            finished += 1;
            if (code != 0) {
                failed = true;   // start nothing new
            } else {
                for (int w : dag.children_of(v))
                    if (--remaining[w] == 0) ready.push_back(w);
            }
            omp_unset_lock(&lock);
        }
    }
    omp_destroy_lock(&lock);

    // Makespan: first job start to last job end, over the jobs that ran.
    int64_t first_start = -1, last_end = 0;
    for (int id = 1; id <= N; ++id) {
        const JobRecord& rec = r.records[id];
        if (rec.exit_code == -1) continue;
        if (first_start < 0 || rec.start_ns < first_start) first_start = rec.start_ns;
        if (rec.end_ns > last_end) last_end = rec.end_ns;
    }
    r.makespan_ns = last_end - (first_start < 0 ? 0 : first_start);
    r.ok = !failed && finished == N;
    return r;
}
