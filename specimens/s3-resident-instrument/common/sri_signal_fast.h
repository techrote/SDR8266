#ifndef SRI_SIGNAL_FAST_H
#define SRI_SIGNAL_FAST_H
#include "sri_signal.h"

/* Exact IQ8 quantization of the analytic EVENT/MULTITONE source without
 * trigonometry or floating arithmetic in the per-sample service loop.
 * Each component is a fixed periodic carrier plus monotonic 16-bit noise.
 * At most three code transitions span that two-code-wide noise interval. */
typedef struct {
    uint32_t threshold[3]; /* 0..65536; sentinel65536 is never crossed */
    int16_t first_code;
} sri_signal_quantizer;
typedef struct {
    sri_signal_quantizer table[2][25][2];
    sri_signal_kind kind;
    bool initialized;
} sri_signal_fast;

/* Unsupported kind/null returns false without replacing an existing source.
 * Byte identity is qualified with the pinned ordinary floating-point flags;
 * fast-math reassociation is not part of the admission contract. */
bool sri_signal_fast_init(sri_signal_fast *source,sri_signal_kind kind);
bool sri_signal_fast_generate(const sri_signal_fast *source,uint32_t seed,
    uint32_t rate,uint64_t first,sri_iq8 *out,unsigned count);
#endif
