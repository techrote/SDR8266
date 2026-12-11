#ifndef SRI_TYPES_H
#define SRI_TYPES_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* The acquired bytes remain signed IQ8. Processing never overwrites the source. */
typedef struct { int8_t i, q; } sri_iq8;
enum {
    SRI_FLAG_GAP_BEFORE = 1u,
    SRI_FLAG_END_EPOCH = 2u,
    SRI_FLAG_SYNTHETIC = 4u,
    SRI_FLAG_REPLAY = 8u,
    SRI_FLAG_PHYSICAL = 16u,
    SRI_FLAG_INCOMPLETE = 32u
};
#define SRI_SOURCE_FLAGS (SRI_FLAG_SYNTHETIC | SRI_FLAG_REPLAY | SRI_FLAG_PHYSICAL)
typedef struct {
    uint64_t first_index;
    uint64_t timestamp_us; /* SYNTHETIC: nominal time, including origin zero;
                           * REPLAY/PHYSICAL: source-clock observation, zero unknown. */
    uint32_t generation;   /* lifecycle fence; restart only after both owners stop */
    uint32_t epoch;        /* contiguous acquisition segment */
    uint32_t config_id;    /* reproducible configuration identity */
    uint32_t sample_rate_hz; /* workload nominal unless physically measured */
    uint16_t count;
    uint16_t flags;
} sri_sample_meta;

/* Exactly one source label. Physical provenance is not calibration. */
static inline bool sri_source_flag_valid(uint16_t flags) {
    unsigned v = flags & SRI_SOURCE_FLAGS;
    return v != 0 && (v & (v - 1u)) == 0;
}
#endif
