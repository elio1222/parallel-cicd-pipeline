CXXFLAGS ?= -std=c++20 -O2 -Wall -Wextra -fopenmp
LDFLAGS  ?= -fopenmp

# Homebrew GCC: Apple clang (/usr/bin/g++) has no -fopenmp support.
# make's built-in CXX is "c++" (Apple clang), so replace it unless overridden,
# e.g. `make CXX=g++-17`.
ifeq ($(origin CXX),default)
CXX := g++-16
endif

TARGET := build/runner
SRCS   := $(wildcard src/*.cpp)
HDRS   := $(wildcard src/*.hpp)

.PHONY: all debug tsan clean omp-check

all: $(TARGET)

$(TARGET): $(SRCS) $(HDRS)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(SRCS) -o $@ $(LDFLAGS)

# AddressSanitizer + UBSan build.
debug: CXXFLAGS := -std=c++20 -O0 -g -Wall -Wextra -fopenmp -fsanitize=address,undefined
debug: LDFLAGS  := -fopenmp -fsanitize=address,undefined
debug: clean $(TARGET)

# ThreadSanitizer build, for hunting races in the scheduler (Phase 7).
tsan: CXXFLAGS := -std=c++20 -O1 -g -Wall -Wextra -fopenmp -fsanitize=thread
tsan: LDFLAGS  := -fopenmp -fsanitize=thread
tsan: clean $(TARGET)

# Quick sanity check that OpenMP compiles and runs.
omp-check:
	@mkdir -p build
	@printf '#include <omp.h>\n#include <cstdio>\nint main(){\n#pragma omp parallel\n{\n#pragma omp critical\nstd::printf("thread %%d of %%d\\n", omp_get_thread_num(), omp_get_num_threads());\n}\n}\n' > build/omp_check.cpp
	$(CXX) -std=c++20 -fopenmp build/omp_check.cpp -o build/omp_check && OMP_NUM_THREADS=4 build/omp_check

clean:
	rm -rf build
