#ifndef SRI_DSP_BENCHMARK_H
#define SRI_DSP_BENCHMARK_H
#include <stdbool.h>
/* DIAGNOSTIC only. Finite, generated, radio-disabled target workload.
 * Call before graph initialization with DSP tasks stopped and ESP-DSP unowned.
 * Emits SRI_BENCH JSON lines; success requires independent numerical witnesses.
 * Compilation does not constitute execution of this function. */
bool sri_dsp_benchmark_run(void);
#endif
