#ifndef SRI_TASKS_H
#define SRI_TASKS_H
#include "../common/sri_pipeline.h"
#include "../common/sri_wire.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"

typedef enum { SRI_MEMORY_INTERNAL=0, SRI_MEMORY_PSRAM=1, SRI_MEMORY_HYBRID=2 } sri_memory_profile;
typedef enum {
    SRI_RUN_PASS=0, SRI_RUN_ACCOUNTED_LOSS, SRI_RUN_SOURCE_FAILED,
    SRI_RUN_PROCESS_FAILED, SRI_RUN_EXPORT_INCOMPLETE, SRI_RUN_DEADLINE,
    SRI_RUN_ALLOCATION_REFUSED, SRI_RUN_CONFIG_REFUSED, SRI_RUN_TASK_REFUSED,
    SRI_RUN_STUCK_HELD
} sri_run_status;

typedef struct {
    uint32_t generation, epoch, config_id, sample_rate_hz;
    uint16_t source_flags, block_pairs, pool_slots, internal_slots;
    uint64_t first_index, total_samples;
    sri_memory_profile memory;
    bool concurrent, paced;
    uint8_t acquisition_core, processing_core, export_core;
    uint8_t acquisition_priority, processing_priority, export_priority;
    uint32_t acquisition_stack_bytes, processing_stack_bytes, export_stack_bytes;
    uint32_t source_yield_every, processing_yield_every, export_budget_bytes, drain_timeout_ms, max_wall_ms;
    uint32_t event_capacity, summary_capacity, raw_capacity;
    uint32_t min_internal_free, min_largest_internal;
    uint32_t fail_allocation_number; /* 0 disables injection, otherwise one-based */
} sri_tasks_config;

typedef struct {
    void *source_context, *process_context, *transport_context;
    /* Fill exactly meta->count pairs. Identity may be changed for an archived
     * boundary, but generation and source label must match the configured run.
     * Every callback must be finite and must not retain borrowed pointers.
     * A false reply has unknown partial sample contents and is counted as a
     * callback failure, never as a completed generated block. A true reply
     * with wrong count/generation/source label is an invalid reply. Completed
     * blocks rejected by queue identity checks are generated-but-rejected. */
    bool (*generate)(void *context, sri_sample_meta *meta, sri_iq8 *destination);
    bool (*process)(void *context, const sri_sample_meta *meta, const sri_iq8 *samples);
    /* Idempotent; return false while a bounded tail awaits export capacity. */
    bool (*finish)(void *context);
    sri_transport_write write; /* nonblocking prefix write, 0 means backpressure */
} sri_tasks_ops;

typedef struct {
    uint64_t count, sum_us;
    uint32_t max_us, bins[32]; /* bucket 0: 0..1 us; k: (2^(k-1),2^k] */
} sri_latency_histogram;

typedef struct {
    sri_run_status status;
    bool completed, accounting_valid, cleanup_safe, finish_complete;
    /* processed counts fully successful feeds. A failing feed's entire block
     * is discarded here even if an earlier graph stage already emitted data;
     * these are disjoint block outcomes, not a claim of untouched samples. */
    uint64_t wall_us, generated_samples, processed_samples, discarded_samples;
    uint64_t generated_blocks, source_calls, source_callback_failures, source_invalid_replies;
    uint64_t source_rejected_blocks, source_rejected_samples;
    uint64_t process_failures, finish_calls, finish_us, export_invalid_records;
    uint32_t acquisition_pending_blocks, export_pending_bytes[SRI_LANE_COUNT];
    uint64_t acquisition_pending_samples; /* exact quiescent slot sum */
    uint64_t export_pending_records[SRI_LANE_COUNT];
    uint32_t allocation_calls, allocated_internal_bytes, allocated_psram_bytes;
    uint32_t psram_physical_bytes;
    size_t initial_internal_free, initial_psram_free, initial_internal_largest;
    size_t admitted_internal_free, admitted_internal_largest;
    size_t minimum_internal_free_since_boot, minimum_psram_free_since_boot;
    size_t free_internal_after_cleanup, free_psram_after_cleanup;
    uint32_t task_stack_min_free_bytes[3];
    sri_latency_histogram generation_time, processing_time, queue_residence, source_lateness;
    sri_acq_producer_stats acquisition_producer;
    sri_acq_consumer_stats acquisition_consumer;
    sri_export_producer_stats export_producer[SRI_LANE_COUNT];
    sri_export_consumer_stats export_consumer[SRI_LANE_COUNT];
} sri_tasks_report;

/* Stable address: graph sink may refer to &context->export_queue before run.
 * Zero-initialize once. Do not move or destroy while running or STUCK_HELD.
 * All storage is admitted before the worker start gate opens. No Wi-Fi/PHY
 * initialization, flash operation, driver installation or RF path exists here. */
typedef struct {
    sri_acq_queue acquisition;
    sri_export export_queue;
    sri_tasks_config config;
    sri_tasks_ops ops;
    bool running;
    sri_atomic_u32 start_gate, stop, source_done, processor_done, exporter_done;
    TaskHandle_t tasks[3];
    StaticTask_t task_controls[3];
    StackType_t *stacks[3];
    EventGroupHandle_t events;
    StaticEventGroup_t event_storage;
    sri_sample_slot *slots;
    uint64_t *enqueue_us;
    sri_iq8 *discard_buffer;
    uint8_t *lane_memory[SRI_LANE_COUNT];
    uint64_t start_us, source_end_us;
    uint64_t generated_samples, processed_samples, discarded_samples, generated_blocks;
    uint64_t source_calls, source_callback_failures, source_invalid_replies;
    uint64_t source_rejected_blocks, source_rejected_samples;
    uint64_t process_failures, finish_calls, finish_us;
    bool source_failed, process_failed, finish_complete, export_timed_out, deadline;
    uint32_t allocation_calls, allocated_internal_bytes, allocated_psram_bytes;
    uint32_t task_stack_min_free_bytes[3];
    sri_latency_histogram generation_time, processing_time, queue_residence, source_lateness;
} sri_tasks_context;

void sri_tasks_defaults(sri_tasks_config *config);
const char *sri_run_status_name(sri_run_status status);
void sri_latency_add(sri_latency_histogram *histogram, uint64_t microseconds);
/* Quantiles are histogram upper bounds, not exact quantiles. UINT32_MAX is
 * the overflow bucket. The maximum is retained separately and exactly up to
 * UINT32_MAX microseconds. */
uint32_t sri_latency_quantile_upper(const sri_latency_histogram *histogram, unsigned permille);
/* Return true when the finite run quiesced and accounting reconciles. Inspect
 * report.status for losses, deadline, failed processing or incomplete export.
 * STUCK_HELD leaves storage alive and refuses a restart; the caller must keep
 * its graph/context alive because an external callback did not return. */
bool sri_tasks_run(sri_tasks_context *context, const sri_tasks_config *config,
                   const sri_tasks_ops *ops, sri_tasks_report *report);
#endif
