// jobfile.hpp: the job data model and the job-file loader.
#pragma once
#include <string>
#include <vector>

struct Job {
    int id;                      // FILE id, 1..N
    std::string name, command;
    std::vector<int> prereqs;    // file ids this job waits for
};

// Everything outside jobfile.cpp talks in FILE IDS (1..N). The "id - 1" offset
// lives only inside this struct and in load_jobs, so no other code writes "-1".
struct Dag {
    int size() const { return (int)jobs_.size(); }                                   // N
    const Job& job(int id) const { return jobs_[id - 1]; }
    const std::vector<int>& children_of(int id) const { return children_[id - 1]; } // ids waiting on id
    int indegree_of(int id) const { return indegree_[id - 1]; }                      // number of prereqs

    // Filled by load_jobs, stored at index id - 1.
    std::vector<Job> jobs_;
    std::vector<std::vector<int>> children_;   // holds child ids, not indexes
    std::vector<int> indegree_;
};

// Reads a tab-separated job file: id, name, prereqs, command.
// Blank lines and lines starting with '#' are skipped. Throws std::runtime_error
// (message includes the line number) on any malformed line or invalid prereq.
Dag load_jobs(const std::string& path);
