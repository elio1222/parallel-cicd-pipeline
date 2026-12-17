// dag.hpp: ordering of a loaded job DAG.
#pragma once
#include <vector>
#include "jobfile.hpp"

// Kahn's topological sort. Returns FILE IDS in a valid order (ties go to the
// lowest id). Throws std::runtime_error if the graph has a cycle.
std::vector<int> topo_order(const Dag& d);
