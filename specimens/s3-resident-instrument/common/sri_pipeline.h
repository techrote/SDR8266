#ifndef SRI_PIPELINE_H
#define SRI_PIPELINE_H
#include "sri_types.h"
#include "sri_atomic.h"

#define SRI_ACQ_MAX_SLOTS 256u
#define SRI_ACQ_MAX_PAIRS 512u

typedef struct { sri_sample_meta meta; sri_iq8 *samples; } sri_sample_slot;
typedef struct { uint32_t generation, cursor; } sri_lease;
typedef struct {
    uint64_t offered_blocks, published_blocks, refused_full, refused_metadata;
    uint64_t offered_samples, published_samples, dropped_samples, copied_bytes;
    uint64_t explicit_discontinuities, producer_cancels;
    uint32_t high_water_blocks;
    uint64_t occupancy_histogram[10]; /* 0,1,2,3..4,5..8,...129..256 blocks */
} sri_acq_producer_stats;
typedef struct {
    uint64_t consumed_blocks, consumed_samples, stale_releases;
} sri_acq_consumer_stats;
typedef struct {
    sri_sample_slot *slots;
    uint32_t capacity, block_pairs, generation;
    sri_atomic_u32 head, tail;
    bool producer_borrowed, consumer_borrowed;
    bool have_identity, gap_pending, ended;
    uint64_t next_index;
    uint32_t epoch, config_id, sample_rate_hz;
    uint16_t source_flags;
    sri_acq_producer_stats producer;
    sri_acq_consumer_stats consumer;
} sri_acq_queue;

/* Caller allocates each distinct sample array with at least block_pairs pairs.
 * Capacity must be a power of two; publication counters wrap modulo 2^32.
 * Exactly one producer and one consumer; no ISR claims. init/reset requires
 * both owners stopped and all leases returned. A generation must not be reused
 * while a stale caller may still exist. */
bool sri_acq_init(sri_acq_queue *q, sri_sample_slot *slots, uint32_t capacity,
                  uint32_t block_pairs, uint32_t generation);
uint32_t sri_acq_occupancy(const sri_acq_queue *q);
/* A failed borrow does not account a source loss: note_drop must be used when
 * an actual incoming block cannot wait. Returns a writable, exclusively owned
 * destination; fill samples then commit. */
sri_iq8 *sri_acq_borrow(sri_acq_queue *q, uint32_t generation, sri_lease *lease);
bool sri_acq_commit(sri_acq_queue *q, sri_lease lease, const sri_sample_meta *meta);
bool sri_acq_cancel(sri_acq_queue *q, sri_lease lease);
/* Convenience copy adapter. Every admitted offer is accounted exactly once.
 * Queue-full loss advances source identity and marks the next delivered block. */
bool sri_acq_offer(sri_acq_queue *q, const sri_sample_meta *meta, const sri_iq8 *x);
bool sri_acq_note_drop(sri_acq_queue *q, const sri_sample_meta *meta);
const sri_sample_slot *sri_acq_peek(sri_acq_queue *q, uint32_t generation, sri_lease *lease);
bool sri_acq_release(sri_acq_queue *q, sri_lease lease);
/* Quiescent invariant. No producer/consumer may run concurrently with this
 * function or direct reads of the statistic fields. */
bool sri_acq_accounting_valid(const sri_acq_queue *q);
#endif
