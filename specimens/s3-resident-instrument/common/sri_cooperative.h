/* Small bounded IRAM-capable observation engine. No RF, transport or allocator. */
#ifndef SRI_COOPERATIVE_H
#define SRI_COOPERATIVE_H
#include "sri_atomic.h"
#include "sri_types.h"
#ifdef ESP_PLATFORM
#include "esp_attr.h"
#define SRI_COOP_HOT IRAM_ATTR
#else
#define SRI_COOP_HOT
#endif
#define SRI_COOP_SLOTS 2u
#define SRI_COOP_MAX_PAIRS 512u
#define SRI_COOP_SLICE_PAIRS 32u
typedef struct {
    uint64_t first_index;
    uint16_t count, original_flags;
    sri_iq8 samples[SRI_COOP_MAX_PAIRS];
} sri_coop_slot;
typedef struct {
    uint64_t offered_frames, offered_samples, accepted_frames, accepted_samples;
    uint64_t refused_frames, refused_samples, invalid_frames;
    uint64_t source_index_gaps, source_missing_samples, acquisition_gap_flags, raw_drop_flags;
    uint64_t next_index;
    uint32_t high_water_blocks;
    bool started;
} sri_coop_producer;
typedef struct {
    uint64_t frames, samples, first_index, end_index, index_gaps, missing_samples;
    int64_t sum_i, sum_q;
    uint64_t sum_power, clipped_components, slices;
    uint32_t peak_power;
    uint16_t position;
    bool started;
} sri_coop_consumer;
typedef struct {
    sri_atomic_u32 head, tail, enabled;
    uint32_t generation;
    sri_coop_slot slots[SRI_COOP_SLOTS];
    sri_coop_producer producer; /* only ingress core writes during run */
    sri_coop_consumer consumer; /* only service core writes during run */
} sri_cooperative;
/* Caller owns internal memory and must quiesce both cores before begin/finish.
 * The small fixed queue preserves source data on refusal and marks precise loss;
 * original upstream raw-export flags are separately retained as observations. */
bool sri_coop_begin(sri_cooperative *,uint32_t generation);
SRI_COOP_HOT bool sri_coop_offer(sri_cooperative *,uint64_t first_index,
                                  const int8_t *interleaved,uint16_t count,
                                  uint16_t original_iqs_flags);
SRI_COOP_HOT unsigned sri_coop_service(sri_cooperative *,unsigned max_pairs);
SRI_COOP_HOT uint32_t sri_coop_pending(const sri_cooperative *);
void sri_coop_finish(sri_cooperative *); /* producer already stopped; bounded drain */
bool sri_coop_accounting_valid(const sri_cooperative *); /* quiescent only */
#endif
