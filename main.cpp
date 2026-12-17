#include <cstdio>
#include <omp.h>
#include <iostream>

int main() {
    #pragma omp parallel num_threads(4)
    {
        std::printf("hello from thread %d of %d\n",
                    omp_get_thread_num(), omp_get_num_threads());
                    std::cout << "hello world!" << std::endl;
    }
}