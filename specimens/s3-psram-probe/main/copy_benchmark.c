#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_async_memcpy.h"
#include "esp_cpu.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_memory_utils.h"
#include "esp_psram.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "sdkconfig.h"
#if defined(PSRAM_COPY_BENCH_GDMA_DIAG) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS) || \
    defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET)
#include "esp_async_memcpy_debug.h"
#endif
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#if defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_STRIDE_ROTATION_1084_1085_CONTROL)
#define V420_STRIDE_ROTATION_CONTROL 1
#endif

#if (defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL) || \
     defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)) && \
    !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
// Reuse v4.17's runtime-shift implementation. v4.18/v4.19 select their
// allowed offsets while sharing the fixed +117-byte allocation reserve.
#define PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL 1
#endif

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL) && \
    !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL)
#define PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL 1
#endif

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL) && \
    !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL)
#define PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL 1
#endif

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL) && \
    !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL)
#define PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL 1
#endif

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) && \
    !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
#define PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL 1
#endif

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) && \
    !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL)
#define PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL 1
#endif

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) && \
    !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
#define PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL 1
#endif

#define FULL_FRAME_COUNT 1098u
#define FRAME_BYTES 1052u
#define LAST_FRAME_BYTES 908u
#define DESTINATION_PERMUTATION_FACTOR 7u
#define DESTINATION_PERMUTATION_INVERSE 157u
#define TOTAL_BYTES (FULL_FRAME_COUNT * FRAME_BYTES + LAST_FRAME_BYTES)
#define FRAMES_PER_BATCH 8u
#define BATCH_BYTES (FRAMES_PER_BATCH * FRAME_BYTES)
#define BATCH_COUNT (FULL_FRAME_COUNT / FRAMES_PER_BATCH)
#define TAIL_FULL_FRAMES (FULL_FRAME_COUNT % FRAMES_PER_BATCH)
#define TAIL_BYTES (TAIL_FULL_FRAMES * FRAME_BYTES + LAST_FRAME_BYTES)
#define SOURCE_PERIOD (8u * BATCH_BYTES)
#define TRIALS 12u
#define FRAME_REPEAT_TRIALS 2u
#define FRAME_PERMUTE_TRIALS 2u
#define FRAME_REINSTALL_TRIALS 2u
#define FRAME_BACKLOG2_TRIALS 4u
#define FRAME_BACKLOG1_TRIALS 4u
#define ALIGNMENT_PROBE_COPY_BYTES 1024u
#define ALIGNMENT_PROBE_RING_SLOTS 32u
#define ALIGNMENT_PROBE_RING_BYTES (ALIGNMENT_PROBE_RING_SLOTS * ALIGNMENT_PROBE_COPY_BYTES)
#define ALIGNMENT_PROBE_OPERATIONS 2048u
#define ALIGNMENT_PROBE_SOURCE_SLOTS (((SOURCE_PERIOD - ALIGNMENT_PROBE_COPY_BYTES) / 32u) + 1u)
#define ALIGNMENT_PROBE_TOTAL_BYTES (ALIGNMENT_PROBE_OPERATIONS * ALIGNMENT_PROBE_COPY_BYTES)
#define ALIGNED_DESTINATION_FRAME_STRIDE 1056u
#define ALIGNED_DESTINATION_BYTES (FULL_FRAME_COUNT * ALIGNED_DESTINATION_FRAME_STRIDE + LAST_FRAME_BYTES)
#define PHASECYCLE_GAP_DESTINATION_STRIDE 1084u
#define PHASECYCLE_GAP_DESTINATION_BYTES (FULL_FRAME_COUNT * PHASECYCLE_GAP_DESTINATION_STRIDE + LAST_FRAME_BYTES)
#define V420_PHASECYCLE_GAP_MAX_DESTINATION_STRIDE 1085u
#define V420_PHASECYCLE_GAP_MAX_DESTINATION_BYTES (FULL_FRAME_COUNT * V420_PHASECYCLE_GAP_MAX_DESTINATION_STRIDE + LAST_FRAME_BYTES)
#define PHASECYCLE_GAP_ROTATE1_DESTINATION_STRIDE PHASECYCLE_GAP_DESTINATION_STRIDE
#define PHASECYCLE_GAP_ROTATE1_DESTINATION_BYTES PHASECYCLE_GAP_DESTINATION_BYTES
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL
#define EXTENDED_EPOCH_OPERATIONS 5920u
#define MAX_OPS 6144u
#else
#define MAX_OPS ALIGNMENT_PROBE_OPERATIONS
#endif
#define GUARD_BYTES 32u
#define PHASE28_DESTINATION_OFFSET 28u
#define PHASE28_DESTINATION_PREFIX_BYTES (GUARD_BYTES + PHASE28_DESTINATION_OFFSET)
#define PHASECYCLE_GAP_ORIGIN4_SHIFT 4u
#define PHASECYCLE_GAP_ORIGIN8_SHIFT 8u
#define PHASECYCLE_GAP_ORIGIN24_SHIFT 24u
#define PHASECYCLE_GAP_ORIGIN24_REINSTALL_SHIFT PHASECYCLE_GAP_ORIGIN24_SHIFT
#define PHASECYCLE_GAP_ORIGIN24_REINSTALL_EACH_SHIFT PHASECYCLE_GAP_ORIGIN24_SHIFT
#define PHASECYCLE_GAP_ORIGIN4_PREFIX_BYTES (GUARD_BYTES + PHASECYCLE_GAP_ORIGIN4_SHIFT)
#define PHASECYCLE_GAP_ORIGIN8_PREFIX_BYTES (GUARD_BYTES + PHASECYCLE_GAP_ORIGIN8_SHIFT)
#define HEAP_SAMPLE_INTERVAL 128u
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL
#define MAX_HEAP_SAMPLES 50u
#else
#define MAX_HEAP_SAMPLES 20u
#endif

_Static_assert(TOTAL_BYTES == 1156004u, "spool byte count changed");
_Static_assert(BATCH_BYTES == 8416u && (BATCH_BYTES % 32u) == 0u,
               "eight-frame DMA burst alignment changed");
_Static_assert((FRAME_BYTES % 32u) == 28u, "frame alignment characterization changed");
_Static_assert(BATCH_COUNT == 137u && TAIL_BYTES == 3012u,
               "batched DMA tail characterization changed");
_Static_assert(ALIGNMENT_PROBE_RING_BYTES == 32768u && ALIGNMENT_PROBE_OPERATIONS > 1756u,
               "aligned PSRAM isolation profile changed");
_Static_assert(ALIGNMENT_PROBE_SOURCE_SLOTS == 2073u,
               "aligned PSRAM source-window count changed");
_Static_assert((ALIGNED_DESTINATION_FRAME_STRIDE % 32u) == 0u &&
               ALIGNED_DESTINATION_BYTES == 1160396u,
               "aligned destination-phase workload geometry changed");
_Static_assert(PHASECYCLE_GAP_DESTINATION_STRIDE == FRAME_BYTES + 32u &&
               (PHASECYCLE_GAP_DESTINATION_STRIDE % 32u) == (FRAME_BYTES % 32u) &&
               PHASECYCLE_GAP_DESTINATION_BYTES == 1191140u,
               "phase-cycling 32-byte-gap destination geometry changed");
_Static_assert(V420_PHASECYCLE_GAP_MAX_DESTINATION_STRIDE == FRAME_BYTES + 33u &&
               V420_PHASECYCLE_GAP_MAX_DESTINATION_BYTES == 1192238u,
               "v4.20 maximum phase-cycling destination geometry changed");
_Static_assert(CONFIG_ESP32S3_DATA_CACHE_LINE_SIZE == 32,
               "aligned PSRAM isolation profile requires 32-byte data-cache lines");
_Static_assert(CONFIG_ESP32S3_DATA_CACHE_SIZE == ALIGNMENT_PROBE_RING_BYTES,
               "aligned PSRAM destination must match the configured data-cache capacity");

typedef enum {
    COPY_MODE_CPU_BATCH,
    COPY_MODE_FRAME_REPEAT,
    COPY_MODE_FRAME_PERMUTE,
    COPY_MODE_FRAME_REINSTALL,
    COPY_MODE_FRAME_BACKLOG2,
    COPY_MODE_FRAME_BACKLOG1,
    COPY_MODE_FRAME_ALIGNED_PSRAM,
    COPY_MODE_FRAME_ALIGNED_DESTINATION_1052,
    COPY_MODE_FRAME_PHASE28_DESTINATION_1052,
    COPY_MODE_FRAME_PHASECYCLE_GAP32_1084,
    COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084,
    COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084,
    COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084,
} copy_mode_t;

static size_t phasecycle_gap_origin_shift(copy_mode_t mode)
{
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_REINSTALL_EACH_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL) || \
      defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL) || \
      defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
      defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
      defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
      defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL) || \
      defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_REINSTALL_EACH_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_REINSTALL_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN24_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN8_SHIFT : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL)
    return mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
        ? PHASECYCLE_GAP_ORIGIN4_SHIFT : 0u;
#else
    (void)mode;
    return 0u;
#endif
}

typedef struct {
    uint32_t p50;
    uint32_t p95;
    uint32_t maximum;
} cycle_stats_t;

typedef struct {
    uint32_t trial;
    uint32_t completed_operations;
    uint32_t internal_free;
    uint32_t internal_largest;
} heap_sample_t;

typedef struct {
    uint8_t *source;
    uint8_t *stage;
    uint8_t *storage;
    uint8_t *destination;
    size_t destination_capacity_bytes;
#ifdef V420_STRIDE_ROTATION_CONTROL
    size_t destination_span_bytes;
#endif
    size_t destination_prefix_bytes;
    size_t post_canary_destination_base_shift_bytes;
    async_memcpy_handle_t frame_dma;
    async_memcpy_handle_t batch_dma;
    SemaphoreHandle_t completion;
    int64_t frame_dma_reinstall_us;
    bool dma_may_be_active;
    uint32_t latency[MAX_OPS];
    uint32_t submission[MAX_OPS];
    uint32_t staging[MAX_OPS];
    int64_t frame_dma_install_us;
    int64_t batch_dma_install_us;
    size_t internal_free_after_alloc;
    size_t internal_largest_after_alloc;
    size_t psram_free_after_alloc;
    size_t psram_largest_after_alloc;
    size_t internal_free_after_dma_install;
    size_t internal_largest_after_dma_install;
    uint32_t frame_dma_backlog;
    uint32_t expected_crc;
    unsigned reset_interval_operations;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
    bool op651_prefix_mode;
    int operation_651_bias_bytes;
#endif
    uint32_t selective_reset_mask;
    uint8_t boundary_dual_reset_order;
    uint8_t boundary_dual_reset_step;
    bool boundary_internal_canary_enabled;
    bool boundary_internal_canary_completed;
    volatile uint32_t application_callbacks;
    volatile uint32_t semaphore_give_failures;
    bool collect_heap_samples;
    heap_sample_t heap_samples[MAX_HEAP_SAMPLES];
    size_t heap_sample_count;
} bench_state_t;

static size_t destination_guard_offset(const bench_state_t *state)
{
#ifdef V420_STRIDE_ROTATION_CONTROL
    return state->destination_span_bytes;
#else
    return state->destination_capacity_bytes;
#endif
}

#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL
static size_t runtime_destination_base_shift_bytes;
#endif
#ifdef V420_STRIDE_ROTATION_CONTROL
static size_t runtime_phasecycle_destination_stride_bytes = PHASECYCLE_GAP_DESTINATION_STRIDE;
static unsigned runtime_pre_boundary_destination_rotation;
static bool runtime_stride_rotation_configured;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
static int runtime_operation_651_bias_bytes;
static bool runtime_operation_651_bias_configured;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL
static bool runtime_tx_pre_unlock_fifo_capture_enabled;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL
static bool runtime_rx_done_observer_enabled;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL
static bool runtime_rx_done_pointer_capture_enabled;
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
#define OP651_HISTORY_SCHEDULE_CONTROL 1
typedef enum {
    OP651_HISTORY_UNCONFIGURED = 0,
    OP651_HISTORY_GROUPED,
    OP651_HISTORY_ALTERNATING,
    OP651_HISTORY_EARLY,
    OP651_HISTORY_LATE,
    OP651_HISTORY_HEAD,
} op651_history_order_t;

static op651_history_order_t runtime_operation_651_history_order;

static const char *operation_651_history_order_name(void)
{
    switch (runtime_operation_651_history_order) {
    case OP651_HISTORY_GROUPED:
        return "grouped";
    case OP651_HISTORY_ALTERNATING:
        return "alternating";
    case OP651_HISTORY_EARLY:
        return "early";
    case OP651_HISTORY_LATE:
        return "late";
    case OP651_HISTORY_HEAD:
        return "head";
    default:
        return "unconfigured";
    }
}

static size_t operation_651_history_extra_before_slot(size_t slot)
{
    size_t extra = 0u;
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
    const size_t first = runtime_operation_651_history_order == OP651_HISTORY_HEAD
        ? 0u : runtime_operation_651_history_order == OP651_HISTORY_EARLY ? 100u : 620u;
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
    const size_t first = 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
    const size_t first = runtime_operation_651_history_order == OP651_HISTORY_EARLY
        ? 100u : 620u;
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
    const size_t end = slot < first + 16u ? slot : first + 16u;
    for (size_t step = first; step < end; ++step) {
        if (step >= first + 8u) {
            ++extra;
        }
    }
#else
    const size_t end = slot < 636u ? slot : 636u;
    for (size_t step = 620u; step < end; ++step) {
        const bool widened = runtime_operation_651_history_order == OP651_HISTORY_GROUPED
            ? step >= 628u
            : runtime_operation_651_history_order == OP651_HISTORY_ALTERNATING &&
              ((step - 620u) & 1u) != 0u;
        if (widened) {
            ++extra;
        }
    }
#endif
    return extra;
}
#endif

typedef struct {
    uint32_t prefix_errors;
    uint32_t trailing_errors;
    uint32_t first_prefix_error;
    uint32_t first_trailing_error;
} guard_check_t;

#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL
static bool reset_selected_channel_at_boundary(bench_state_t *state,
                                                uint32_t current_start_attempt,
                                                unsigned trial, unsigned operation);
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
static bool run_boundary_internal_canary(bench_state_t *state);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL
static bool run_boundary_no_reset_checkpoint(bench_state_t *state, const char *stage,
                                             uint32_t expected_callbacks);
#endif

#ifdef PSRAM_COPY_BENCH_GDMA_DIAG
#ifdef PSRAM_COPY_BENCH_GDMA_DESCRIPTOR_OWNERSHIP_1752_CONTROL
static void print_descriptor_list_snapshot_json(
    const esp_async_memcpy_gdma_descriptor_list_snapshot_t *snapshot)
{
    printf("{\"valid\":%s,\"item_count\":%" PRIu32
           ",\"stored_item_count\":%" PRIu32 ",\"truncated\":%s"
           ",\"repeated_read_equal\":%s,\"capture_error\":%" PRId32
           ",\"read_pass\":[",
           snapshot->valid ? "true" : "false", snapshot->item_count,
           snapshot->stored_item_count, snapshot->truncated ? "true" : "false",
           snapshot->repeated_read_equal ? "true" : "false", snapshot->capture_error);
    for (size_t pass = 0; pass < 2u; ++pass) {
        printf("%s[", pass == 0u ? "" : ",");
        for (size_t item = 0; item < snapshot->stored_item_count; ++item) {
            const esp_async_memcpy_gdma_descriptor_item_snapshot_t *entry =
                &snapshot->read_pass[pass][item];
            printf("%s{\"descriptor_address\":\"0x%" PRIXPTR "\""
                   ",\"control_word\":\"0x%08" PRIX32 "\""
                   ",\"buffer_address\":\"0x%" PRIXPTR "\""
                   ",\"next_address\":\"0x%" PRIXPTR "\"}",
                   item == 0u ? "" : ",", entry->descriptor_address,
                   entry->control_word, entry->buffer_address, entry->next_address);
        }
        printf("]");
    }
    printf("]}");
}

static void print_descriptor_snapshot_json(
    const esp_async_memcpy_gdma_descriptor_snapshot_t *snapshot)
{
    printf("{\"valid\":%s,\"current_start_attempt\":%" PRIu32
           ",\"active_transaction\":%s,\"rx\":",
           snapshot->valid ? "true" : "false", snapshot->current_start_attempt,
           snapshot->active_transaction ? "true" : "false");
    print_descriptor_list_snapshot_json(&snapshot->rx);
    printf(",\"tx\":");
    print_descriptor_list_snapshot_json(&snapshot->tx);
    printf("}");
}
#endif

#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL
static void print_rx_done_pointer_records_json(
    const esp_async_memcpy_gdma_rx_done_pointer_record_t *records, uint32_t count)
{
    printf("[");
    for (uint32_t i = 0u; i < count; ++i) {
        const esp_async_memcpy_gdma_rx_done_pointer_record_t *record = &records[i];
        printf("%s{\"group_id\":%" PRIu32 ",\"pair_id\":%" PRIu32
               ",\"raw_intr_status\":\"0x%" PRIX32 "\",\"masked_intr_status\":\"0x%"
               PRIX32 "\",\"event_rx_eof_desc_addr\":\"0x%" PRIXPTR
               "\",\"in_state_raw\":\"0x%" PRIX32 "\",\"in_suc_eof_desc_addr_raw\":\"0x%"
               PRIX32 "\",\"in_dscr_raw\":\"0x%" PRIX32 "\",\"in_dscr_bf0_raw\":\"0x%"
               PRIX32 "\",\"in_dscr_bf1_raw\":\"0x%" PRIX32 "\"}",
               i == 0u ? "" : ",", record->group_id, record->pair_id,
               record->raw_intr_status, record->masked_intr_status,
               record->rx_eof_desc_addr, record->rx_state_reg_raw,
               record->rx_suc_eof_desc_addr_reg_raw, record->rx_dscr_reg_raw,
               record->rx_dscr_bf0_reg_raw, record->rx_dscr_bf1_reg_raw);
    }
    printf("]");
}

static void print_rx_done_pointer_capture_json(const esp_async_memcpy_gdma_debug_stats_t *stats)
{
    printf(",\"rx_done_pointer_capture\":{\"enabled\":%" PRIu32
           ",\"record_limit_per_attempt\":%u,\"attempt1\":{\"callback_count\":%" PRIu32
           ",\"record_count\":%" PRIu32 ",\"records\":",
           stats->rx_done_pointer_capture_enabled,
           (unsigned)ESP_ASYNC_MEMCPY_GDMA_RX_DONE_POINTER_RECORDS_PER_ATTEMPT,
           stats->rx_done_attempt1_callback_count,
           stats->rx_done_attempt1_pointer_record_count);
    print_rx_done_pointer_records_json(stats->rx_done_attempt1_pointer_records,
                                       stats->rx_done_attempt1_pointer_record_count);
    printf("},\"attempt1752\":{\"callback_count\":%" PRIu32
           ",\"record_count\":%" PRIu32 ",\"records\":",
           stats->rx_done_attempt1752_callback_count,
           stats->rx_done_attempt1752_pointer_record_count);
    print_rx_done_pointer_records_json(stats->rx_done_attempt1752_pointer_records,
                                       stats->rx_done_attempt1752_pointer_record_count);
    printf("}}");
}
#endif

static bool print_gdma_snapshot_json(async_memcpy_handle_t handle)
{
    esp_async_memcpy_gdma_debug_stats_t stats = {0};
    const esp_err_t error = esp_async_memcpy_gdma_get_debug_stats(handle, &stats);
    if (error != ESP_OK) {
        printf("\"gdma_snapshot\":{\"snapshot_error\":%" PRId32 "}", (int32_t)error);
        return false;
    }
    printf("\"gdma_snapshot\":{\"snapshot_error\":0"
           ",\"rx_normal_eof_count\":%" PRIu32
           ",\"rx_abnormal_eof_count\":%" PRIu32
           ",\"rx_descriptor_error_count\":%" PRIu32
           ",\"tx_eof_count\":%" PRIu32
           ",\"tx_descriptor_error_count\":%" PRIu32
           ",\"last_rx_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"last_tx_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"last_rx_eof_flags\":%" PRIu32
           ",\"last_rx_eof_raw_intr_status\":%" PRIu32
           ",\"last_rx_eof_masked_intr_status\":%" PRIu32
           ",\"last_rx_descriptor_error_raw_intr_status\":%" PRIu32
           ",\"last_rx_descriptor_error_masked_intr_status\":%" PRIu32
           ",\"rx_eof_descriptor_error_coincident_count\":%" PRIu32
           ",\"last_tx_eof_raw_intr_status\":%" PRIu32
           ",\"last_tx_eof_masked_intr_status\":%" PRIu32
           ",\"last_tx_descriptor_error_raw_intr_status\":%" PRIu32
           ",\"last_tx_descriptor_error_masked_intr_status\":%" PRIu32
           ",\"tx_eof_descriptor_error_coincident_count\":%" PRIu32
           ",\"rx_pending_raw_intr_status\":%" PRIu32
           ",\"rx_pending_masked_intr_status\":%" PRIu32
           ",\"tx_pending_raw_intr_status\":%" PRIu32
           ",\"tx_pending_masked_intr_status\":%" PRIu32
           ",\"rx_start_attempt_count\":%" PRIu32
           ",\"rx_start_failure_count\":%" PRIu32
           ",\"last_rx_start_result\":%" PRId32
           ",\"tx_start_attempt_count\":%" PRIu32
           ",\"tx_start_failure_count\":%" PRIu32
           ",\"last_tx_start_result\":%" PRId32
           ",\"fsm_idle_to_run_wait_cas_success_count\":%" PRIu32
           ",\"fsm_idle_to_run_wait_cas_failure_count\":%" PRIu32
           ",\"fsm_run_to_idle_wait_cas_success_count\":%" PRIu32
           ",\"fsm_run_to_idle_wait_cas_failure_count\":%" PRIu32
           ",\"fsm_run_wait_to_run_transition_count\":%" PRIu32
           ",\"fsm_run_wait_to_idle_transition_count\":%" PRIu32
            ",\"fsm_idle_wait_to_idle_transition_count\":%" PRIu32
            ",\"fsm_state\":%" PRIu32,
           stats.rx_normal_eof_count, stats.rx_abnormal_eof_count,
           stats.rx_descriptor_error_count, stats.tx_eof_count,
           stats.tx_descriptor_error_count,
           stats.last_rx_eof_desc_addr, stats.last_tx_eof_desc_addr,
           stats.last_rx_eof_flags,
           stats.last_rx_eof_raw_intr_status, stats.last_rx_eof_masked_intr_status,
           stats.last_rx_descriptor_error_raw_intr_status,
           stats.last_rx_descriptor_error_masked_intr_status,
           stats.rx_eof_descriptor_error_coincident_count,
           stats.last_tx_eof_raw_intr_status, stats.last_tx_eof_masked_intr_status,
           stats.last_tx_descriptor_error_raw_intr_status,
           stats.last_tx_descriptor_error_masked_intr_status,
           stats.tx_eof_descriptor_error_coincident_count,
           stats.rx_pending_raw_intr_status, stats.rx_pending_masked_intr_status,
           stats.tx_pending_raw_intr_status, stats.tx_pending_masked_intr_status,
           stats.rx_start_attempt_count,
           stats.rx_start_failure_count, stats.last_rx_start_result,
           stats.tx_start_attempt_count, stats.tx_start_failure_count,
           stats.last_tx_start_result,
           stats.fsm_idle_to_run_wait_cas_success_count,
           stats.fsm_idle_to_run_wait_cas_failure_count,
           stats.fsm_run_to_idle_wait_cas_success_count,
           stats.fsm_run_to_idle_wait_cas_failure_count,
           stats.fsm_run_wait_to_run_transition_count,
           stats.fsm_run_wait_to_idle_transition_count,
           stats.fsm_idle_wait_to_idle_transition_count, stats.fsm_state);
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL
    printf(",\"rx_done_observer\":{\"count_unit\":\"rx_descriptor_done_callback\",\"enabled\":%" PRIu32
           ",\"event_count\":%" PRIu32
           ",\"last_start_attempt\":%" PRIu32
           ",\"last_raw_intr_status\":%" PRIu32
           ",\"last_masked_intr_status\":%" PRIu32
           ",\"attempt_1752_event_count\":%" PRIu32
           ",\"attempt_1752_first_raw_intr_status\":%" PRIu32
           ",\"attempt_1752_first_masked_intr_status\":%" PRIu32
           ",\"attempt_1752_last_raw_intr_status\":%" PRIu32
           ",\"attempt_1752_last_masked_intr_status\":%" PRIu32 "}",
           stats.rx_done_observer_enabled, stats.rx_done_event_count,
           stats.rx_done_last_start_attempt, stats.rx_done_last_raw_intr_status,
           stats.rx_done_last_masked_intr_status, stats.rx_done_attempt_1752_event_count,
           stats.rx_done_attempt_1752_first_raw_intr_status,
           stats.rx_done_attempt_1752_first_masked_intr_status,
           stats.rx_done_attempt_1752_last_raw_intr_status,
           stats.rx_done_attempt_1752_last_masked_intr_status);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL
    print_rx_done_pointer_capture_json(&stats);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_DESCRIPTOR_OWNERSHIP_1752_CONTROL
    printf(",\"completed_op652_descriptor_snapshot\":");
    print_descriptor_snapshot_json(&stats.completed_op652_descriptor_snapshot);
    printf(",\"active_descriptor_snapshot\":");
    print_descriptor_snapshot_json(&stats.active_descriptor_snapshot);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_FREEZE_FRAME
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_LIVE_STATUS
    printf(",\"register_snapshot_start_attempt\":%" PRIu32
           ",\"rx_pre_start_raw_intr_status\":%" PRIu32
           ",\"tx_pre_start_raw_intr_status\":%" PRIu32
           ",\"rx_pre_start_success_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_pre_start_error_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"tx_pre_start_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_live_success_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_live_error_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"tx_live_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_live_intr_enable\":\"0x%" PRIX32 "\""
           ",\"tx_live_intr_enable\":\"0x%" PRIX32 "\""
           ",\"rx_live_fifo_status\":\"0x%" PRIX32 "\""
           ",\"tx_live_fifo_status\":\"0x%" PRIX32 "\"",
           stats.register_snapshot_start_attempt,
           stats.rx_pre_start_raw_intr_status, stats.tx_pre_start_raw_intr_status,
           stats.rx_pre_start_success_eof_desc_addr, stats.rx_pre_start_error_eof_desc_addr,
           stats.tx_pre_start_eof_desc_addr, stats.rx_live_success_eof_desc_addr,
           stats.rx_live_error_eof_desc_addr, stats.tx_live_eof_desc_addr,
           stats.rx_live_intr_enable, stats.tx_live_intr_enable,
           stats.rx_live_fifo_status, stats.tx_live_fifo_status);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_STATUS
    printf(",\"extmem_reject_raw_pre_start\":\"0x%" PRIX32 "\""
           ",\"extmem_reject_status_pre_start\":\"0x%" PRIX32 "\""
           ",\"extmem_reject_address_pre_start\":\"0x%" PRIXPTR "\""
           ",\"extmem_reject_raw\":\"0x%" PRIX32 "\""
           ",\"extmem_reject_status\":\"0x%" PRIX32 "\""
           ",\"extmem_reject_interrupt_enable\":\"0x%" PRIX32 "\""
           ",\"extmem_reject_address\":\"0x%" PRIXPTR "\"",
           stats.extmem_reject_raw_pre_start, stats.extmem_reject_status_pre_start,
           stats.extmem_reject_address_pre_start, stats.extmem_reject_raw,
           stats.extmem_reject_status, stats.extmem_reject_interrupt_enable,
           stats.extmem_reject_address);
#endif
    printf(",\"rx_current_link_head_addr\":\"0x%" PRIXPTR "\""
           ",\"tx_current_link_head_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_prefetched_desc_addr\":\"0x%" PRIX32 "\""
           ",\"tx_prefetched_desc_addr\":\"0x%" PRIX32 "\""
           ",\"rx_link_parked\":%" PRIu32
           ",\"tx_link_parked\":%" PRIu32
           ",\"rx_mount_result\":%" PRId32
           ",\"tx_mount_result\":%" PRId32,
           stats.rx_current_link_head_addr, stats.tx_current_link_head_addr,
           stats.rx_prefetched_desc_addr, stats.tx_prefetched_desc_addr,
           stats.rx_link_parked, stats.tx_link_parked,
           stats.rx_mount_result, stats.tx_mount_result);
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_CONTROL
    printf(",\"rx_state_register_raw\":\"0x%08" PRIX32 "\""
           ",\"tx_state_register_raw\":\"0x%08" PRIX32 "\""
           ",\"rx_state_desc_addr_low18\":\"0x%05" PRIX32 "\""
           ",\"tx_state_desc_addr_low18\":\"0x%05" PRIX32 "\"",
           stats.rx_state_register_raw, stats.tx_state_register_raw,
           stats.rx_state_register_raw & UINT32_C(0x3ffff),
           stats.tx_state_register_raw & UINT32_C(0x3ffff));
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
    printf(",\"pre_start_snapshots\":[");
    for (size_t slot = 0; slot < ESP_ASYNC_MEMCPY_GDMA_PRE_START_SNAPSHOT_COUNT; ++slot) {
        const esp_async_memcpy_gdma_register_snapshot_t *snapshot = &stats.pre_start_snapshots[slot];
        printf("%s{\"valid\":%s,\"completed_start_attempts_before\":%" PRIu32
               ",\"current_start_attempt\":%" PRIu32 ",\"fsm_state\":%" PRIu32
               ",\"rx_raw_intr_status\":%" PRIu32 ",\"rx_masked_intr_status\":%" PRIu32
               ",\"tx_raw_intr_status\":%" PRIu32 ",\"tx_masked_intr_status\":%" PRIu32
               ",\"rx_success_eof_desc_addr\":\"0x%" PRIXPTR "\""
               ",\"rx_error_eof_desc_addr\":\"0x%" PRIXPTR "\""
               ",\"tx_eof_desc_addr\":\"0x%" PRIXPTR "\""
               ",\"rx_intr_enable\":%" PRIu32 ",\"tx_intr_enable\":%" PRIu32
               ",\"rx_fifo_status\":%" PRIu32 ",\"tx_fifo_status\":%" PRIu32
               ",\"extmem_reject_raw\":%" PRIu32 ",\"extmem_reject_status\":%" PRIu32
               ",\"extmem_reject_interrupt_enable\":%" PRIu32
               ",\"extmem_reject_address\":\"0x%" PRIXPTR "\""
               ",\"rx_link_head_addr\":\"0x%" PRIXPTR "\""
               ",\"tx_link_head_addr\":\"0x%" PRIXPTR "\""
               ",\"rx_prefetched_desc_addr\":%" PRIu32 ",\"tx_prefetched_desc_addr\":%" PRIu32
               ",\"rx_link_parked\":%" PRIu32 ",\"tx_link_parked\":%" PRIu32
               ",\"rx_mount_result\":%" PRId32 ",\"tx_mount_result\":%" PRId32 "}",
               slot == 0u ? "" : ",", snapshot->valid ? "true" : "false",
               snapshot->completed_start_attempts_before, snapshot->current_start_attempt,
               snapshot->fsm_state, snapshot->rx_raw_intr_status, snapshot->rx_masked_intr_status,
               snapshot->tx_raw_intr_status, snapshot->tx_masked_intr_status,
               snapshot->rx_success_eof_desc_addr, snapshot->rx_error_eof_desc_addr,
               snapshot->tx_eof_desc_addr, snapshot->rx_intr_enable, snapshot->tx_intr_enable,
               snapshot->rx_fifo_status, snapshot->tx_fifo_status,
               snapshot->extmem_reject_raw, snapshot->extmem_reject_status,
               snapshot->extmem_reject_interrupt_enable, snapshot->extmem_reject_address,
               snapshot->rx_link_head_addr, snapshot->tx_link_head_addr,
               snapshot->rx_prefetched_desc_addr, snapshot->tx_prefetched_desc_addr,
               snapshot->rx_link_parked, snapshot->tx_link_parked,
               snapshot->rx_mount_result, snapshot->tx_mount_result);
    }
    printf("]");
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CONTROL)
    const esp_async_memcpy_gdma_register_snapshot_t *post_start =
        &stats.post_start_snapshot_1752;
    printf(",\"post_start_snapshot_1752\":{\"valid\":%s"
           ",\"completed_start_attempts_before\":%" PRIu32
           ",\"current_start_attempt\":%" PRIu32
           ",\"sample_stage\":%" PRIu32
           ",\"rx_start_result\":%" PRId32
           ",\"tx_start_result\":%" PRId32
           ",\"fsm_state\":%" PRIu32
           ",\"rx_raw_intr_status\":%" PRIu32
           ",\"rx_masked_intr_status\":%" PRIu32
           ",\"tx_raw_intr_status\":%" PRIu32
           ",\"tx_masked_intr_status\":%" PRIu32
           ",\"rx_success_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_error_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"tx_eof_desc_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_intr_enable\":%" PRIu32
           ",\"tx_intr_enable\":%" PRIu32
           ",\"rx_fifo_status\":%" PRIu32
           ",\"tx_fifo_status\":%" PRIu32
           ",\"extmem_reject_raw\":%" PRIu32
           ",\"extmem_reject_status\":%" PRIu32
           ",\"extmem_reject_interrupt_enable\":%" PRIu32
           ",\"extmem_reject_address\":\"0x%" PRIXPTR "\""
           ",\"rx_link_head_addr\":\"0x%" PRIXPTR "\""
           ",\"tx_link_head_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_prefetched_desc_addr\":%" PRIu32
           ",\"tx_prefetched_desc_addr\":%" PRIu32
           ",\"rx_link_parked\":%" PRIu32
           ",\"tx_link_parked\":%" PRIu32
           ",\"rx_mount_result\":%" PRId32
           ",\"tx_mount_result\":%" PRId32 "}",
           post_start->valid ? "true" : "false",
           post_start->completed_start_attempts_before,
           post_start->current_start_attempt, post_start->sample_stage,
           post_start->rx_start_result, post_start->tx_start_result,
           post_start->fsm_state,
           post_start->rx_raw_intr_status, post_start->rx_masked_intr_status,
           post_start->tx_raw_intr_status, post_start->tx_masked_intr_status,
           post_start->rx_success_eof_desc_addr,
           post_start->rx_error_eof_desc_addr, post_start->tx_eof_desc_addr,
           post_start->rx_intr_enable, post_start->tx_intr_enable,
           post_start->rx_fifo_status, post_start->tx_fifo_status,
           post_start->extmem_reject_raw, post_start->extmem_reject_status,
           post_start->extmem_reject_interrupt_enable,
           post_start->extmem_reject_address,
           post_start->rx_link_head_addr, post_start->tx_link_head_addr,
           post_start->rx_prefetched_desc_addr, post_start->tx_prefetched_desc_addr,
           post_start->rx_link_parked, post_start->tx_link_parked,
           post_start->rx_mount_result, post_start->tx_mount_result);
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CONTROL)
    const esp_async_memcpy_gdma_pre_tx_rx_fifo_snapshot_t *pre_tx_rx_fifo =
        &stats.pre_tx_rx_fifo_snapshot_1752;
    printf(",\"pre_tx_rx_fifo_snapshot_1752\":{\"valid\":%s"
           ",\"completed_start_attempts_before\":%" PRIu32
           ",\"current_start_attempt\":%" PRIu32
           ",\"sample_stage\":%" PRIu32
           ",\"rx_start_result\":%" PRId32
           ",\"rx_fifo_status\":%" PRIu32 "}",
           pre_tx_rx_fifo->valid ? "true" : "false",
           pre_tx_rx_fifo->completed_start_attempts_before,
           pre_tx_rx_fifo->current_start_attempt, pre_tx_rx_fifo->sample_stage,
           pre_tx_rx_fifo->rx_start_result, pre_tx_rx_fifo->rx_fifo_status);
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL)
    const esp_async_memcpy_gdma_tx_start_rx_fifo_snapshot_t *tx_start_rx_fifo =
        &stats.tx_start_rx_fifo_snapshot_1752;
    printf(",\"tx_start_rx_fifo_snapshot_1752\":{\"valid\":%s"
           ",\"completed_start_attempts_before\":%" PRIu32
           ",\"current_start_attempt\":%" PRIu32
           ",\"sample_stage\":%" PRIu32
           ",\"rx_start_result\":%" PRId32
           ",\"tx_start_result\":%" PRId32
           ",\"rx_fifo_status\":%" PRIu32 "}",
           tx_start_rx_fifo->valid ? "true" : "false",
           tx_start_rx_fifo->completed_start_attempts_before,
           tx_start_rx_fifo->current_start_attempt, tx_start_rx_fifo->sample_stage,
           tx_start_rx_fifo->rx_start_result, tx_start_rx_fifo->tx_start_result,
           tx_start_rx_fifo->rx_fifo_status);
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL)
    const esp_async_memcpy_gdma_tx_unlock_rx_fifo_snapshot_t *tx_unlock_rx_fifo =
        &stats.tx_unlock_rx_fifo_snapshot_1752;
    printf(",\"tx_unlock_rx_fifo_snapshot_1752\":{\"valid\":%s"
           ",\"completed_start_attempts_before\":%" PRIu32
           ",\"current_start_attempt\":%" PRIu32
           ",\"sample_stage\":%" PRIu32
           ",\"rx_start_result\":%" PRId32
           ",\"tx_start_result\":%" PRId32
           ",\"rx_fifo_status\":%" PRIu32 "}",
           tx_unlock_rx_fifo->valid ? "true" : "false",
           tx_unlock_rx_fifo->completed_start_attempts_before,
           tx_unlock_rx_fifo->current_start_attempt, tx_unlock_rx_fifo->sample_stage,
           tx_unlock_rx_fifo->rx_start_result, tx_unlock_rx_fifo->tx_start_result,
           tx_unlock_rx_fifo->rx_fifo_status);
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CONTROL)
    const esp_async_memcpy_gdma_tx_return_rx_fifo_snapshot_t *tx_return_rx_fifo =
        &stats.tx_return_rx_fifo_snapshot_1752;
    printf(",\"tx_return_rx_fifo_snapshot_1752\":{\"valid\":%s"
           ",\"completed_start_attempts_before\":%" PRIu32
           ",\"current_start_attempt\":%" PRIu32
           ",\"sample_stage\":%" PRIu32
           ",\"rx_start_result\":%" PRId32
           ",\"tx_start_result\":%" PRId32
           ",\"rx_fifo_status\":%" PRIu32 "}",
           tx_return_rx_fifo->valid ? "true" : "false",
           tx_return_rx_fifo->completed_start_attempts_before,
           tx_return_rx_fifo->current_start_attempt, tx_return_rx_fifo->sample_stage,
           tx_return_rx_fifo->rx_start_result, tx_return_rx_fifo->tx_start_result,
           tx_return_rx_fifo->rx_fifo_status);
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CONTROL)
    const esp_async_memcpy_gdma_tx_pre_unlock_rx_fifo_snapshot_t *tx_pre_unlock_rx_fifo =
        &stats.tx_pre_unlock_rx_fifo_snapshot_1752;
    printf(",\"tx_pre_unlock_rx_fifo_snapshot_1752\":{\"valid\":%s"
           ",\"completed_start_attempts_before\":%" PRIu32
           ",\"current_start_attempt\":%" PRIu32
           ",\"sample_stage\":%" PRIu32
           ",\"rx_start_result\":%" PRId32
           ",\"tx_start_result\":%" PRId32
           ",\"rx_fifo_status\":%" PRIu32 "}",
           tx_pre_unlock_rx_fifo->valid ? "true" : "false",
           tx_pre_unlock_rx_fifo->completed_start_attempts_before,
           tx_pre_unlock_rx_fifo->current_start_attempt, tx_pre_unlock_rx_fifo->sample_stage,
           tx_pre_unlock_rx_fifo->rx_start_result, tx_pre_unlock_rx_fifo->tx_start_result,
           tx_pre_unlock_rx_fifo->rx_fifo_status);
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CONTROL)
    const esp_async_memcpy_gdma_tx_pre_return_rx_fifo_snapshot_t *tx_pre_return_rx_fifo =
        &stats.tx_pre_return_rx_fifo_snapshot_1752;
    printf(",\"tx_pre_return_rx_fifo_snapshot_1752\":{\"valid\":%s"
           ",\"completed_start_attempts_before\":%" PRIu32
           ",\"current_start_attempt\":%" PRIu32
           ",\"sample_stage\":%" PRIu32
           ",\"rx_start_result\":%" PRId32
           ",\"tx_start_result\":%" PRId32
           ",\"rx_fifo_status\":%" PRIu32 "}",
           tx_pre_return_rx_fifo->valid ? "true" : "false",
           tx_pre_return_rx_fifo->completed_start_attempts_before,
           tx_pre_return_rx_fifo->current_start_attempt, tx_pre_return_rx_fifo->sample_stage,
           tx_pre_return_rx_fifo->rx_start_result, tx_pre_return_rx_fifo->tx_start_result,
           tx_pre_return_rx_fifo->rx_fifo_status);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_TRANSACTION_GEOMETRY
    const esp_async_memcpy_gdma_transaction_geometry_t *geometry = &stats.transaction_geometry;
    printf(",\"transaction_geometry\":{\"valid\":%s"
           ",\"current_start_attempt\":%" PRIu32
           ",\"source_addr\":\"0x%" PRIXPTR "\""
           ",\"destination_addr\":\"0x%" PRIXPTR "\""
           ",\"stash_addr\":\"0x%" PRIXPTR "\""
           ",\"transfer_length\":%" PRIu32
           ",\"cache_line_size\":%" PRIu32
           ",\"tx_data_node_count\":%" PRIu32
           ",\"rx_data_node_count\":%" PRIu32
           ",\"rx_link_item_count\":%" PRIu32
           ",\"rx_head_dma_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_head_recovery_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_head_length\":%" PRIu32
           ",\"rx_body_dma_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_body_recovery_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_body_length\":%" PRIu32
           ",\"rx_tail_dma_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_tail_recovery_addr\":\"0x%" PRIXPTR "\""
           ",\"rx_tail_length\":%" PRIu32
           ",\"rx_mount_result\":%" PRId32
           ",\"tx_mount_result\":%" PRId32 "}",
           geometry->valid ? "true" : "false", geometry->current_start_attempt,
           geometry->source_addr, geometry->destination_addr, geometry->stash_addr,
           geometry->transfer_length, geometry->cache_line_size,
           geometry->tx_data_node_count, geometry->rx_data_node_count,
           geometry->rx_link_item_count,
           geometry->rx_head_dma_addr, geometry->rx_head_recovery_addr, geometry->rx_head_length,
           geometry->rx_body_dma_addr, geometry->rx_body_recovery_addr, geometry->rx_body_length,
           geometry->rx_tail_dma_addr, geometry->rx_tail_recovery_addr, geometry->rx_tail_length,
           geometry->rx_mount_result, geometry->tx_mount_result);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL
    printf(",\"rx_link_list_allocation_count\":%" PRIu32
           ",\"rx_link_list_reuse_count\":%" PRIu32
           ",\"tx_link_list_allocation_count\":%" PRIu32
           ",\"tx_link_list_reuse_count\":%" PRIu32,
           stats.rx_link_list_allocation_count, stats.rx_link_list_reuse_count,
           stats.tx_link_list_allocation_count, stats.tx_link_list_reuse_count);
#endif
#endif
    printf("}");
    return true;
}
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY
static bool print_gdma_state_registers_snapshot_json(async_memcpy_handle_t handle)
{
    esp_async_memcpy_gdma_debug_stats_t stats = {0};
    const esp_err_t error = esp_async_memcpy_gdma_get_debug_stats(handle, &stats);
    if (error != ESP_OK) {
        printf("\"gdma_snapshot\":{\"snapshot_error\":%" PRId32 "}", (int32_t)error);
        return false;
    }
    printf("\"gdma_snapshot\":{\"snapshot_error\":0"
           ",\"rx_state_register_raw\":\"0x%08" PRIX32 "\""
           ",\"tx_state_register_raw\":\"0x%08" PRIX32 "\""
           ",\"rx_state_desc_addr_low18\":\"0x%05" PRIX32 "\""
           ",\"tx_state_desc_addr_low18\":\"0x%05" PRIX32 "\"}",
           stats.rx_state_register_raw, stats.tx_state_register_raw,
           stats.rx_state_register_raw & UINT32_C(0x3ffff),
           stats.tx_state_register_raw & UINT32_C(0x3ffff));
    return true;
}
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS
#ifndef PSRAM_COPY_BENCH_GDMA_DESCRIPTOR_OWNERSHIP_1752_CONTROL
#error "post-result descriptor snapshots require the v4.39 descriptor ownership structures"
#endif
static void print_descriptor_list_compact_json(
    const esp_async_memcpy_gdma_descriptor_list_snapshot_t *snapshot)
{
    printf("{\"valid\":%s,\"item_count\":%" PRIu32
           ",\"stored_item_count\":%" PRIu32 ",\"truncated\":%s"
           ",\"repeated_read_equal\":%s,\"capture_error\":%" PRId32
           ",\"read_pass\":[",
           snapshot->valid ? "true" : "false", snapshot->item_count,
           snapshot->stored_item_count, snapshot->truncated ? "true" : "false",
           snapshot->repeated_read_equal ? "true" : "false", snapshot->capture_error);
    for (size_t pass = 0; pass < 2u; ++pass) {
        printf("%s[", pass == 0u ? "" : ",");
        for (size_t item = 0; item < snapshot->stored_item_count; ++item) {
            const esp_async_memcpy_gdma_descriptor_item_snapshot_t *entry =
                &snapshot->read_pass[pass][item];
            printf("%s{\"descriptor_address\":\"0x%" PRIXPTR "\""
                   ",\"control_word\":\"0x%08" PRIX32 "\"}",
                   item == 0u ? "" : ",", entry->descriptor_address, entry->control_word);
        }
        printf("]");
    }
    printf("]}");
}

static void print_descriptor_snapshot_compact_json(
    const esp_async_memcpy_gdma_descriptor_snapshot_t *snapshot)
{
    printf("{\"valid\":%s,\"current_start_attempt\":%" PRIu32
           ",\"active_transaction\":%s,\"rx\":",
           snapshot->valid ? "true" : "false", snapshot->current_start_attempt,
           snapshot->active_transaction ? "true" : "false");
    print_descriptor_list_compact_json(&snapshot->rx);
    printf(",\"tx\":");
    print_descriptor_list_compact_json(&snapshot->tx);
    printf("}");
}

static bool print_gdma_post_result_descriptor_snapshot_json(async_memcpy_handle_t handle)
{
    esp_async_memcpy_gdma_debug_stats_t stats = {0};
    const esp_err_t error = esp_async_memcpy_gdma_get_debug_stats(handle, &stats);
    if (error != ESP_OK) {
        printf("\"gdma_snapshot\":{\"snapshot_error\":%" PRId32 "}", (int32_t)error);
        return false;
    }
    printf("\"gdma_snapshot\":{\"snapshot_error\":0"
           ",\"rx_state_register_raw\":\"0x%08" PRIX32 "\""
           ",\"tx_state_register_raw\":\"0x%08" PRIX32 "\""
           ",\"rx_state_desc_addr_low18\":\"0x%05" PRIX32 "\""
           ",\"tx_state_desc_addr_low18\":\"0x%05" PRIX32 "\"",
           stats.rx_state_register_raw, stats.tx_state_register_raw,
           stats.rx_state_register_raw & UINT32_C(0x3ffff),
           stats.tx_state_register_raw & UINT32_C(0x3ffff));
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS
    printf(",\"rx_start_attempt_count\":%" PRIu32
           ",\"rx_normal_eof_count\":%" PRIu32
           ",\"rx_abnormal_eof_count\":%" PRIu32
           ",\"rx_pending_raw_intr_status\":%" PRIu32
           ",\"rx_pending_masked_intr_status\":%" PRIu32
           ",\"rx_live_intr_enable\":%" PRIu32
           ",\"last_rx_eof_raw_intr_status\":%" PRIu32
           ",\"last_rx_eof_masked_intr_status\":%" PRIu32
           ",\"tx_start_attempt_count\":%" PRIu32
           ",\"tx_eof_count\":%" PRIu32
           ",\"tx_pending_raw_intr_status\":%" PRIu32
           ",\"tx_pending_masked_intr_status\":%" PRIu32
           ",\"tx_live_intr_enable\":%" PRIu32
           ",\"last_tx_eof_raw_intr_status\":%" PRIu32
           ",\"last_tx_eof_masked_intr_status\":%" PRIu32,
           stats.rx_start_attempt_count, stats.rx_normal_eof_count,
           stats.rx_abnormal_eof_count, stats.rx_pending_raw_intr_status,
           stats.rx_pending_masked_intr_status, stats.rx_live_intr_enable,
           stats.last_rx_eof_raw_intr_status, stats.last_rx_eof_masked_intr_status,
           stats.tx_start_attempt_count, stats.tx_eof_count,
           stats.tx_pending_raw_intr_status, stats.tx_pending_masked_intr_status,
           stats.tx_live_intr_enable, stats.last_tx_eof_raw_intr_status,
           stats.last_tx_eof_masked_intr_status);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL
    printf(",\"rx_done_observer\":{\"count_unit\":\"rx_descriptor_done_callback\",\"enabled\":%" PRIu32
           ",\"event_count\":%" PRIu32
           ",\"last_start_attempt\":%" PRIu32
           ",\"last_raw_intr_status\":%" PRIu32
           ",\"last_masked_intr_status\":%" PRIu32
           ",\"attempt_1752_event_count\":%" PRIu32
           ",\"attempt_1752_first_raw_intr_status\":%" PRIu32
           ",\"attempt_1752_first_masked_intr_status\":%" PRIu32
           ",\"attempt_1752_last_raw_intr_status\":%" PRIu32
           ",\"attempt_1752_last_masked_intr_status\":%" PRIu32 "}",
           stats.rx_done_observer_enabled, stats.rx_done_event_count,
           stats.rx_done_last_start_attempt, stats.rx_done_last_raw_intr_status,
           stats.rx_done_last_masked_intr_status, stats.rx_done_attempt_1752_event_count,
           stats.rx_done_attempt_1752_first_raw_intr_status,
           stats.rx_done_attempt_1752_first_masked_intr_status,
           stats.rx_done_attempt_1752_last_raw_intr_status,
           stats.rx_done_attempt_1752_last_masked_intr_status);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL
    print_rx_done_pointer_capture_json(&stats);
#endif
    printf(",\"completed_op652_descriptor_snapshot\":");
    print_descriptor_snapshot_compact_json(&stats.completed_op652_descriptor_snapshot);
    printf(",\"active_descriptor_snapshot\":");
    print_descriptor_snapshot_compact_json(&stats.active_descriptor_snapshot);
    printf("}");
    return true;
}
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET
static void emit_post_result_strict_idle_rx_reset(async_memcpy_handle_t handle)
{
    esp_async_memcpy_gdma_selective_reset_result_t reset_result = {
        .selected_mask = ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX,
        .rx_result = ESP_ASYNC_MEMCPY_GDMA_RESET_NOT_ATTEMPTED,
        .tx_result = ESP_ASYNC_MEMCPY_GDMA_RESET_NOT_ATTEMPTED,
    };
    const int64_t reset_start_us = esp_timer_get_time();
    const esp_err_t api_result = esp_async_memcpy_gdma_reset_one_channel(
        handle, ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX, &reset_result);
    const bool reset_api_issued = api_result == ESP_OK;
    printf("MCOPY {\"type\":\"post_result_strict_idle_reset\",\"channel\":\"RX\""
           ",\"selected_mask\":%" PRIu32 ",\"api_result\":%" PRId32
           ",\"rx_result\":%" PRId32 ",\"tx_result\":%" PRId32
           ",\"reset_api_issued\":%s,\"pre_reset_sample_index\":3"
           ",\"radio_initialized\":false}\n",
           reset_result.selected_mask, (int32_t)api_result,
           reset_result.rx_result, reset_result.tx_result,
           reset_api_issued ? "true" : "false");
    fflush(stdout);

    printf("MCOPY {\"type\":\"post_reset_gdma_snapshot\",\"channel\":\"RX\""
           ",\"elapsed_since_reset_call_us\":%" PRId64 ",\"radio_initialized\":false,",
           esp_timer_get_time() - reset_start_us);
    const bool captured = print_gdma_post_result_descriptor_snapshot_json(handle);
    printf(",\"capture_result\":\"%s\"}\n", captured ? "OK" : "ERROR");
    fflush(stdout);
}
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS
static void emit_post_result_gdma_snapshots(async_memcpy_handle_t handle)
{
    static const uint32_t requested_elapsed_ms[] = {0u, 10u, 100u, 1000u};
    const int64_t start_us = esp_timer_get_time();
    for (size_t sample_index = 0;
         sample_index < sizeof(requested_elapsed_ms) / sizeof(requested_elapsed_ms[0]);
         ++sample_index) {
        const int64_t deadline_us = start_us + (int64_t)requested_elapsed_ms[sample_index] * 1000;
        int64_t remaining_us = deadline_us - esp_timer_get_time();
        if (remaining_us > 0) {
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY
            const uint64_t tick_period_us = (uint64_t)portTICK_PERIOD_MS * 1000u;
            uint64_t delay_ticks = ((uint64_t)remaining_us + tick_period_us - 1u) / tick_period_us;
            // vTaskDelay can resume just before a full tick-period has elapsed.
            // One extra tick after ceiling conversion guarantees this observation
            // is not earlier than its monotonic deadline (at most two ticks late).
            ++delay_ticks;
            vTaskDelay((TickType_t)delay_ticks);
#else
            uint32_t delay_ms = (uint32_t)((remaining_us + 999) / 1000);
            TickType_t delay_ticks = pdMS_TO_TICKS(delay_ms);
            if (delay_ticks == 0) {
                delay_ticks = 1;
            }
            vTaskDelay(delay_ticks);
#endif
        }
        const int64_t actual_elapsed_us = esp_timer_get_time() - start_us;
        printf("MCOPY {\"type\":\"post_result_gdma_snapshot\",\"sample_index\":%u"
               ",\"requested_elapsed_ms\":%" PRIu32 ",\"actual_elapsed_us\":%" PRId64
               ",\"radio_initialized\":false,",
               (unsigned)sample_index, requested_elapsed_ms[sample_index], actual_elapsed_us);
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS
        const bool captured = print_gdma_post_result_descriptor_snapshot_json(handle);
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY)
        const bool captured = print_gdma_state_registers_snapshot_json(handle);
#else
        const bool captured = print_gdma_snapshot_json(handle);
#endif
        printf(",\"capture_result\":\"%s\"}\n", captured ? "OK" : "ERROR");
        fflush(stdout);
    }
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET
    emit_post_result_strict_idle_rx_reset(handle);
#endif
}
#endif
#endif

static uint32_t crc_table[256];
static bool crc_table_ready;
static portMUX_TYPE callback_counter_lock = portMUX_INITIALIZER_UNLOCKED;

static bool dma_complete(async_memcpy_handle_t handle, async_memcpy_event_t *event, void *arg)
{
    (void)handle;
    (void)event;
    bench_state_t *state = (bench_state_t *)arg;
    portENTER_CRITICAL_ISR(&callback_counter_lock);
    ++state->application_callbacks;
    portEXIT_CRITICAL_ISR(&callback_counter_lock);
    BaseType_t higher_priority_task_woken = pdFALSE;
    if (xSemaphoreGiveFromISR(state->completion, &higher_priority_task_woken) != pdTRUE) {
        portENTER_CRITICAL_ISR(&callback_counter_lock);
        ++state->semaphore_give_failures;
        portEXIT_CRITICAL_ISR(&callback_counter_lock);
    }
    return higher_priority_task_woken == pdTRUE;
}

static uint8_t sample_byte(size_t offset)
{
    uint32_t x = (uint32_t)offset;
    return (uint8_t)(x * 73u + (x >> 3) * 19u + 0x5au);
}

static uint8_t aligned_sample_byte(size_t offset)
{
    uint32_t x = (uint32_t)offset;
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return (uint8_t)x;
}

static uint32_t crc32_update(uint32_t crc, const uint8_t *data, size_t length)
{
    if (!crc_table_ready) {
        for (uint32_t i = 0; i < 256u; ++i) {
            uint32_t value = i;
            for (unsigned bit = 0; bit < 8u; ++bit) {
                value = (value >> 1) ^ (0xedb88320u & (uint32_t)-(int32_t)(value & 1u));
            }
            crc_table[i] = value;
        }
        crc_table_ready = true;
    }
    for (size_t i = 0; i < length; ++i) {
        crc = crc_table[(crc ^ data[i]) & 0xffu] ^ (crc >> 8);
    }
    return crc;
}

static uint32_t crc32_bytes(const uint8_t *data, size_t length)
{
    return ~crc32_update(UINT32_MAX, data, length);
}

static uint8_t expected_byte(size_t destination_offset, bool permuted)
{
    const size_t full_frames_bytes = FULL_FRAME_COUNT * FRAME_BYTES;
    if (permuted && destination_offset < full_frames_bytes) {
        const size_t destination_slot = destination_offset / FRAME_BYTES;
        const size_t frame_byte = destination_offset % FRAME_BYTES;
        // 157 is the multiplicative inverse of 7 modulo 1098.
        const size_t source_frame = (destination_slot * DESTINATION_PERMUTATION_INVERSE) % FULL_FRAME_COUNT;
        const size_t source_offset = (source_frame * FRAME_BYTES + frame_byte) % SOURCE_PERIOD;
        return sample_byte(source_offset);
    }
    return sample_byte(destination_offset % SOURCE_PERIOD);
}

static uint32_t expected_crc32(bool permuted)
{
    uint32_t crc = UINT32_MAX;
    for (size_t offset = 0; offset < TOTAL_BYTES; ++offset) {
        const uint8_t byte = expected_byte(offset, permuted);
        crc = crc32_update(crc, &byte, 1u);
    }
    return ~crc;
}

static uint32_t expected_phasecycle_gap_mapped_crc32(unsigned destination_rotation,
                                                      unsigned source_rotation)
{
    uint32_t crc = UINT32_MAX;
    for (size_t destination_slot = 0; destination_slot < FULL_FRAME_COUNT; ++destination_slot) {
        const size_t source_frame = (destination_slot + FULL_FRAME_COUNT -
                                     destination_rotation + source_rotation) % FULL_FRAME_COUNT;
        const size_t source_offset = (source_frame * FRAME_BYTES) % SOURCE_PERIOD;
        for (size_t byte_index = 0; byte_index < FRAME_BYTES; ++byte_index) {
            const uint8_t byte = sample_byte(source_offset + byte_index);
            crc = crc32_update(crc, &byte, 1u);
        }
    }
    const size_t tail_source_offset = ((size_t)FULL_FRAME_COUNT * FRAME_BYTES) % SOURCE_PERIOD;
    for (size_t byte_index = 0; byte_index < LAST_FRAME_BYTES; ++byte_index) {
        const uint8_t byte = sample_byte(tail_source_offset + byte_index);
        crc = crc32_update(crc, &byte, 1u);
    }
    return ~crc;
}

static size_t phasecycle_gap_bytes_for_operations(size_t operations)
{
    const size_t cycle_operations = FULL_FRAME_COUNT + 1u;
    const size_t full_cycles = operations / cycle_operations;
    const size_t partial_operations = operations % cycle_operations;
    return full_cycles * TOTAL_BYTES + partial_operations * FRAME_BYTES;
}

#ifdef V420_STRIDE_ROTATION_CONTROL
static size_t phasecycle_gap_destination_span_bytes(size_t stride)
{
    return FULL_FRAME_COUNT * stride + LAST_FRAME_BYTES;
}

static bool v420_mapping_tuple_allowed(unsigned shift, unsigned stride,
                                       unsigned pre_boundary_rotation)
{
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
    return shift == 5068u && stride == 1084u && pre_boundary_rotation == 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
    return (shift == 5076u && stride == 1084u && pre_boundary_rotation == 0u) ||
           (shift == 740u && stride == 1084u && pre_boundary_rotation == 4u) ||
           (shift == 4424u && stride == 1085u && pre_boundary_rotation == 0u) ||
           (shift == 84u && stride == 1085u && pre_boundary_rotation == 4u);
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL)
    return (shift == 84u && stride == 1084u && pre_boundary_rotation == 0u) ||
           (shift == 84u && stride == 1085u && pre_boundary_rotation == 4u);
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL)
    return stride == 1084u &&
           ((shift == 84u || shift == 87u) &&
            (pre_boundary_rotation == 0u || pre_boundary_rotation == 8u));
#else
    return (shift == 84u && stride == 1084u && pre_boundary_rotation == 0u) ||
           (shift == 87u && stride == 1084u && pre_boundary_rotation == 0u) ||
           (shift == 84u && stride == 1085u && pre_boundary_rotation == 3u) ||
           (shift == 84u && stride == 1085u && pre_boundary_rotation == 4u) ||
           (shift == 87u && stride == 1085u && pre_boundary_rotation == 4u) ||
           (shift == 87u && stride == 1085u && pre_boundary_rotation == 5u);
#endif
}

#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
typedef struct {
    uint32_t head;
    uint32_t body;
    uint32_t tail;
} op651_cache_split_t;

static bool operation_651_bias_allowed(int bias)
{
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL)
    return runtime_phasecycle_destination_stride_bytes == 1084u && bias == 0;
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_MATCHED_PREDECESSOR_CROSSOVER_CONTROL)
    return (runtime_phasecycle_destination_stride_bytes == 1084u && bias == 0) ||
           (runtime_phasecycle_destination_stride_bytes == 1085u && bias == 1);
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
    return bias == 0;
#else
    return (runtime_phasecycle_destination_stride_bytes == 1084u &&
            runtime_pre_boundary_destination_rotation == 0u &&
            (bias == 0 || bias == -1)) ||
           (runtime_phasecycle_destination_stride_bytes == 1085u &&
            runtime_pre_boundary_destination_rotation == 4u &&
            (bias == 0 || bias == 1));
#endif
}

static size_t operation_651_prefix_destination_offset(size_t slot)
{
    size_t offset = slot * runtime_phasecycle_destination_stride_bytes;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
    offset += operation_651_history_extra_before_slot(slot);
#endif
    return offset;
}

static op651_cache_split_t op651_cache_split(uintptr_t address)
{
    const uint32_t phase = (uint32_t)(address & 31u);
    const uint32_t head = phase == 0u ? 0u : 32u - phase;
    const uint32_t body = ((FRAME_BYTES - head) / 32u) * 32u;
    return (op651_cache_split_t){
        .head = head,
        .body = body,
        .tail = FRAME_BYTES - head - body,
    };
}

static bool wait_for_operation_651_host_ack(const bench_state_t *state)
{
    const uintptr_t mapped_base = (uintptr_t)state->destination + runtime_destination_base_shift_bytes;
    const size_t slot651 = (651u + runtime_pre_boundary_destination_rotation) % FULL_FRAME_COUNT;
    const size_t slot652 = (652u + runtime_pre_boundary_destination_rotation) % FULL_FRAME_COUNT;
    const intptr_t unbiased651 = (intptr_t)(mapped_base + operation_651_prefix_destination_offset(slot651));
    const uintptr_t address651 = (uintptr_t)(unbiased651 + runtime_operation_651_bias_bytes);
    const uintptr_t address652 = mapped_base + operation_651_prefix_destination_offset(slot652);
    const op651_cache_split_t split651 = op651_cache_split(address651);
    const op651_cache_split_t split652 = op651_cache_split(address652);
    const intptr_t gap = (intptr_t)address652 - ((intptr_t)address651 + FRAME_BYTES);
    char expected[192];
    char received[192];

    if (address651 < mapped_base || address652 <= address651 || gap < 0 ||
        address652 + FRAME_BYTES > mapped_base + state->destination_span_bytes ||
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
        snprintf(expected, sizeof(expected),
                 "OP651GO history=%s bias=%d base=0x%08" PRIxPTR " op651=0x%08" PRIxPTR
                 " op652=0x%08" PRIxPTR " split651=%" PRIu32 "/%" PRIu32 "/%" PRIu32
                 " split652=%" PRIu32 "/%" PRIu32 "/%" PRIu32 " gap=%" PRIdPTR,
                 operation_651_history_order_name(), runtime_operation_651_bias_bytes,
                 mapped_base, address651, address652,
                 split651.head, split651.body, split651.tail,
                 split652.head, split652.body, split652.tail, gap) < 0) {
#else
        snprintf(expected, sizeof(expected),
                 "OP651GO bias=%d base=0x%08" PRIxPTR " op651=0x%08" PRIxPTR
                 " op652=0x%08" PRIxPTR " split651=%" PRIu32 "/%" PRIu32 "/%" PRIu32
                 " split652=%" PRIu32 "/%" PRIu32 "/%" PRIu32 " gap=%" PRIdPTR,
                 runtime_operation_651_bias_bytes, mapped_base, address651, address652,
                 split651.head, split651.body, split651.tail,
                 split652.head, split652.body, split652.tail, gap) < 0) {
#endif
        printf("MCOPY {\"type\":\"error\",\"stage\":\"op651_layout_bounds\",\"radio_initialized\":false}\n");
        return false;
    }

    printf("MCOPY {\"type\":\"op651_layout\",\"mapped_base_address\":\"0x%08" PRIxPTR "\","
           "\"destination_base_shift_bytes\":%u,\"destination_stride_bytes\":%u,"
           "\"pre_boundary_rotation\":%u,\"operation_651_bias_bytes\":%d,"
           "\"operation_651_address\":\"0x%08" PRIxPTR "\","
           "\"operation_652_address\":\"0x%08" PRIxPTR "\","
           "\"operation_651_rx_split\":[%" PRIu32 ",%" PRIu32 ",%" PRIu32 "],"
           "\"operation_652_rx_split\":[%" PRIu32 ",%" PRIu32 ",%" PRIu32 "],"
           "\"gap_before_operation_652_bytes\":%" PRIdPTR ","
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
           "\"history_order\":\"%s\","
#endif
           "\"host_ack_required\":true,\"radio_initialized\":false}\n",
           mapped_base, (unsigned)runtime_destination_base_shift_bytes,
           (unsigned)runtime_phasecycle_destination_stride_bytes,
           runtime_pre_boundary_destination_rotation, runtime_operation_651_bias_bytes,
           address651, address652, split651.head, split651.body, split651.tail,
           split652.head, split652.body, split652.tail, gap
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
           , operation_651_history_order_name()
#endif
           );
    fflush(stdout);

#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_ACK_POLLING_CONTROL
    const int64_t deadline_us = esp_timer_get_time() + 5000000;
    size_t received_length = 0u;
    bool line_complete = false;
    while (esp_timer_get_time() < deadline_us) {
        const int character = fgetc(stdin);
        if (character == EOF) {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(10));
            continue;
        }
        if (character == '\r') {
            continue;
        }
        if (character == '\n') {
            received[received_length] = '\0';
            line_complete = true;
            break;
        }
        if (received_length + 1u >= sizeof(received)) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"op651_host_ack_oversize\","
                   "\"radio_initialized\":false}\n");
            return false;
        }
        received[received_length++] = (char)character;
    }
    if (!line_complete) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"op651_host_ack_timeout\","
               "\"radio_initialized\":false}\n");
        return false;
    }
#else
    if (!fgets(received, sizeof(received), stdin)) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"op651_host_ack_missing\",\"radio_initialized\":false}\n");
        return false;
    }
    received[strcspn(received, "\r\n")] = '\0';
#endif
    if (strcmp(received, expected) != 0) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"op651_host_ack_mismatch\","
               "\"radio_initialized\":false}\n");
        return false;
    }
    printf("MCOPY {\"type\":\"op651_ack\",\"command\":\"%s\","
           "\"verified\":true,\"radio_initialized\":false}\n", expected);
    fflush(stdout);
    return true;
}
#endif
#endif

static void record_heap_sample(bench_state_t *state, unsigned trial,
                               unsigned completed_operations)
{
    if (!state->collect_heap_samples || state->heap_sample_count >= MAX_HEAP_SAMPLES) {
        return;
    }
    heap_sample_t *sample = &state->heap_samples[state->heap_sample_count++];
    sample->trial = trial;
    sample->completed_operations = completed_operations;
    sample->internal_free = (uint32_t)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    sample->internal_largest = (uint32_t)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
}

static void print_heap_samples_array(const bench_state_t *state)
{
    printf("\"heap_samples\":[");
    for (size_t i = 0; i < state->heap_sample_count; ++i) {
        const heap_sample_t *sample = &state->heap_samples[i];
        printf("%s[%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 "]",
               i ? "," : "", sample->trial, sample->completed_operations,
               sample->internal_free, sample->internal_largest);
    }
    printf("]");
}

static void emit_heap_samples(bench_state_t *state, unsigned trial)
{
    printf("MCOPY {\"type\":\"heap_samples\",\"trial\":%u,", trial);
    print_heap_samples_array(state);
    printf("}\n");
    state->heap_sample_count = 0;
}

static guard_check_t verify_guards(const bench_state_t *state)
{
    guard_check_t result = {0u, 0u, UINT32_MAX, UINT32_MAX};
    for (size_t i = 0; i < state->destination_prefix_bytes; ++i) {
        if (state->storage[i] != 0xa5u) {
            if (result.first_prefix_error == UINT32_MAX) {
                result.first_prefix_error = (uint32_t)i;
            }
            ++result.prefix_errors;
        }
    }
    for (size_t i = 0; i < GUARD_BYTES; ++i) {
        if (state->destination[destination_guard_offset(state) + i] != 0x5au) {
            if (result.first_trailing_error == UINT32_MAX) {
                result.first_trailing_error = (uint32_t)i;
            }
            ++result.trailing_errors;
        }
    }
    return result;
}

static int cmp_u32(const void *left, const void *right)
{
    uint32_t a = *(const uint32_t *)left;
    uint32_t b = *(const uint32_t *)right;
    return (a > b) - (a < b);
}

static uint32_t verify_content(const bench_state_t *state, uint32_t *crc_out,
                               bool permuted)
{
    uint32_t errors = 0;
    const uint8_t *destination = state->destination;
    for (size_t i = 0; i < TOTAL_BYTES; ++i) {
        if (destination[i] != expected_byte(i, permuted)) {
            ++errors;
        }
    }
    *crc_out = crc32_bytes(destination, TOTAL_BYTES);
    return errors;
}

static uint32_t verify_strided_destination_content(const bench_state_t *state,
                                                    uint32_t *crc_out,
                                                    size_t destination_stride,
                                                    unsigned destination_rotation,
                                                    unsigned source_rotation)
{
    uint32_t errors = 0u;
    uint32_t crc = UINT32_MAX;
    const size_t operation_count = FULL_FRAME_COUNT + 1u;
    for (size_t operation = 0; operation < operation_count; ++operation) {
        const size_t length = operation < FULL_FRAME_COUNT ? FRAME_BYTES : LAST_FRAME_BYTES;
        const size_t destination_offset = operation * destination_stride;
        const size_t source_frame = operation < FULL_FRAME_COUNT
            ? (operation + FULL_FRAME_COUNT - destination_rotation + source_rotation) % FULL_FRAME_COUNT
            : operation;
        const size_t source_offset = operation < FULL_FRAME_COUNT
            ? (source_frame * FRAME_BYTES) % SOURCE_PERIOD
            : (((size_t)FULL_FRAME_COUNT * FRAME_BYTES) % SOURCE_PERIOD);
        for (size_t byte_index = 0; byte_index < length; ++byte_index) {
            const uint8_t actual = state->destination[destination_offset + byte_index];
            const uint8_t expected = sample_byte(source_offset + byte_index);
            if (actual != expected) {
                ++errors;
            }
            crc = crc32_update(crc, &actual, 1u);
        }
        if (operation < FULL_FRAME_COUNT) {
            for (size_t gap_byte = length; gap_byte < destination_stride; ++gap_byte) {
                if (state->destination[destination_offset + gap_byte] != 0u) {
                    ++errors;
                }
            }
        }
    }
    *crc_out = ~crc;
    return errors;
}

static cycle_stats_t stats(uint32_t *values, size_t count)
{
    cycle_stats_t result = {0};
    if (!count) {
        return result;
    }
    if (count > MAX_OPS) {
        return result;
    }
    // Trial timing arrays are no longer needed after aggregation; sort them in
    // place instead of putting a 4.4 KiB copy on app_main's stack.
    qsort(values, count, sizeof(values[0]), cmp_u32);
    result.p50 = values[(count - 1u) / 2u];
    result.p95 = values[((count * 95u + 99u) / 100u) - 1u];
    result.maximum = values[count - 1u];
    return result;
}

static bool prepare(bench_state_t *state, copy_mode_t mode)
{
    memset(state, 0, sizeof(*state));
    const bool frame_mode = mode != COPY_MODE_CPU_BATCH;
    state->collect_heap_samples = mode == COPY_MODE_FRAME_PERMUTE ||
                                  mode == COPY_MODE_FRAME_REINSTALL ||
                                  mode == COPY_MODE_FRAME_BACKLOG2 ||
                                  mode == COPY_MODE_FRAME_BACKLOG1 ||
                                  mode == COPY_MODE_FRAME_ALIGNED_PSRAM ||
                                  mode == COPY_MODE_FRAME_ALIGNED_DESTINATION_1052 ||
                                  mode == COPY_MODE_FRAME_PHASE28_DESTINATION_1052 ||
                                  mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_1084 ||
                                  mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084 ||
                                  mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084 ||
                                  mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
    const bool aligned_psram_probe = mode == COPY_MODE_FRAME_ALIGNED_PSRAM;
    const bool aligned_destination_probe = mode == COPY_MODE_FRAME_ALIGNED_DESTINATION_1052 ||
                                           mode == COPY_MODE_FRAME_PHASE28_DESTINATION_1052 ||
                                           mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_1084 ||
                                           mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084 ||
                                           mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084 ||
                                           mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
    const bool phase28_destination_probe = mode == COPY_MODE_FRAME_PHASE28_DESTINATION_1052;
    const size_t phasecycle_gap_origin_shift_bytes = phasecycle_gap_origin_shift(mode);
    const bool phasecycle_gap_probe = mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_1084 ||
                                      mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084 ||
                                      mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084 ||
                                      mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
    if (!esp_psram_is_initialized() || esp_psram_get_size() != 2097152u) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"psram_identity\",\"radio_initialized\":false}\n");
        return false;
    }
    state->source = heap_caps_aligned_alloc(32u, SOURCE_PERIOD,
                                            MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA | MALLOC_CAP_8BIT);
    state->stage = heap_caps_aligned_alloc(32u, BATCH_BYTES,
                                          MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA | MALLOC_CAP_8BIT);
    const size_t destination_bytes = aligned_psram_probe ? ALIGNMENT_PROBE_RING_BYTES
#ifdef V420_STRIDE_ROTATION_CONTROL
        : (phasecycle_gap_probe ? V420_PHASECYCLE_GAP_MAX_DESTINATION_BYTES
           : (aligned_destination_probe ? ALIGNED_DESTINATION_BYTES : TOTAL_BYTES));
#else
        : (phasecycle_gap_probe ? PHASECYCLE_GAP_DESTINATION_BYTES
           : (aligned_destination_probe ? ALIGNED_DESTINATION_BYTES : TOTAL_BYTES));
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
    const size_t post_canary_destination_slack_bytes = 5106u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
#if defined(V420_STRIDE_ROTATION_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)
    const size_t post_canary_destination_slack_bytes = 117u;
#else
    const size_t post_canary_destination_slack_bytes = 87u;
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL)
    const size_t post_canary_destination_slack_bytes = 87u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL)
    const size_t post_canary_destination_slack_bytes = 86u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL)
    const size_t post_canary_destination_slack_bytes = 85u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL)
    const size_t post_canary_destination_slack_bytes = 84u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL)
    const size_t post_canary_destination_slack_bytes = 52u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
    const size_t post_canary_destination_slack_bytes = 48u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL)
    const size_t post_canary_destination_slack_bytes = 44u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL)
    const size_t post_canary_destination_slack_bytes = 40u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL)
    const size_t post_canary_destination_slack_bytes = 36u;
#else
    const size_t post_canary_destination_slack_bytes = 32u;
#endif
#else
    const size_t post_canary_destination_slack_bytes = 0u;
#endif
    state->destination_capacity_bytes = destination_bytes;
#ifdef V420_STRIDE_ROTATION_CONTROL
    state->destination_span_bytes = phasecycle_gap_probe
        ? phasecycle_gap_destination_span_bytes(PHASECYCLE_GAP_DESTINATION_STRIDE)
        : destination_bytes;
#endif
    state->destination_prefix_bytes = phasecycle_gap_origin_shift_bytes != 0u
        ? GUARD_BYTES + phasecycle_gap_origin_shift_bytes
        : (phase28_destination_probe ? PHASE28_DESTINATION_PREFIX_BYTES : GUARD_BYTES);
    state->storage = heap_caps_aligned_alloc(32u,
                                             destination_bytes + state->destination_prefix_bytes +
                                                 post_canary_destination_slack_bytes + GUARD_BYTES,
                                             MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    state->completion = xSemaphoreCreateBinary();
    if (!state->source || !state->stage || !state->storage || !state->completion) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"allocation\",\"radio_initialized\":false}\n");
        return false;
    }
    state->destination = state->storage + state->destination_prefix_bytes;
    const uintptr_t destination_phase = (uintptr_t)state->destination & 31u;
    const bool destination_phase_ok = phasecycle_gap_origin_shift_bytes != 0u
        ? destination_phase == phasecycle_gap_origin_shift_bytes
        : (phase28_destination_probe
            ? destination_phase == PHASE28_DESTINATION_OFFSET : destination_phase == 0u);
    if (!esp_ptr_internal(state->source) || !esp_ptr_internal(state->stage) ||
        !esp_ptr_external_ram(state->storage) ||
        (((uintptr_t)state->source | (uintptr_t)state->stage) & 31u) != 0u ||
        !destination_phase_ok) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"memory_placement_or_alignment\",\"radio_initialized\":false}\n");
        return false;
    }
    for (size_t i = 0; i < SOURCE_PERIOD; ++i) {
        state->source[i] = aligned_psram_probe ? aligned_sample_byte(i) : sample_byte(i);
    }
    state->expected_crc = expected_crc32(false);
    memset(state->stage, 0, BATCH_BYTES);
    memset(state->storage, 0xa5, state->destination_prefix_bytes);
    memset(state->destination, 0, destination_bytes);
    memset(state->destination + destination_guard_offset(state), 0x5a, GUARD_BYTES);
    state->internal_free_after_alloc = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    state->internal_largest_after_alloc = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    state->psram_free_after_alloc = heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    state->psram_largest_after_alloc = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);

    state->frame_dma_backlog = frame_mode
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
        ? (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 ? 4u : 1u)
#else
        ? ((mode == COPY_MODE_FRAME_BACKLOG2 || aligned_psram_probe ||
            aligned_destination_probe) ? 2u : 1u)
#endif
        : 0u;
    const async_memcpy_config_t config = {
        .backlog = frame_mode ? state->frame_dma_backlog : 1u,
        .dma_burst_size = frame_mode ? 0u : 32u,
    };
    const int64_t begin = esp_timer_get_time();
    const esp_err_t error = esp_async_memcpy_install_gdma_ahb(
        &config, frame_mode ? &state->frame_dma : &state->batch_dma);
    if (frame_mode) {
        state->frame_dma_install_us = esp_timer_get_time() - begin;
    } else {
        state->batch_dma_install_us = esp_timer_get_time() - begin;
    }
    if (error != ESP_OK) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"install_dma\",\"mode\":\"%s\",\"error\":\"%s\",\"radio_initialized\":false}\n",
               frame_mode ? "frame" : "cpu_batch", esp_err_to_name(error));
        return false;
    }
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL)
    if (frame_mode) {
        const esp_err_t capture_error = esp_async_memcpy_gdma_set_tx_start_rx_fifo_capture(
            state->frame_dma, true);
        if (capture_error != ESP_OK) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"enable_tx_start_rx_fifo_capture\",\"error\":\"%s\",\"radio_initialized\":false}\n",
                   esp_err_to_name(capture_error));
            return false;
        }
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL)
        const esp_err_t unlock_capture_error = esp_async_memcpy_gdma_set_tx_unlock_rx_fifo_capture(
            state->frame_dma, true);
        if (unlock_capture_error != ESP_OK) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"enable_tx_unlock_rx_fifo_capture\",\"error\":\"%s\",\"radio_initialized\":false}\n",
                   esp_err_to_name(unlock_capture_error));
            return false;
        }
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL)
        const esp_err_t pre_unlock_capture_error = esp_async_memcpy_gdma_set_tx_pre_unlock_rx_fifo_capture(
            state->frame_dma, runtime_tx_pre_unlock_fifo_capture_enabled);
        if (pre_unlock_capture_error != ESP_OK) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"configure_tx_pre_unlock_rx_fifo_capture\",\"error\":\"%s\",\"radio_initialized\":false}\n",
                   esp_err_to_name(pre_unlock_capture_error));
            return false;
        }
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL)
        const esp_err_t rx_done_observer_error = esp_async_memcpy_gdma_set_rx_done_observer(
            state->frame_dma, runtime_rx_done_observer_enabled);
        if (rx_done_observer_error != ESP_OK) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"configure_rx_done_observer\",\"error\":\"%s\",\"radio_initialized\":false}\n",
                   esp_err_to_name(rx_done_observer_error));
            return false;
        }
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL)
        const esp_err_t rx_done_pointer_capture_error = esp_async_memcpy_gdma_set_rx_done_pointer_capture(
            state->frame_dma, runtime_rx_done_pointer_capture_enabled);
        if (rx_done_pointer_capture_error != ESP_OK) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"configure_rx_done_pointer_capture\",\"error\":\"%s\",\"radio_initialized\":false}\n",
                   esp_err_to_name(rx_done_pointer_capture_error));
            return false;
        }
#endif
    }
#endif
    state->internal_free_after_dma_install = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    state->internal_largest_after_dma_install = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    return true;
}

static bool dma_copy(bench_state_t *state, async_memcpy_handle_t dma,
                     uint8_t *destination, const uint8_t *source, size_t length,
                     unsigned trial, const char *path, unsigned operation,
                     uint32_t destination_slot,
                     size_t source_offset,
                     uint32_t *submit_cycles, uint32_t *completion_cycles)
{
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
    uint32_t callbacks_before_start;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks_before_start = state->application_callbacks;
    portEXIT_CRITICAL(&callback_counter_lock);
    const uint32_t current_start_attempt = callbacks_before_start + 1u;
    if (current_start_attempt == 1755u || current_start_attempt == 2854u) {
#ifndef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
        uint32_t selected_prior_completions = callbacks_before_start - (FULL_FRAME_COUNT + 1u);
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
        if (state->boundary_internal_canary_completed && current_start_attempt == 2854u) {
            ++selected_prior_completions;
        }
#endif
        printf("MCOPY {\"type\":\"stack_watermark\",\"stage\":\"before_boundary_snapshot\","
               "\"current_start_attempt\":%" PRIu32 ",\"free_bytes\":%u,"
               "\"radio_initialized\":false}\n",
               current_start_attempt, (unsigned)uxTaskGetStackHighWaterMark(NULL));
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL
        printf("MCOPY {\"type\":\"boundary_snapshot\",\"current_start_attempt\":%" PRIu32
               ",\"global_prior_completions\":%" PRIu32
               ",\"trial\":%u,\"operation_index\":%u,\"reset_mode\":\"NONE\",",
               current_start_attempt, callbacks_before_start, trial, operation);
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL)
        printf("MCOPY {\"type\":\"boundary_snapshot\",\"current_start_attempt\":%" PRIu32
               ",\"global_prior_completions\":%" PRIu32
               ",\"trial\":%u,\"operation_index\":%u,\"reset_mode\":\"BOUNDARY_DUAL_ORDER\","
               "\"reset_sequence_order\":\"%s\",\"first_reset_channel\":\"%s\","
               "\"selected_reset_channel\":\"%s\",\"selected_mask\":%" PRIu32 ",",
               current_start_attempt, callbacks_before_start, trial, operation,
               state->boundary_dual_reset_order == 0u ? "RX-TX" : "TX-RX",
               state->boundary_dual_reset_order == 0u ? "RX" : "TX",
               state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX",
               state->selective_reset_mask);
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL)
        printf("MCOPY {\"type\":\"boundary_snapshot\",\"current_start_attempt\":%" PRIu32
               ",\"global_prior_completions\":%" PRIu32
               ",\"trial\":%u,\"operation_index\":%u,"
               "\"reset_mode\":\"BOUNDARY_SELECTIVE\",\"selected_reset_channel\":\"%s\",",
               current_start_attempt, callbacks_before_start, trial, operation,
               state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL)
        if (state->selective_reset_mask == 0u) {
            printf("MCOPY {\"type\":\"boundary_snapshot\",\"current_start_attempt\":%" PRIu32
                   ",\"global_prior_completions\":%" PRIu32
                   ",\"trial\":%u,\"operation_index\":%u,\"reset_mode\":\"NONE\",",
                   current_start_attempt, callbacks_before_start, trial, operation);
        } else {
            printf("MCOPY {\"type\":\"boundary_snapshot\",\"current_start_attempt\":%" PRIu32
                   ",\"global_prior_completions\":%" PRIu32
                   ",\"unreset_channel_prior_completions\":%" PRIu32
                   ",\"selected_channel_prior_completions\":%" PRIu32
                   ",\"unreset_channel_pending_attempt_age\":%" PRIu32
                   ",\"selected_channel_pending_attempt_age\":%" PRIu32
                   ",\"trial\":%u,\"operation_index\":%u,\"selected_reset_channel\":\"%s\",",
                   current_start_attempt, callbacks_before_start, callbacks_before_start,
                   selected_prior_completions, callbacks_before_start + 1u,
                   selected_prior_completions + 1u, trial, operation,
                   state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX");
        }
#else
        {
            printf("MCOPY {\"type\":\"boundary_snapshot\",\"current_start_attempt\":%" PRIu32
                   ",\"global_prior_completions\":%" PRIu32
                   ",\"unreset_channel_prior_completions\":%" PRIu32
                   ",\"selected_channel_prior_completions\":%" PRIu32
                   ",\"unreset_channel_pending_attempt_age\":%" PRIu32
                   ",\"selected_channel_pending_attempt_age\":%" PRIu32
                   ",\"trial\":%u,\"operation_index\":%u,\"selected_reset_channel\":\"%s\",",
                   current_start_attempt, callbacks_before_start, callbacks_before_start,
                   selected_prior_completions, callbacks_before_start + 1u,
                   selected_prior_completions + 1u, trial, operation,
                   state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX");
        }
#endif
        print_gdma_snapshot_json(dma);
        printf(",\"radio_initialized\":false}\n");
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL
        if (current_start_attempt == 1755u && state->boundary_internal_canary_enabled) {
            if (!run_boundary_no_reset_checkpoint(state, "before", 1754u) ||
                !run_boundary_internal_canary(state) ||
                !run_boundary_no_reset_checkpoint(state, "after_canary", 1755u)) {
                return false;
            }
        }
#else
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
        if (current_start_attempt == 1755u) {
            state->boundary_dual_reset_step = 1u;
            state->selective_reset_mask = state->boundary_dual_reset_order == 0u
                ? ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX : ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX;
            if (!reset_selected_channel_at_boundary(state, current_start_attempt, trial, operation)) {
                return false;
            }
            state->boundary_dual_reset_step = 2u;
            state->selective_reset_mask = state->boundary_dual_reset_order == 0u
                ? ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX : ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX;
            if (!reset_selected_channel_at_boundary(state, current_start_attempt, trial, operation)) {
                return false;
            }
            if (state->boundary_internal_canary_enabled && !run_boundary_internal_canary(state)) {
                return false;
            }
        }
#else
        if (current_start_attempt == 1755u &&
            !reset_selected_channel_at_boundary(state, current_start_attempt, trial, operation)) {
            return false;
        }
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL)
        if (current_start_attempt == 1755u && state->boundary_internal_canary_enabled &&
            !run_boundary_internal_canary(state)) {
            return false;
        }
#endif
#endif
#endif
#endif
    }
#endif
    const uint32_t start = esp_cpu_get_cycle_count();
    const uint32_t submit_start = esp_cpu_get_cycle_count();
    state->dma_may_be_active = true;
    const esp_err_t error = esp_async_memcpy(dma, destination, (void *)source, length,
                                             dma_complete, state);
    *submit_cycles = esp_cpu_get_cycle_count() - submit_start;
    if (error != ESP_OK) {
        state->dma_may_be_active = false;
        printf("MCOPY {\"type\":\"error\",\"stage\":\"dma_submit\",\"error\":\"%s\",\"radio_initialized\":false}\n",
               esp_err_to_name(error));
        return false;
    }
    if (xSemaphoreTake(state->completion, pdMS_TO_TICKS(5000)) != pdTRUE) {
        uint32_t callbacks;
        uint32_t give_failures;
        portENTER_CRITICAL(&callback_counter_lock);
        callbacks = state->application_callbacks;
        give_failures = state->semaphore_give_failures;
        portEXIT_CRITICAL(&callback_counter_lock);
        printf("MCOPY {\"type\":\"error\",\"stage\":\"dma_completion_timeout\",\"trial\":%u,\"path\":\"%s\","
               "\"operation_index\":%u,\"destination_slot\":%" PRIu32 ","
               "\"src_offset\":%u,\"dst_offset\":%u,\"dst_address\":\"0x%" PRIXPTR "\","
               "\"dst_phase_mod32\":%u,\"bytes\":%u,"
               "\"application_callbacks\":%" PRIu32 ",\"semaphore_give_failures\":%" PRIu32 ","
               "\"callback_timeout_ms\":5000,",
               trial, path, operation, destination_slot, (unsigned)source_offset,
               (unsigned)(destination - state->destination), (uintptr_t)destination,
               (unsigned)((uintptr_t)destination & 31u),
               (unsigned)length,
               callbacks, give_failures);
        print_heap_samples_array(state);
#ifdef PSRAM_COPY_BENCH_GDMA_DIAG
        printf(",");
        print_gdma_snapshot_json(state->frame_dma);
#endif
        printf(",\"radio_initialized\":false}\n");
        return false;
    }
    state->dma_may_be_active = false;
    *completion_cycles = esp_cpu_get_cycle_count() - start;
    return true;
}

static bool finish_trial(bench_state_t *state, const char *path, unsigned trial,
                         size_t operation_count, size_t dma_operation_count,
                         size_t transfer_bytes, uint32_t tail_cycles, uint32_t *latency,
                         uint32_t *submission, uint32_t *staging,
                         size_t metric_count, int64_t elapsed_us, bool permuted,
                         bool aligned_destination, bool phase28_destination,
                         bool phasecycle_gap_destination,
                         unsigned destination_rotation,
                         unsigned source_rotation,
                         size_t destination_stride)
{
    uint32_t actual_crc = 0;
    const uint32_t data_errors = aligned_destination
        ? verify_strided_destination_content(state, &actual_crc, destination_stride,
                                             destination_rotation, source_rotation)
        : verify_content(state, &actual_crc, permuted);
    const guard_check_t guards = verify_guards(state);
    const bool guards_ok = guards.prefix_errors == 0u && guards.trailing_errors == 0u;
    const uint32_t expected_crc = state->expected_crc;
    const cycle_stats_t latency_stats = stats(latency, metric_count);
    const cycle_stats_t submission_stats = stats(submission, dma_operation_count);
    const cycle_stats_t staging_stats = stats(staging, strcmp(path, "dma_batch8") == 0 ? dma_operation_count : 0u);
    const uint64_t rate = elapsed_us > 0 ? ((uint64_t)transfer_bytes * 1000000u) / (uint64_t)elapsed_us : 0u;
    const bool pass = data_errors == 0u && guards_ok && actual_crc == expected_crc;
    uint32_t callbacks;
    uint32_t give_failures;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks = state->application_callbacks;
    give_failures = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    const char *destination_mapping = permuted ? "source_frame_i_to_slot_7i_mod_1098" : "sequential";
    if (aligned_destination) {
        if (phasecycle_gap_destination) {
#ifdef V420_STRIDE_ROTATION_CONTROL
            destination_mapping = trial == 0u
                ? "sequential_1084_byte_stride_phase_cycling_psram_baseline"
                : "runtime_stride_pre_rotation_then_three_slot_post_boundary_rotation";
#else
            if (source_rotation == 1u && destination_rotation == 8u) {
                destination_mapping = "source_frame_i_plus_1_mod_1098_to_slot_i_plus_8_mod_1098_at_1084_byte_stride";
            } else if (destination_rotation == 3u && source_rotation == 0u) {
                destination_mapping = "source_frame_i_to_slot_i_plus_3_after_operation_655_mod_1098_at_1084_byte_stride";
            } else if (destination_rotation == 1u) {
                destination_mapping = "source_frame_i_to_slot_i_plus_1_mod_1098_at_1084_byte_stride";
            } else if (destination_rotation == 8u) {
                destination_mapping = "source_frame_i_to_slot_i_plus_8_mod_1098_at_1084_byte_stride";
            } else {
                destination_mapping = "sequential_1084_byte_stride_phase_cycling_psram_destination";
            }
#endif
        } else if (phase28_destination) {
            destination_mapping = "sequential_1056_byte_stride_phase28_psram_destination";
        } else {
            destination_mapping = "sequential_1056_byte_stride_aligned_psram_destination";
        }
    }
    printf("MCOPY {\"type\":\"trial\",\"path\":\"%s\",\"trial\":%u,\"destination_mapping\":\"%s\","
           "\"result\":\"%s\",\"bytes\":%u,\"destination_span_bytes\":%u,\"operations\":%u,"
           "\"dma_operations\":%u,\"elapsed_us\":%" PRId64 ",\"bytes_per_second\":%" PRIu64 ","
           "\"latency_p50_cycles\":%" PRIu32 ",\"latency_p95_cycles\":%" PRIu32 ",\"latency_max_cycles\":%" PRIu32 ","
           "\"submission_p50_cycles\":%" PRIu32 ",\"submission_p95_cycles\":%" PRIu32 ",\"submission_max_cycles\":%" PRIu32 ","
           "\"staging_p50_cycles\":%" PRIu32 ",\"staging_p95_cycles\":%" PRIu32 ",\"staging_max_cycles\":%" PRIu32 ","
           "\"application_callbacks\":%" PRIu32 ",\"semaphore_give_failures\":%" PRIu32 ","
           "\"tail_cpu_cycles\":%" PRIu32 ",\"expected_crc32\":\"%08" PRIX32 "\","
           "\"actual_crc32\":\"%08" PRIX32 "\",\"data_errors\":%" PRIu32 ","
           "\"guards_ok\":%s,\"prefix_canary_errors\":%" PRIu32 ","
           "\"trailing_canary_errors\":%" PRIu32 ","
           "\"first_prefix_canary_error_offset\":%" PRIu32 ","
           "\"first_trailing_canary_error_offset\":%" PRIu32,
           path, trial, destination_mapping,
           pass ? "PASS" : "FAIL", (unsigned)transfer_bytes,
           (unsigned)destination_guard_offset(state),
           (unsigned)operation_count, (unsigned)dma_operation_count, elapsed_us, rate,
           latency_stats.p50, latency_stats.p95, latency_stats.maximum,
           submission_stats.p50, submission_stats.p95, submission_stats.maximum,
           staging_stats.p50, staging_stats.p95, staging_stats.maximum,
           callbacks, give_failures, tail_cycles, expected_crc, actual_crc, data_errors,
           guards_ok ? "true" : "false", guards.prefix_errors, guards.trailing_errors,
           guards.first_prefix_error, guards.first_trailing_error);
#ifdef V420_STRIDE_ROTATION_CONTROL
    printf(",\"destination_stride_bytes\":%u,\"logical_destination_span_bytes\":%u"
           ",\"destination_base_shift_bytes\":%u"
           ",\"destination_rotation_before_boundary\":%u"
           ",\"destination_rotation_after_boundary\":%u"
           ",\"destination_guard_offset_bytes\":%u"
           ",\"destination_capacity_bytes\":%u",
           (unsigned)destination_stride, (unsigned)destination_guard_offset(state),
           trial == 0u ? 0u : (unsigned)state->post_canary_destination_base_shift_bytes,
           trial == 0u ? 0u : runtime_pre_boundary_destination_rotation,
           trial == 0u ? 0u : 3u,
           (unsigned)destination_guard_offset(state),
           (unsigned)state->destination_capacity_bytes);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_DIAG
    printf(",");
    if (state->frame_dma) {
        print_gdma_snapshot_json(state->frame_dma);
    } else {
        printf("\"gdma_snapshot\":null");
    }
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
    printf(",\"unique_payload_bytes\":%u,\"mapping_cycle_operations\":%u"
           ",\"full_mapping_cycles\":%u,\"partial_cycle_operations\":%u",
           (unsigned)TOTAL_BYTES, (unsigned)(FULL_FRAME_COUNT + 1u),
           (unsigned)(operation_count / (FULL_FRAME_COUNT + 1u)),
           (unsigned)(operation_count % (FULL_FRAME_COUNT + 1u)));
#endif
    printf(",\"radio_initialized\":false}\n");
    return pass;
}

#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
static bool finish_operation_651_prefix_trial(bench_state_t *state, unsigned trial,
                                               size_t operation_count,
                                               int64_t elapsed_us,
                                               size_t destination_stride)
{
    uint32_t data_errors = 0u;
    uint32_t expected_crc = UINT32_MAX;
    uint32_t actual_crc = UINT32_MAX;
    size_t cursor = 0u;
    const size_t span_bytes = state->destination_span_bytes;
    const unsigned rotation = runtime_pre_boundary_destination_rotation;

    for (size_t operation = 0u; operation < operation_count; ++operation) {
        const size_t slot = operation + rotation;
        const intptr_t nominal_offset = (intptr_t)operation_651_prefix_destination_offset(slot);
        const intptr_t signed_offset = nominal_offset +
            ((operation == 651u) ? state->operation_651_bias_bytes : 0);
        if (signed_offset < 0 || (size_t)signed_offset < cursor ||
            (size_t)signed_offset + FRAME_BYTES > span_bytes) {
            ++data_errors;
            continue;
        }
        const size_t destination_offset = (size_t)signed_offset;
        for (; cursor < destination_offset; ++cursor) {
            if (state->destination[cursor] != 0u) {
                ++data_errors;
            }
        }
        const size_t source_offset = (operation * FRAME_BYTES) % SOURCE_PERIOD;
        for (size_t byte_index = 0u; byte_index < FRAME_BYTES; ++byte_index) {
            const uint8_t expected = sample_byte(source_offset + byte_index);
            const uint8_t actual = state->destination[destination_offset + byte_index];
            if (actual != expected) {
                ++data_errors;
            }
            expected_crc = crc32_update(expected_crc, &expected, 1u);
            actual_crc = crc32_update(actual_crc, &actual, 1u);
        }
        cursor = destination_offset + FRAME_BYTES;
    }
    for (; cursor < span_bytes; ++cursor) {
        if (state->destination[cursor] != 0u) {
            ++data_errors;
        }
    }
    expected_crc = ~expected_crc;
    actual_crc = ~actual_crc;

    const guard_check_t guards = verify_guards(state);
    const bool guards_ok = guards.prefix_errors == 0u && guards.trailing_errors == 0u;
    uint32_t callbacks;
    uint32_t give_failures;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks = state->application_callbacks;
    give_failures = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    const size_t transfer_bytes = operation_count * FRAME_BYTES;
    const cycle_stats_t latency_stats = stats(state->latency, operation_count);
    const cycle_stats_t submission_stats = stats(state->submission, operation_count);
    const uint64_t rate = elapsed_us > 0
        ? ((uint64_t)transfer_bytes * 1000000u) / (uint64_t)elapsed_us : 0u;
    const bool pass = data_errors == 0u && guards_ok && actual_crc == expected_crc &&
                      callbacks == FULL_FRAME_COUNT + 1u + operation_count &&
                      give_failures == 0u;

    printf("MCOPY {\"type\":\"trial\",\"path\":\"dma_frame_phasecycle_gap_destination\","
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
           "\"trial\":%u,\"destination_mapping\":\"runtime_op651_three_window_verified_prefix\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
           "\"trial\":%u,\"destination_mapping\":\"runtime_op651_head_pitch_window_verified_prefix\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL)
           "\"trial\":%u,\"destination_mapping\":\"runtime_op651_local_history_order_verified_prefix\","
#else
           "\"trial\":%u,\"destination_mapping\":\"runtime_op651_one_byte_crossover_verified_prefix\","
#endif
           "\"result\":\"%s\",\"verified_prefix\":true,"
           "\"verified_through_operation_index\":652,\"complete_mapped_epoch\":false,"
           "\"operations\":%u,\"dma_operations\":%u,\"bytes\":%u,"
           "\"elapsed_us\":%" PRId64 ",\"bytes_per_second\":%" PRIu64 ","
           "\"latency_p50_cycles\":%" PRIu32 ",\"latency_p95_cycles\":%" PRIu32 ","
           "\"latency_max_cycles\":%" PRIu32 ",\"submission_p50_cycles\":%" PRIu32 ","
           "\"submission_p95_cycles\":%" PRIu32 ",\"submission_max_cycles\":%" PRIu32 ","
           "\"application_callbacks\":%" PRIu32 ",\"semaphore_give_failures\":%" PRIu32 ","
           "\"expected_crc32\":\"%08" PRIX32 "\",\"actual_crc32\":\"%08" PRIX32 "\","
           "\"data_errors\":%" PRIu32 ",\"guards_ok\":%s,"
           "\"prefix_canary_errors\":%" PRIu32 ",\"trailing_canary_errors\":%" PRIu32 ","
           "\"destination_stride_bytes\":%u,\"destination_base_shift_bytes\":%u,"
           "\"destination_rotation_before_boundary\":%u,"
           "\"planned_destination_rotation_after_boundary\":3,"
           "\"operation_651_bias_bytes\":%d,"
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
           "\"history_order\":\"%s\","
#endif
           "\"boundary_reached\":false,"
           "\"boundary_reset_calls\":0,\"boundary_canary_count\":0",
           trial, pass ? "PASS" : "FAIL", (unsigned)operation_count,
           (unsigned)operation_count, (unsigned)transfer_bytes, elapsed_us, rate,
           latency_stats.p50, latency_stats.p95, latency_stats.maximum,
           submission_stats.p50, submission_stats.p95, submission_stats.maximum,
           callbacks, give_failures, expected_crc, actual_crc, data_errors,
           guards_ok ? "true" : "false", guards.prefix_errors, guards.trailing_errors,
           (unsigned)destination_stride, (unsigned)runtime_destination_base_shift_bytes,
           rotation, state->operation_651_bias_bytes
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
           , operation_651_history_order_name()
#endif
           );
#ifdef PSRAM_COPY_BENCH_GDMA_DIAG
    printf(",");
    print_gdma_snapshot_json(state->frame_dma);
#else
    printf(",\"gdma_snapshot\":null");
#endif
    printf(",\"radio_initialized\":false}\n");
    return pass;
}
#endif

static bool trial_cpu(bench_state_t *state, unsigned trial)
{
    memset(state->destination, 0, TOTAL_BYTES);
    size_t output = 0;
    int64_t begin = esp_timer_get_time();
    for (unsigned frame = 0; frame < FULL_FRAME_COUNT; ++frame) {
        const size_t source_offset = ((size_t)frame * FRAME_BYTES) % SOURCE_PERIOD;
        const uint32_t start = esp_cpu_get_cycle_count();
        memcpy(state->destination + output, state->source + source_offset, FRAME_BYTES);
        state->latency[frame] = esp_cpu_get_cycle_count() - start;
        output += FRAME_BYTES;
    }
    const size_t last_offset = ((size_t)FULL_FRAME_COUNT * FRAME_BYTES) % SOURCE_PERIOD;
    const uint32_t last_start = esp_cpu_get_cycle_count();
    memcpy(state->destination + output, state->source + last_offset, LAST_FRAME_BYTES);
    state->latency[FULL_FRAME_COUNT] = esp_cpu_get_cycle_count() - last_start;
    const int64_t elapsed = esp_timer_get_time() - begin;
    return finish_trial(state, "cpu_frame", trial, FULL_FRAME_COUNT + 1u, 0u,
                        TOTAL_BYTES, 0u,
                        state->latency, state->submission, state->staging,
                        FULL_FRAME_COUNT + 1u, elapsed, false, false, false, false, false,
                        0u, FRAME_BYTES);
}

static bool trial_frame_dma(bench_state_t *state, unsigned trial, bool permuted,
                            bool aligned_destination, bool phase28_destination,
                            bool phasecycle_gap_destination,
                            unsigned destination_rotation,
                            unsigned source_rotation)
{
    memset(state->destination, 0, state->destination_capacity_bytes);
#ifdef V420_STRIDE_ROTATION_CONTROL
    memset(state->destination + destination_guard_offset(state), 0x5au, GUARD_BYTES);
#endif
    record_heap_sample(state, trial, 0u);
    int64_t begin = esp_timer_get_time();
    const char *path = phasecycle_gap_destination ? "dma_frame_phasecycle_gap_destination"
        : (phase28_destination ? "dma_frame_phase28_destination"
           : (aligned_destination ? "dma_frame_aligned_destination" : "dma_frame"));
    const size_t destination_stride = phasecycle_gap_destination
        ? PHASECYCLE_GAP_DESTINATION_STRIDE
        : (aligned_destination ? ALIGNED_DESTINATION_FRAME_STRIDE : FRAME_BYTES);
    for (unsigned frame = 0; frame < FULL_FRAME_COUNT; ++frame) {
        const size_t source_frame = ((size_t)frame + source_rotation) % FULL_FRAME_COUNT;
        const size_t source_offset = (source_frame * FRAME_BYTES) % SOURCE_PERIOD;
        const size_t destination_slot = permuted
            ? ((size_t)DESTINATION_PERMUTATION_FACTOR * frame) % FULL_FRAME_COUNT
            : ((size_t)frame + destination_rotation) % FULL_FRAME_COUNT;
        size_t destination_offset = destination_slot * destination_stride;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
        if (state->op651_prefix_mode && trial == 1u) {
            destination_offset = operation_651_prefix_destination_offset(destination_slot);
        }
#endif
        if (!dma_copy(state, state->frame_dma, state->destination + destination_offset,
                      state->source + source_offset, FRAME_BYTES,
                      trial, path, frame, destination_slot,
                      source_offset,
                      &state->submission[frame], &state->latency[frame])) {
            return false;
        }
        if (((frame + 1u) % HEAP_SAMPLE_INTERVAL) == 0u) {
            record_heap_sample(state, trial, frame + 1u);
        }
    }
    const size_t last_offset = ((size_t)FULL_FRAME_COUNT * FRAME_BYTES) % SOURCE_PERIOD;
    const size_t last_destination_offset = FULL_FRAME_COUNT * destination_stride;
    if (!dma_copy(state, state->frame_dma, state->destination + last_destination_offset,
                  state->source + last_offset, LAST_FRAME_BYTES,
                  trial, path, FULL_FRAME_COUNT,
                  FULL_FRAME_COUNT,
                  last_offset,
                  &state->submission[FULL_FRAME_COUNT], &state->latency[FULL_FRAME_COUNT])) {
        return false;
    }
    record_heap_sample(state, trial, FULL_FRAME_COUNT + 1u);
    const int64_t elapsed = esp_timer_get_time() - begin;
    return finish_trial(state, path, trial, FULL_FRAME_COUNT + 1u,
                        FULL_FRAME_COUNT + 1u, TOTAL_BYTES, 0u, state->latency,
                        state->submission, state->staging, FULL_FRAME_COUNT + 1u, elapsed,
                        permuted, aligned_destination, phase28_destination,
                        phasecycle_gap_destination, destination_rotation, source_rotation,
                        destination_stride);
}

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
static bool trial_frame_dma_reset_interval(bench_state_t *state, unsigned trial,
                                           size_t operation_count)
{
    if (operation_count == 0u || operation_count > MAX_OPS) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"reset_interval_bounds\","
               "\"operations\":%u,\"max_operations\":%u,\"radio_initialized\":false}\n",
               (unsigned)operation_count, (unsigned)MAX_OPS);
        return false;
    }
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
    const size_t mapped_destination_base_shift_bytes = state->post_canary_destination_base_shift_bytes;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 87u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 86u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 85u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 84u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 52u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 48u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 44u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 40u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL)
    const size_t mapped_destination_base_shift_bytes = 36u;
#else
    const size_t mapped_destination_base_shift_bytes = 32u;
#endif
    if (trial == 1u) {
        state->destination += mapped_destination_base_shift_bytes;
        state->destination_prefix_bytes += mapped_destination_base_shift_bytes;
#ifdef V420_STRIDE_ROTATION_CONTROL
        state->destination_span_bytes = phasecycle_gap_destination_span_bytes(
            runtime_phasecycle_destination_stride_bytes);
#endif
        memset(state->storage, 0xa5, state->destination_prefix_bytes);
        memset(state->destination, 0, state->destination_capacity_bytes);
        memset(state->destination + destination_guard_offset(state), 0x5au, GUARD_BYTES);
    } else if (trial == 0u) {
        memset(state->destination, 0, state->destination_capacity_bytes);
        memset(state->destination + destination_guard_offset(state), 0x5au, GUARD_BYTES);
    }
#else
    if (trial == 0u) {
        memset(state->destination, 0, state->destination_capacity_bytes);
    }
#endif
    record_heap_sample(state, trial, 0u);
    const int64_t begin = esp_timer_get_time();
    const char *path = "dma_frame_phasecycle_gap_destination";
#ifdef V420_STRIDE_ROTATION_CONTROL
    const size_t destination_stride = runtime_phasecycle_destination_stride_bytes;
#else
    const size_t destination_stride = PHASECYCLE_GAP_DESTINATION_STRIDE;
#endif
    const size_t cycle_operations = FULL_FRAME_COUNT + 1u;
    const unsigned destination_rotation =
#if defined(V420_STRIDE_ROTATION_CONTROL)
        3u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL)
        3u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL)
        2u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL)
        1u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL)
        1u;
#else
        0u;
#endif
    state->expected_crc = expected_phasecycle_gap_mapped_crc32(destination_rotation, 0u);
    for (size_t operation = 0; operation < operation_count; ++operation) {
        const size_t cycle_operation = operation % cycle_operations;
        const bool tail = cycle_operation == FULL_FRAME_COUNT;
        const size_t source_offset = (cycle_operation * FRAME_BYTES) % SOURCE_PERIOD;
        const unsigned operation_rotation =
#if defined(V420_STRIDE_ROTATION_CONTROL)
            operation >= 655u ? 3u : runtime_pre_boundary_destination_rotation;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL)
            operation >= 655u ? 3u : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL)
            operation >= 655u ? 2u : 0u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL)
            operation >= 655u ? 1u : 0u;
#else
            destination_rotation;
#endif
        const size_t destination_slot = tail ? FULL_FRAME_COUNT
            : (cycle_operation + operation_rotation) % FULL_FRAME_COUNT;
        size_t destination_offset = destination_slot * destination_stride;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
        if (state->op651_prefix_mode && trial == 1u) {
            destination_offset = operation_651_prefix_destination_offset(destination_slot);
        }
#endif
        const size_t length = tail ? LAST_FRAME_BYTES : FRAME_BYTES;
        uint8_t *operation_destination = state->destination + destination_offset;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
        if (state->op651_prefix_mode && trial == 1u && operation == 651u) {
            operation_destination += state->operation_651_bias_bytes;
        }
#endif
        if (!dma_copy(state, state->frame_dma, operation_destination,
                      state->source + source_offset, length, trial, path,
                      (unsigned)operation, (uint32_t)destination_slot, source_offset,
                      &state->submission[operation], &state->latency[operation])) {
            return false;
        }
        if (((operation + 1u) % HEAP_SAMPLE_INTERVAL) == 0u) {
            record_heap_sample(state, trial, (unsigned)(operation + 1u));
        }
    }
    if ((operation_count % HEAP_SAMPLE_INTERVAL) != 0u) {
        record_heap_sample(state, trial, (unsigned)operation_count);
    }
    const int64_t elapsed = esp_timer_get_time() - begin;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
    if (state->op651_prefix_mode && trial == 1u) {
        return finish_operation_651_prefix_trial(state, trial, operation_count,
                                                  elapsed, destination_stride);
    }
#endif
    return finish_trial(state, path, trial, operation_count, operation_count,
                        phasecycle_gap_bytes_for_operations(operation_count), 0u,
                        state->latency, state->submission, state->staging,
                        operation_count, elapsed, false, true, false, true,
                        destination_rotation, 0u, destination_stride);
}
#endif

static bool trial_frame_aligned_psram(bench_state_t *state, unsigned trial)
{
    memset(state->destination, 0, ALIGNMENT_PROBE_RING_BYTES);
    memset(state->storage, 0xa5, GUARD_BYTES);
    memset(state->destination + ALIGNMENT_PROBE_RING_BYTES, 0x5a, GUARD_BYTES);
    record_heap_sample(state, trial, 0u);
    const int64_t begin = esp_timer_get_time();
    for (unsigned operation = 0; operation < ALIGNMENT_PROBE_OPERATIONS; ++operation) {
        const size_t source_slot = ((size_t)operation * 32u) % ALIGNMENT_PROBE_SOURCE_SLOTS;
        const size_t source_offset = source_slot * 32u;
        const size_t destination_slot = operation % ALIGNMENT_PROBE_RING_SLOTS;
        uint8_t *destination = state->destination + destination_slot * ALIGNMENT_PROBE_COPY_BYTES;
        if (!dma_copy(state, state->frame_dma, destination, state->source + source_offset,
                      ALIGNMENT_PROBE_COPY_BYTES, trial, "dma_aligned_psram", operation,
                      destination_slot, source_offset,
                      &state->submission[operation], &state->latency[operation])) {
            return false;
        }
        if (((operation + 1u) % HEAP_SAMPLE_INTERVAL) == 0u) {
            record_heap_sample(state, trial, operation + 1u);
        }
    }
    if ((ALIGNMENT_PROBE_OPERATIONS % HEAP_SAMPLE_INTERVAL) != 0u) {
        record_heap_sample(state, trial, ALIGNMENT_PROBE_OPERATIONS);
    }
    const int64_t elapsed = esp_timer_get_time() - begin;

    uint32_t data_errors = 0u;
    uint32_t expected_crc = UINT32_MAX;
    for (unsigned slot = 0; slot < ALIGNMENT_PROBE_RING_SLOTS; ++slot) {
        const unsigned last_operation = ALIGNMENT_PROBE_OPERATIONS - ALIGNMENT_PROBE_RING_SLOTS + slot;
        const size_t source_slot = ((size_t)last_operation * 32u) % ALIGNMENT_PROBE_SOURCE_SLOTS;
        const uint8_t *expected = state->source + source_slot * 32u;
        const uint8_t *actual = state->destination + slot * ALIGNMENT_PROBE_COPY_BYTES;
        for (size_t i = 0; i < ALIGNMENT_PROBE_COPY_BYTES; ++i) {
            if (actual[i] != expected[i]) {
                ++data_errors;
            }
        }
        expected_crc = crc32_update(expected_crc, expected, ALIGNMENT_PROBE_COPY_BYTES);
    }
    expected_crc = ~expected_crc;
    const uint32_t actual_crc = crc32_bytes(state->destination, ALIGNMENT_PROBE_RING_BYTES);
    bool guards_ok = true;
    for (size_t i = 0; i < GUARD_BYTES; ++i) {
        if (state->storage[i] != 0xa5u ||
            state->destination[ALIGNMENT_PROBE_RING_BYTES + i] != 0x5au) {
            guards_ok = false;
        }
    }
    const cycle_stats_t latency_stats = stats(state->latency, ALIGNMENT_PROBE_OPERATIONS);
    const cycle_stats_t submission_stats = stats(state->submission, ALIGNMENT_PROBE_OPERATIONS);
    uint32_t callbacks;
    uint32_t give_failures;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks = state->application_callbacks;
    give_failures = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    const bool pass = data_errors == 0u && guards_ok && actual_crc == expected_crc;
    const uint64_t rate = elapsed > 0
        ? ((uint64_t)ALIGNMENT_PROBE_TOTAL_BYTES * 1000000u) / (uint64_t)elapsed : 0u;
    printf("MCOPY {\"type\":\"trial\",\"path\":\"dma_aligned_psram\",\"trial\":%u,"
           "\"destination_mapping\":\"sequential_32_slot_aligned_psram_ring\","
           "\"result\":\"%s\",\"bytes\":%u,\"operations\":%u,\"dma_operations\":%u,"
           "\"destination_bytes\":%u,\"copy_bytes\":%u,\"elapsed_us\":%" PRId64 ","
           "\"bytes_per_second\":%" PRIu64 ",\"latency_p50_cycles\":%" PRIu32 ","
           "\"latency_p95_cycles\":%" PRIu32 ",\"latency_max_cycles\":%" PRIu32 ","
           "\"submission_p50_cycles\":%" PRIu32 ",\"submission_p95_cycles\":%" PRIu32 ","
           "\"submission_max_cycles\":%" PRIu32 ",\"application_callbacks\":%" PRIu32 ","
           "\"semaphore_give_failures\":%" PRIu32 ",\"expected_crc32\":\"%08" PRIX32 "\","
           "\"actual_crc32\":\"%08" PRIX32 "\",\"data_errors\":%" PRIu32 ","
            "\"guards_ok\":%s",
           trial, pass ? "PASS" : "FAIL", (unsigned)ALIGNMENT_PROBE_TOTAL_BYTES,
           (unsigned)ALIGNMENT_PROBE_OPERATIONS, (unsigned)ALIGNMENT_PROBE_OPERATIONS,
           (unsigned)ALIGNMENT_PROBE_RING_BYTES, (unsigned)ALIGNMENT_PROBE_COPY_BYTES,
           elapsed, rate, latency_stats.p50, latency_stats.p95, latency_stats.maximum,
           submission_stats.p50, submission_stats.p95, submission_stats.maximum,
           callbacks, give_failures, expected_crc, actual_crc, data_errors,
           guards_ok ? "true" : "false");
#ifdef PSRAM_COPY_BENCH_GDMA_DIAG
    printf(",");
    print_gdma_snapshot_json(state->frame_dma);
#else
    printf(",\"gdma_snapshot\":null");
#endif
    printf(",\"radio_initialized\":false}\n");
    return pass;
}

static bool trial_dma_batch(bench_state_t *state, unsigned trial)
{
    memset(state->destination, 0, TOTAL_BYTES);
    size_t output = 0;
    int64_t begin = esp_timer_get_time();
    for (unsigned batch = 0; batch < BATCH_COUNT; ++batch) {
        const size_t source_offset = ((size_t)batch * BATCH_BYTES) % SOURCE_PERIOD;
        const uint32_t stage_start = esp_cpu_get_cycle_count();
        for (unsigned frame = 0; frame < FRAMES_PER_BATCH; ++frame) {
            memcpy(state->stage + frame * FRAME_BYTES,
                   state->source + source_offset + frame * FRAME_BYTES,
                   FRAME_BYTES);
        }
        state->staging[batch] = esp_cpu_get_cycle_count() - stage_start;
        if (!dma_copy(state, state->batch_dma, state->destination + output,
                      state->stage, BATCH_BYTES,
                      trial, "dma_batch8", batch, UINT32_MAX,
                      source_offset,
                      &state->submission[batch], &state->latency[batch])) {
            return false;
        }
        output += BATCH_BYTES;
    }
    const uint32_t tail_start = esp_cpu_get_cycle_count();
    for (unsigned frame = FULL_FRAME_COUNT - TAIL_FULL_FRAMES;
         frame < FULL_FRAME_COUNT; ++frame) {
        const size_t source_offset = ((size_t)frame * FRAME_BYTES) % SOURCE_PERIOD;
        memcpy(state->destination + output, state->source + source_offset, FRAME_BYTES);
        output += FRAME_BYTES;
    }
    const size_t last_offset = ((size_t)FULL_FRAME_COUNT * FRAME_BYTES) % SOURCE_PERIOD;
    memcpy(state->destination + output, state->source + last_offset, LAST_FRAME_BYTES);
    const uint32_t tail_cycles = esp_cpu_get_cycle_count() - tail_start;
    output += LAST_FRAME_BYTES;
    if (output != TOTAL_BYTES) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"batch_byte_count\",\"radio_initialized\":false}\n");
        return false;
    }
    const int64_t elapsed = esp_timer_get_time() - begin;
    return finish_trial(state, "dma_batch8", trial, BATCH_COUNT + TAIL_FULL_FRAMES + 1u,
                        BATCH_COUNT, TOTAL_BYTES, tail_cycles, state->latency, state->submission,
                        state->staging, BATCH_COUNT, elapsed, false, false, false, false, false,
                        0u, FRAME_BYTES);
}

static bool reinstall_frame_dma(bench_state_t *state)
{
    if (state->frame_dma) {
        const esp_err_t uninstall_error = esp_async_memcpy_uninstall(state->frame_dma);
        state->frame_dma = NULL;
        if (uninstall_error != ESP_OK) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"uninstall_frame_dma\",\"error\":\"%s\",\"radio_initialized\":false}\n",
                   esp_err_to_name(uninstall_error));
            return false;
        }
    }
    const async_memcpy_config_t config = {
        .backlog = state->frame_dma_backlog,
        .dma_burst_size = 0u,
    };
    const int64_t begin = esp_timer_get_time();
    const esp_err_t install_error = esp_async_memcpy_install_gdma_ahb(&config, &state->frame_dma);
    state->frame_dma_reinstall_us = esp_timer_get_time() - begin;
    if (install_error != ESP_OK) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"reinstall_frame_dma\",\"error\":\"%s\",\"radio_initialized\":false}\n",
               esp_err_to_name(install_error));
        return false;
    }
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL)
    const esp_err_t capture_error = esp_async_memcpy_gdma_set_tx_start_rx_fifo_capture(
        state->frame_dma, true);
    if (capture_error != ESP_OK) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"reinstall_enable_tx_start_rx_fifo_capture\",\"error\":\"%s\",\"radio_initialized\":false}\n",
               esp_err_to_name(capture_error));
        return false;
    }
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL)
    const esp_err_t unlock_capture_error = esp_async_memcpy_gdma_set_tx_unlock_rx_fifo_capture(
        state->frame_dma, true);
    if (unlock_capture_error != ESP_OK) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"reinstall_enable_tx_unlock_rx_fifo_capture\",\"error\":\"%s\",\"radio_initialized\":false}\n",
               esp_err_to_name(unlock_capture_error));
        return false;
    }
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL)
    const esp_err_t pre_unlock_capture_error = esp_async_memcpy_gdma_set_tx_pre_unlock_rx_fifo_capture(
        state->frame_dma, runtime_tx_pre_unlock_fifo_capture_enabled);
    if (pre_unlock_capture_error != ESP_OK) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"reinstall_configure_tx_pre_unlock_rx_fifo_capture\",\"error\":\"%s\",\"radio_initialized\":false}\n",
               esp_err_to_name(pre_unlock_capture_error));
        return false;
    }
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL)
    const esp_err_t rx_done_observer_error = esp_async_memcpy_gdma_set_rx_done_observer(
        state->frame_dma, runtime_rx_done_observer_enabled);
    if (rx_done_observer_error != ESP_OK) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"reinstall_configure_rx_done_observer\",\"error\":\"%s\",\"radio_initialized\":false}\n",
               esp_err_to_name(rx_done_observer_error));
        return false;
    }
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL)
    const esp_err_t rx_done_pointer_capture_error = esp_async_memcpy_gdma_set_rx_done_pointer_capture(
        state->frame_dma, runtime_rx_done_pointer_capture_enabled);
    if (rx_done_pointer_capture_error != ESP_OK) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"reinstall_configure_rx_done_pointer_capture\",\"error\":\"%s\",\"radio_initialized\":false}\n",
               esp_err_to_name(rx_done_pointer_capture_error));
        return false;
    }
#endif
#endif
    portENTER_CRITICAL(&callback_counter_lock);
    state->application_callbacks = 0u;
    state->semaphore_give_failures = 0u;
    portEXIT_CRITICAL(&callback_counter_lock);
    printf("MCOPY {\"type\":\"reinstall\",\"result\":\"PASS\",\"install_us\":%" PRId64 ","
           "\"backlog\":%" PRIu32 ",\"internal_free\":%u,\"internal_largest\":%u,\"radio_initialized\":false}\n",
           state->frame_dma_reinstall_us, state->frame_dma_backlog,
           (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
           (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
    return true;
}

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL)
static bool reset_frame_dma_channels(bench_state_t *state, unsigned after_trial)
{
    esp_async_memcpy_gdma_debug_stats_t before = {0};
    esp_err_t snapshot_error = ESP_OK;
    const int64_t barrier_deadline_us = esp_timer_get_time() + 5000000;
    while (true) {
        snapshot_error = esp_async_memcpy_gdma_get_debug_stats(state->frame_dma, &before);
        if (snapshot_error != ESP_OK || before.rx_abnormal_eof_count != 0u ||
            before.rx_descriptor_error_count != 0u || before.tx_descriptor_error_count != 0u ||
            before.rx_start_failure_count != 0u || before.tx_start_failure_count != 0u ||
            state->semaphore_give_failures != 0u) {
            break;
        }
        if (before.fsm_state == ESP_ASYNC_MEMCPY_GDMA_FSM_IDLE &&
            before.rx_start_attempt_count == state->application_callbacks &&
            before.tx_start_attempt_count == state->application_callbacks &&
            before.rx_normal_eof_count == state->application_callbacks &&
            before.tx_eof_count == state->application_callbacks) {
            break;
        }
        if (esp_timer_get_time() >= barrier_deadline_us) {
            break;
        }
        vTaskDelay(pdMS_TO_TICKS(1));
    }
    if (snapshot_error != ESP_OK || before.fsm_state != ESP_ASYNC_MEMCPY_GDMA_FSM_IDLE ||
        before.rx_start_attempt_count != state->application_callbacks ||
        before.tx_start_attempt_count != state->application_callbacks ||
        before.rx_normal_eof_count != state->application_callbacks ||
        before.tx_eof_count != state->application_callbacks ||
        before.rx_abnormal_eof_count != 0u || before.rx_descriptor_error_count != 0u ||
        before.tx_descriptor_error_count != 0u || before.rx_start_failure_count != 0u ||
        before.tx_start_failure_count != 0u || state->semaphore_give_failures != 0u) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"channel_reset_idle_barrier\",\"snapshot_error\":%" PRId32
               ",\"fsm_state\":%" PRIu32 ",\"callbacks\":%" PRIu32 ",\"rx_starts\":%" PRIu32
               ",\"tx_starts\":%" PRIu32 ",\"rx_eof\":%" PRIu32 ",\"tx_eof\":%" PRIu32
               ",\"radio_initialized\":false}\n",
               (int32_t)snapshot_error, before.fsm_state, state->application_callbacks,
               before.rx_start_attempt_count, before.tx_start_attempt_count,
               before.rx_normal_eof_count, before.tx_eof_count);
        return false;
    }
    int32_t rx_reset_result = ESP_FAIL;
    int32_t tx_reset_result = ESP_FAIL;
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL
    if (state->selective_reset_mask == 0u) {
        esp_async_memcpy_gdma_debug_stats_t after = {0};
        const esp_err_t after_error = esp_async_memcpy_gdma_get_debug_stats(state->frame_dma, &after);
        const bool counters_unchanged =
            after.rx_start_attempt_count == before.rx_start_attempt_count &&
            after.tx_start_attempt_count == before.tx_start_attempt_count &&
            after.rx_normal_eof_count == before.rx_normal_eof_count &&
            after.tx_eof_count == before.tx_eof_count;
        if (after_error != ESP_OK || !counters_unchanged ||
            after.fsm_state != ESP_ASYNC_MEMCPY_GDMA_FSM_IDLE || state->dma_may_be_active ||
            after.rx_abnormal_eof_count != 0u || after.rx_descriptor_error_count != 0u ||
            after.tx_descriptor_error_count != 0u || after.rx_start_failure_count != 0u ||
            after.tx_start_failure_count != 0u || state->semaphore_give_failures != 0u) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"no_reset_checkpoint_postcheck\",\"snapshot_error\":%" PRId32
                   ",\"radio_initialized\":false}\n", (int32_t)after_error);
            return false;
        }
        printf("MCOPY {\"type\":\"no_reset_checkpoint\",\"result\":\"PASS\",\"after_trial\":%u"
               ",\"reset_mode\":\"NONE\",\"selected_channel\":\"NONE\",\"selected_mask\":0"
               ",\"reset_api_attempted\":false,\"reset_api_calls\":0"
               ",\"rx_reset_disposition\":\"NOT_ATTEMPTED\",\"tx_reset_disposition\":\"NOT_ATTEMPTED\""
               ",\"rx_reset_result\":-2147483648,\"tx_reset_result\":-2147483648"
               ",\"handle_rx_start_attempts_before\":%" PRIu32 ",\"handle_tx_start_attempts_before\":%" PRIu32
               ",\"handle_rx_eof_before\":%" PRIu32 ",\"handle_tx_eof_before\":%" PRIu32
               ",\"application_callbacks_before\":%" PRIu32 ",\"fsm_state_before\":%" PRIu32
               ",\"handle_rx_start_attempts_after\":%" PRIu32 ",\"handle_tx_start_attempts_after\":%" PRIu32
               ",\"handle_rx_eof_after\":%" PRIu32 ",\"handle_tx_eof_after\":%" PRIu32
               ",\"application_callbacks_after\":%" PRIu32 ",\"fsm_state_after\":%" PRIu32
               ",\"rx_abnormal_eof_before\":%" PRIu32 ",\"rx_abnormal_eof_after\":%" PRIu32
               ",\"rx_descriptor_errors_before\":%" PRIu32 ",\"rx_descriptor_errors_after\":%" PRIu32
               ",\"tx_descriptor_errors_before\":%" PRIu32 ",\"tx_descriptor_errors_after\":%" PRIu32
               ",\"rx_start_failures_before\":%" PRIu32 ",\"rx_start_failures_after\":%" PRIu32
               ",\"tx_start_failures_before\":%" PRIu32 ",\"tx_start_failures_after\":%" PRIu32
               ",\"semaphore_give_failures\":%" PRIu32
               ",\"radio_initialized\":false}\n",
               after_trial, before.rx_start_attempt_count, before.tx_start_attempt_count,
               before.rx_normal_eof_count, before.tx_eof_count, state->application_callbacks,
               before.fsm_state, after.rx_start_attempt_count, after.tx_start_attempt_count,
               after.rx_normal_eof_count, after.tx_eof_count, state->application_callbacks,
               after.fsm_state, before.rx_abnormal_eof_count, after.rx_abnormal_eof_count,
               before.rx_descriptor_error_count, after.rx_descriptor_error_count,
               before.tx_descriptor_error_count, after.tx_descriptor_error_count,
               before.rx_start_failure_count, after.rx_start_failure_count,
               before.tx_start_failure_count, after.tx_start_failure_count,
               state->semaphore_give_failures);
        printf("MCOPY {\"type\":\"stack_watermark\",\"stage\":\"after_no_reset_checkpoint\","
               "\"after_trial\":%u,\"free_bytes\":%u,\"radio_initialized\":false}\n",
               after_trial, (unsigned)uxTaskGetStackHighWaterMark(NULL));
        return true;
    }
#endif
    esp_async_memcpy_gdma_selective_reset_result_t selective_result = {
        .selected_mask = 0u,
        .rx_result = INT32_MIN,
        .tx_result = INT32_MIN,
    };
    const esp_err_t reset_error = esp_async_memcpy_gdma_reset_one_channel(
        state->frame_dma, state->selective_reset_mask, &selective_result);
    rx_reset_result = selective_result.rx_result;
    tx_reset_result = selective_result.tx_result;
    const bool selected_result_ok =
        selective_result.selected_mask == state->selective_reset_mask &&
        ((state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX &&
          rx_reset_result == ESP_OK && tx_reset_result == INT32_MIN) ||
         (state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX &&
          tx_reset_result == ESP_OK && rx_reset_result == INT32_MIN));
    if (reset_error != ESP_OK || !selected_result_ok) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"channel_reset\",\"error\":%" PRId32
               ",\"selected_channel\":\"%s\",\"selected_mask\":%" PRIu32
               ",\"rx_reset_result\":%" PRId32 ",\"tx_reset_result\":%" PRId32
               ",\"radio_initialized\":false}\n",
               (int32_t)reset_error,
               state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX",
               selective_result.selected_mask, rx_reset_result, tx_reset_result);
        return false;
    }
#else
    const esp_err_t reset_error = esp_async_memcpy_gdma_reset_channels(
        state->frame_dma, &rx_reset_result, &tx_reset_result);
    if (reset_error != ESP_OK || rx_reset_result != ESP_OK || tx_reset_result != ESP_OK) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"channel_reset\",\"error\":%" PRId32
               ",\"rx_reset_result\":%" PRId32 ",\"tx_reset_result\":%" PRId32
               ",\"radio_initialized\":false}\n",
               (int32_t)reset_error, rx_reset_result, tx_reset_result);
        return false;
    }
#endif
    esp_async_memcpy_gdma_debug_stats_t after = {0};
    const esp_err_t after_error = esp_async_memcpy_gdma_get_debug_stats(state->frame_dma, &after);
    if (after_error != ESP_OK || after.fsm_state != ESP_ASYNC_MEMCPY_GDMA_FSM_IDLE ||
        after.rx_start_attempt_count != before.rx_start_attempt_count ||
        after.tx_start_attempt_count != before.tx_start_attempt_count ||
        after.rx_normal_eof_count != before.rx_normal_eof_count ||
        after.tx_eof_count != before.tx_eof_count ||
        after.rx_abnormal_eof_count != 0u || after.rx_descriptor_error_count != 0u ||
        after.tx_descriptor_error_count != 0u || after.rx_start_failure_count != 0u ||
        after.tx_start_failure_count != 0u || state->semaphore_give_failures != 0u) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"channel_reset_postcheck\",\"snapshot_error\":%" PRId32
               ",\"fsm_state\":%" PRIu32 ",\"callbacks\":%" PRIu32
               ",\"rx_starts\":%" PRIu32 ",\"tx_starts\":%" PRIu32
               ",\"rx_eof\":%" PRIu32 ",\"tx_eof\":%" PRIu32
               ",\"radio_initialized\":false}\n",
               (int32_t)after_error, after.fsm_state, state->application_callbacks,
               after.rx_start_attempt_count, after.tx_start_attempt_count,
               after.rx_normal_eof_count, after.tx_eof_count);
        return false;
    }
 #ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL
    printf("MCOPY {\"type\":\"channel_reset\",\"result\":\"PASS\",\"after_trial\":%u"
           ",\"selected_channel\":\"%s\",\"selected_mask\":%" PRIu32
           ",\"rx_reset_disposition\":\"%s\",\"tx_reset_disposition\":\"%s\""
           ",\"rx_reset_result\":%" PRId32 ",\"tx_reset_result\":%" PRId32
           ",\"handle_rx_start_attempts_before\":%" PRIu32
           ",\"handle_tx_start_attempts_before\":%" PRIu32
           ",\"handle_rx_eof_before\":%" PRIu32 ",\"handle_tx_eof_before\":%" PRIu32
           ",\"application_callbacks_before\":%" PRIu32
           ",\"fsm_state_before\":%" PRIu32 ",\"fsm_state_after\":%" PRIu32
           ",\"rx_pending_raw_before\":%" PRIu32 ",\"rx_pending_masked_before\":%" PRIu32
           ",\"tx_pending_raw_before\":%" PRIu32 ",\"tx_pending_masked_before\":%" PRIu32
           ",\"rx_pending_raw_after\":%" PRIu32 ",\"rx_pending_masked_after\":%" PRIu32
           ",\"tx_pending_raw_after\":%" PRIu32 ",\"tx_pending_masked_after\":%" PRIu32
           ",\"radio_initialized\":false}\n",
           after_trial,
           state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX",
           state->selective_reset_mask,
           state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "ATTEMPTED" : "NOT_ATTEMPTED",
           state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX ? "ATTEMPTED" : "NOT_ATTEMPTED",
           rx_reset_result, tx_reset_result,
           before.rx_start_attempt_count, before.tx_start_attempt_count,
           before.rx_normal_eof_count, before.tx_eof_count,
           state->application_callbacks, before.fsm_state, after.fsm_state,
           before.rx_pending_raw_intr_status, before.rx_pending_masked_intr_status,
           before.tx_pending_raw_intr_status, before.tx_pending_masked_intr_status,
           after.rx_pending_raw_intr_status, after.rx_pending_masked_intr_status,
           after.tx_pending_raw_intr_status, after.tx_pending_masked_intr_status);
#else
    printf("MCOPY {\"type\":\"channel_reset\",\"result\":\"PASS\",\"after_trial\":%u"
           ",\"rx_reset_result\":%" PRId32 ",\"tx_reset_result\":%" PRId32
           ",\"handle_rx_start_attempts_before\":%" PRIu32
           ",\"handle_tx_start_attempts_before\":%" PRIu32
           ",\"handle_rx_eof_before\":%" PRIu32 ",\"handle_tx_eof_before\":%" PRIu32
           ",\"application_callbacks_before\":%" PRIu32
           ",\"fsm_state_before\":%" PRIu32
           ",\"fsm_state_after\":%" PRIu32
           ",\"rx_pending_raw_before\":%" PRIu32 ",\"rx_pending_masked_before\":%" PRIu32
           ",\"tx_pending_raw_before\":%" PRIu32 ",\"tx_pending_masked_before\":%" PRIu32
           ",\"rx_pending_raw_after\":%" PRIu32 ",\"rx_pending_masked_after\":%" PRIu32
           ",\"tx_pending_raw_after\":%" PRIu32 ",\"tx_pending_masked_after\":%" PRIu32
           ",\"radio_initialized\":false}\n",
           after_trial, rx_reset_result, tx_reset_result,
           before.rx_start_attempt_count, before.tx_start_attempt_count,
           before.rx_normal_eof_count, before.tx_eof_count,
           state->application_callbacks, before.fsm_state, after.fsm_state,
           before.rx_pending_raw_intr_status, before.rx_pending_masked_intr_status,
           before.tx_pending_raw_intr_status, before.tx_pending_masked_intr_status,
           after.rx_pending_raw_intr_status, after.rx_pending_masked_intr_status,
           after.tx_pending_raw_intr_status, after.tx_pending_masked_intr_status);
#endif
    printf("MCOPY {\"type\":\"stack_watermark\",\"stage\":\"after_channel_reset\","
           "\"after_trial\":%u,\"free_bytes\":%u,\"radio_initialized\":false}\n",
           after_trial, (unsigned)uxTaskGetStackHighWaterMark(NULL));
    return true;
}
#endif

#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL
static void print_boundary_reset_hw_snapshot(const char *stage, esp_err_t snapshot_error,
                                             const esp_async_memcpy_gdma_debug_stats_t *stats)
{
    printf("MCOPY {\"type\":\"boundary_reset_hw_snapshot\",\"stage\":\"%s\","
           "\"valid\":%s,\"snapshot_error\":%" PRId32 ","
           "\"rx_pending_raw\":%" PRIu32 ",\"rx_pending_masked\":%" PRIu32 ","
           "\"tx_pending_raw\":%" PRIu32 ",\"tx_pending_masked\":%" PRIu32 ","
           "\"rx_success_eof_addr\":\"0x%" PRIxPTR "\","
           "\"rx_error_eof_addr\":\"0x%" PRIxPTR "\","
           "\"tx_eof_addr\":\"0x%" PRIxPTR "\","
           "\"rx_intr_enable\":\"0x%" PRIx32 "\",\"tx_intr_enable\":\"0x%" PRIx32 "\","
           "\"rx_fifo_status\":\"0x%" PRIx32 "\",\"tx_fifo_status\":\"0x%" PRIx32 "\","
           "\"extmem_reject_raw\":\"0x%" PRIx32 "\","
           "\"extmem_reject_status\":\"0x%" PRIx32 "\","
           "\"extmem_reject_interrupt_enable\":\"0x%" PRIx32 "\","
           "\"extmem_reject_address\":\"0x%" PRIxPTR "\","
           "\"rx_link_head_addr\":\"0x%" PRIxPTR "\","
           "\"tx_link_head_addr\":\"0x%" PRIxPTR "\","
           "\"rx_prefetched_desc_addr\":\"0x%" PRIx32 "\","
           "\"tx_prefetched_desc_addr\":\"0x%" PRIx32 "\","
           "\"rx_link_parked\":%" PRIu32 ",\"tx_link_parked\":%" PRIu32 ","
           "\"radio_initialized\":false}\n",
           stage, snapshot_error == ESP_OK ? "true" : "false", (int32_t)snapshot_error,
           stats->rx_pending_raw_intr_status, stats->rx_pending_masked_intr_status,
           stats->tx_pending_raw_intr_status, stats->tx_pending_masked_intr_status,
           stats->rx_live_success_eof_desc_addr, stats->rx_live_error_eof_desc_addr,
           stats->tx_live_eof_desc_addr, stats->rx_live_intr_enable, stats->tx_live_intr_enable,
           stats->rx_live_fifo_status, stats->tx_live_fifo_status,
           stats->extmem_reject_raw, stats->extmem_reject_status,
           stats->extmem_reject_interrupt_enable, stats->extmem_reject_address,
           stats->rx_current_link_head_addr, stats->tx_current_link_head_addr,
           stats->rx_prefetched_desc_addr, stats->tx_prefetched_desc_addr,
           stats->rx_link_parked, stats->tx_link_parked);
}
#endif

static bool boundary_reset_snapshot_is_safe(
    const esp_async_memcpy_gdma_debug_stats_t *stats,
    uint32_t callbacks, uint32_t semaphore_give_failures,
    bool dma_may_be_active)
{
    return stats->fsm_state == ESP_ASYNC_MEMCPY_GDMA_FSM_IDLE &&
           !dma_may_be_active && callbacks == 1754u &&
           stats->rx_start_attempt_count == callbacks &&
           stats->tx_start_attempt_count == callbacks &&
           stats->rx_normal_eof_count == callbacks &&
           stats->tx_eof_count == callbacks &&
           stats->rx_abnormal_eof_count == 0u &&
           stats->rx_descriptor_error_count == 0u &&
           stats->tx_descriptor_error_count == 0u &&
           stats->rx_start_failure_count == 0u &&
           stats->tx_start_failure_count == 0u &&
           stats->rx_pending_masked_intr_status == 0u &&
           stats->tx_pending_masked_intr_status == 0u &&
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL
           stats->rx_link_parked == 1u && stats->tx_link_parked == 1u &&
#endif
           semaphore_give_failures == 0u;
}

static bool reset_selected_channel_at_boundary(bench_state_t *state,
                                                uint32_t current_start_attempt,
                                                unsigned trial, unsigned operation)
{
    if (current_start_attempt != 1755u || trial != 1u || operation != 655u ||
        (state->selective_reset_mask != ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX &&
         state->selective_reset_mask != ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX)) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"boundary_reset_unregistered\","
               "\"current_start_attempt\":%" PRIu32 ",\"trial\":%u,\"operation_index\":%u,"
               "\"radio_initialized\":false}\n",
               current_start_attempt, trial, operation);
        return false;
    }

    esp_async_memcpy_gdma_debug_stats_t before = {0};
    const esp_err_t before_error = esp_async_memcpy_gdma_get_debug_stats(state->frame_dma, &before);
    uint32_t callbacks_before;
    uint32_t give_failures_before;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks_before = state->application_callbacks;
    give_failures_before = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    const bool dma_active_before = state->dma_may_be_active;
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
    char before_stage[24];
    snprintf(before_stage, sizeof(before_stage), "before_step%u", state->boundary_dual_reset_step);
    print_boundary_reset_hw_snapshot(before_stage, before_error, &before);
#else
    print_boundary_reset_hw_snapshot("before", before_error, &before);
#endif
#endif
    if (before_error != ESP_OK ||
        !boundary_reset_snapshot_is_safe(&before, callbacks_before,
                                         give_failures_before, dma_active_before)) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"boundary_reset_precheck\","
               "\"snapshot_error\":%" PRId32 ",\"current_start_attempt\":%" PRIu32 ","
               "\"application_callbacks\":%" PRIu32 ",\"semaphore_give_failures\":%" PRIu32 ","
               "\"fsm_state\":%" PRIu32 ",\"dma_may_be_active\":%s,"
               "\"rx_start_attempts\":%" PRIu32 ",\"tx_start_attempts\":%" PRIu32 ","
               "\"rx_eof\":%" PRIu32 ",\"tx_eof\":%" PRIu32 ","
               "\"rx_pending_raw\":%" PRIu32 ",\"rx_pending_masked\":%" PRIu32 ","
               "\"tx_pending_raw\":%" PRIu32 ",\"tx_pending_masked\":%" PRIu32 ","
               "\"radio_initialized\":false}\n",
               (int32_t)before_error, current_start_attempt, callbacks_before,
               give_failures_before, before.fsm_state, dma_active_before ? "true" : "false",
               before.rx_start_attempt_count, before.tx_start_attempt_count,
               before.rx_normal_eof_count, before.tx_eof_count,
               before.rx_pending_raw_intr_status, before.rx_pending_masked_intr_status,
               before.tx_pending_raw_intr_status, before.tx_pending_masked_intr_status);
        return false;
    }

    esp_async_memcpy_gdma_selective_reset_result_t selective_result = {
        .selected_mask = 0u,
        .rx_result = INT32_MIN,
        .tx_result = INT32_MIN,
    };
    const esp_err_t reset_error = esp_async_memcpy_gdma_reset_one_channel(
        state->frame_dma, state->selective_reset_mask, &selective_result);

    esp_async_memcpy_gdma_debug_stats_t after = {0};
    const esp_err_t after_error = esp_async_memcpy_gdma_get_debug_stats(state->frame_dma, &after);
    uint32_t callbacks_after;
    uint32_t give_failures_after;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks_after = state->application_callbacks;
    give_failures_after = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    const bool dma_active_after = state->dma_may_be_active;
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
    char after_stage[24];
    snprintf(after_stage, sizeof(after_stage), "after_step%u", state->boundary_dual_reset_step);
    print_boundary_reset_hw_snapshot(after_stage, after_error, &after);
#else
    print_boundary_reset_hw_snapshot("after", after_error, &after);
#endif
#endif
    const bool selected_result_ok =
        selective_result.selected_mask == state->selective_reset_mask &&
        ((state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX &&
          selective_result.rx_result == ESP_OK && selective_result.tx_result == INT32_MIN) ||
         (state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX &&
          selective_result.tx_result == ESP_OK && selective_result.rx_result == INT32_MIN));
    const bool post_safe = after_error == ESP_OK && boundary_reset_snapshot_is_safe(
        &after, callbacks_after, give_failures_after, dma_active_after) &&
        callbacks_after == callbacks_before && give_failures_after == give_failures_before &&
        after.rx_start_attempt_count == before.rx_start_attempt_count &&
        after.tx_start_attempt_count == before.tx_start_attempt_count &&
        after.rx_normal_eof_count == before.rx_normal_eof_count &&
        after.tx_eof_count == before.tx_eof_count;
    const bool pass = reset_error == ESP_OK && selected_result_ok && post_safe;
    printf("MCOPY {\"type\":\"boundary_reset\",\"result\":\"%s\","
           "\"current_start_attempt\":1755,\"trial\":1,\"operation_index\":655,"
           "\"snapshot_error_before\":%" PRId32 ",\"snapshot_error_after\":%" PRId32 ","
           "\"selected_reset_channel\":\"%s\",\"selected_mask\":%" PRIu32 ","
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
           "\"reset_sequence_order\":\"%s\",\"reset_sequence_step\":%u,"
#endif
           "\"reset_api_attempted\":true,\"reset_api_calls\":1,"
           "\"rx_reset_disposition\":\"%s\",\"tx_reset_disposition\":\"%s\","
           "\"reset_error\":%" PRId32 ",\"rx_reset_result\":%" PRId32 ","
           "\"tx_reset_result\":%" PRId32 ",\"reset_selected_mask\":%" PRIu32 ","
           "\"application_callbacks_before\":%" PRIu32 ",\"application_callbacks_after\":%" PRIu32 ","
           "\"semaphore_give_failures_before\":%" PRIu32 ",\"semaphore_give_failures_after\":%" PRIu32 ","
           "\"dma_may_be_active_before\":%s,\"dma_may_be_active_after\":%s,"
           "\"fsm_state_before\":%" PRIu32 ",\"fsm_state_after\":%" PRIu32 ","
           "\"rx_start_attempts_before\":%" PRIu32 ",\"rx_start_attempts_after\":%" PRIu32 ","
           "\"tx_start_attempts_before\":%" PRIu32 ",\"tx_start_attempts_after\":%" PRIu32 ","
           "\"rx_normal_eof_before\":%" PRIu32 ",\"rx_normal_eof_after\":%" PRIu32 ","
           "\"tx_eof_before\":%" PRIu32 ",\"tx_eof_after\":%" PRIu32 ","
           "\"rx_abnormal_eof_before\":%" PRIu32 ",\"rx_abnormal_eof_after\":%" PRIu32 ","
           "\"rx_descriptor_errors_before\":%" PRIu32 ",\"rx_descriptor_errors_after\":%" PRIu32 ","
           "\"tx_descriptor_errors_before\":%" PRIu32 ",\"tx_descriptor_errors_after\":%" PRIu32 ","
           "\"rx_start_failures_before\":%" PRIu32 ",\"rx_start_failures_after\":%" PRIu32 ","
           "\"tx_start_failures_before\":%" PRIu32 ",\"tx_start_failures_after\":%" PRIu32 ","
           "\"rx_pending_raw_before\":%" PRIu32 ",\"rx_pending_masked_before\":%" PRIu32 ","
           "\"tx_pending_raw_before\":%" PRIu32 ",\"tx_pending_masked_before\":%" PRIu32 ","
           "\"rx_pending_raw_after\":%" PRIu32 ",\"rx_pending_masked_after\":%" PRIu32 ","
           "\"tx_pending_raw_after\":%" PRIu32 ",\"tx_pending_masked_after\":%" PRIu32 ","
           "\"radio_initialized\":false}\n",
           pass ? "PASS" : "FAIL",
           (int32_t)before_error, (int32_t)after_error,
           state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX",
           selective_result.selected_mask,
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
           state->boundary_dual_reset_order == 0u ? "RX-TX" : "TX-RX",
           (unsigned)state->boundary_dual_reset_step,
#endif
           state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "ATTEMPTED" : "NOT_ATTEMPTED",
           state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX ? "ATTEMPTED" : "NOT_ATTEMPTED",
           (int32_t)reset_error, selective_result.rx_result, selective_result.tx_result,
           selective_result.selected_mask, callbacks_before, callbacks_after,
           give_failures_before, give_failures_after,
           dma_active_before ? "true" : "false", dma_active_after ? "true" : "false",
           before.fsm_state, after.fsm_state,
           before.rx_start_attempt_count, after.rx_start_attempt_count,
           before.tx_start_attempt_count, after.tx_start_attempt_count,
           before.rx_normal_eof_count, after.rx_normal_eof_count,
           before.tx_eof_count, after.tx_eof_count,
           before.rx_abnormal_eof_count, after.rx_abnormal_eof_count,
           before.rx_descriptor_error_count, after.rx_descriptor_error_count,
           before.tx_descriptor_error_count, after.tx_descriptor_error_count,
           before.rx_start_failure_count, after.rx_start_failure_count,
           before.tx_start_failure_count, after.tx_start_failure_count,
           before.rx_pending_raw_intr_status, before.rx_pending_masked_intr_status,
           before.tx_pending_raw_intr_status, before.tx_pending_masked_intr_status,
           after.rx_pending_raw_intr_status, after.rx_pending_masked_intr_status,
           after.tx_pending_raw_intr_status, after.tx_pending_masked_intr_status);
    return pass;
}
#endif

#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL
static bool run_boundary_no_reset_checkpoint(bench_state_t *state, const char *stage,
                                             uint32_t expected_callbacks)
{
    esp_async_memcpy_gdma_debug_stats_t stats = {0};
    const esp_err_t snapshot_error =
        esp_async_memcpy_gdma_get_debug_stats(state->frame_dma, &stats);
    uint32_t callbacks;
    uint32_t give_failures;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks = state->application_callbacks;
    give_failures = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    const bool pass = snapshot_error == ESP_OK && callbacks == expected_callbacks &&
        !state->dma_may_be_active && state->selective_reset_mask == 0u &&
        stats.fsm_state == ESP_ASYNC_MEMCPY_GDMA_FSM_IDLE &&
        stats.rx_start_attempt_count == expected_callbacks &&
        stats.tx_start_attempt_count == expected_callbacks &&
        stats.rx_normal_eof_count == expected_callbacks &&
        stats.tx_eof_count == expected_callbacks &&
        stats.rx_abnormal_eof_count == 0u && stats.rx_descriptor_error_count == 0u &&
        stats.tx_descriptor_error_count == 0u && stats.rx_start_failure_count == 0u &&
        stats.tx_start_failure_count == 0u &&
        stats.rx_pending_masked_intr_status == 0u && stats.tx_pending_masked_intr_status == 0u &&
        stats.rx_link_parked == 1u && stats.tx_link_parked == 1u && give_failures == 0u;
    printf("MCOPY {\"type\":\"boundary_no_reset_checkpoint\",\"stage\":\"%s\","
           "\"result\":\"%s\",\"global_start_attempt\":1755,"
           "\"reset_mode\":\"NONE\",\"selected_reset_channel\":\"NONE\","
           "\"selected_mask\":0,\"reset_api_attempted\":false,\"reset_api_calls\":0,"
           "\"snapshot_error\":%" PRId32 ",\"expected_callbacks\":%" PRIu32 ","
           "\"application_callbacks\":%" PRIu32 ",\"semaphore_give_failures\":%" PRIu32 ","
           "\"dma_may_be_active\":%s,\"fsm_state\":%" PRIu32 ","
           "\"rx_link_parked\":%" PRIu32 ",\"tx_link_parked\":%" PRIu32 ",",
           stage, pass ? "PASS" : "FAIL", (int32_t)snapshot_error,
           expected_callbacks, callbacks, give_failures,
           state->dma_may_be_active ? "true" : "false", stats.fsm_state,
           stats.rx_link_parked, stats.tx_link_parked);
    print_gdma_snapshot_json(state->frame_dma);
    printf(",\"radio_initialized\":false}\n");
    return pass;
}
#endif

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
static bool run_boundary_internal_canary(bench_state_t *state)
{
    const char *selected_channel = state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX
        ? "RX" : state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX ? "TX" : "NONE";
    uint32_t callbacks_before;
    uint32_t give_failures_before;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks_before = state->application_callbacks;
    give_failures_before = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    const bool buffers_internal = esp_ptr_internal(state->source) &&
                                  esp_ptr_internal(state->stage);
    if (!buffers_internal || callbacks_before != 1754u || state->dma_may_be_active) {
        printf("MCOPY {\"type\":\"boundary_internal_canary\",\"result\":\"NOT_RUN\","
               "\"reason\":\"precondition\",\"selected_reset_channel\":\"%s\","
               "\"global_start_attempt\":1755,\"bytes\":%u,"
               "\"callbacks_before\":%" PRIu32 ",\"buffers_internal\":%s,"
               "\"dma_may_be_active\":%s,"
               "\"radio_initialized\":false}\n",
               selected_channel,
               (unsigned)FRAME_BYTES, callbacks_before,
               buffers_internal ? "true" : "false",
               state->dma_may_be_active ? "true" : "false");
        return false;
    }

    memset(state->stage, 0xa5, FRAME_BYTES);
    const uint32_t expected_crc = crc32_bytes(state->source, FRAME_BYTES);
    const uint32_t start_cycles = esp_cpu_get_cycle_count();
    state->dma_may_be_active = true;
    const esp_err_t submit_error = esp_async_memcpy(state->frame_dma, state->stage,
                                                     state->source, FRAME_BYTES,
                                                     dma_complete, state);
    const uint32_t submit_cycles = esp_cpu_get_cycle_count() - start_cycles;
    if (submit_error != ESP_OK) {
        state->dma_may_be_active = false;
        printf("MCOPY {\"type\":\"boundary_internal_canary\",\"result\":\"SUBMIT_ERROR\","
               "\"selected_reset_channel\":\"%s\",\"global_start_attempt\":1755,"
               "\"bytes\":%u,\"source_memory\":\"internal_dma\","
               "\"destination_memory\":\"internal_dma\",\"submit_error\":%" PRId32 ","
               "\"callbacks_before\":%" PRIu32 ",\"radio_initialized\":false}\n",
               selected_channel,
               (unsigned)FRAME_BYTES, (int32_t)submit_error, callbacks_before);
        return false;
    }
    if (xSemaphoreTake(state->completion, pdMS_TO_TICKS(5000)) != pdTRUE) {
        uint32_t callbacks_after;
        uint32_t give_failures_after;
        portENTER_CRITICAL(&callback_counter_lock);
        callbacks_after = state->application_callbacks;
        give_failures_after = state->semaphore_give_failures;
        portEXIT_CRITICAL(&callback_counter_lock);
        printf("MCOPY {\"type\":\"boundary_internal_canary\",\"result\":\"TIMEOUT\","
               "\"selected_reset_channel\":\"%s\",\"global_start_attempt\":1755,"
               "\"bytes\":%u,\"source_memory\":\"internal_dma\","
               "\"destination_memory\":\"internal_dma\","
               "\"callbacks_before\":%" PRIu32 ",\"callbacks_after\":%" PRIu32 ","
               "\"semaphore_give_failures_after\":%" PRIu32 ",\"submit_cycles\":%" PRIu32 ","
               "\"dma_may_be_active\":true,\"radio_initialized\":false}\n",
                selected_channel,
                (unsigned)FRAME_BYTES, callbacks_before, callbacks_after,
               give_failures_after, submit_cycles);
        return false;
    }
    state->dma_may_be_active = false;
    uint32_t callbacks_after;
    uint32_t give_failures_after;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks_after = state->application_callbacks;
    give_failures_after = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    uint32_t data_errors = 0u;
    for (size_t index = 0; index < FRAME_BYTES; ++index) {
        if (state->stage[index] != state->source[index]) {
            ++data_errors;
        }
    }
    const uint32_t actual_crc = crc32_bytes(state->stage, FRAME_BYTES);
    const bool pass = callbacks_after == callbacks_before + 1u &&
                      give_failures_after == give_failures_before &&
                      data_errors == 0u && actual_crc == expected_crc;
    printf("MCOPY {\"type\":\"boundary_internal_canary\",\"result\":\"%s\","
           "\"selected_reset_channel\":\"%s\",\"global_start_attempt\":1755,"
           "\"bytes\":%u,\"source_memory\":\"internal_dma\","
           "\"destination_memory\":\"internal_dma\",\"callbacks_before\":%" PRIu32 ","
           "\"callbacks_after\":%" PRIu32 ",\"semaphore_give_failures_after\":%" PRIu32 ","
           "\"submit_cycles\":%" PRIu32 ",\"data_errors\":%" PRIu32 ","
           "\"expected_crc32\":\"%08" PRIX32 "\",\"actual_crc32\":\"%08" PRIX32 "\","
           "\"radio_initialized\":false}\n",
           pass ? "PASS" : "FAIL",
           selected_channel,
           (unsigned)FRAME_BYTES, callbacks_before, callbacks_after,
           give_failures_after, submit_cycles, data_errors, expected_crc, actual_crc);
    state->boundary_internal_canary_completed = pass;
    return pass;
}
#endif

#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL) || defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL)
static bool recreate_frame_dma_channels(bench_state_t *state, unsigned after_trial)
{
    esp_async_memcpy_gdma_debug_stats_t before = {0};
    esp_err_t snapshot_error = ESP_OK;
    const int64_t barrier_deadline_us = esp_timer_get_time() + 5000000;
    while (true) {
        snapshot_error = esp_async_memcpy_gdma_get_debug_stats(state->frame_dma, &before);
        if (snapshot_error != ESP_OK || before.rx_abnormal_eof_count != 0u ||
            before.rx_descriptor_error_count != 0u || before.tx_descriptor_error_count != 0u ||
            before.rx_start_failure_count != 0u || before.tx_start_failure_count != 0u ||
            state->semaphore_give_failures != 0u) {
            break;
        }
        if (before.fsm_state == ESP_ASYNC_MEMCPY_GDMA_FSM_IDLE &&
            before.rx_start_attempt_count == state->application_callbacks &&
            before.tx_start_attempt_count == state->application_callbacks &&
            before.rx_normal_eof_count == state->application_callbacks &&
            before.tx_eof_count == state->application_callbacks) {
            break;
        }
        if (esp_timer_get_time() >= barrier_deadline_us) {
            break;
        }
        vTaskDelay(pdMS_TO_TICKS(1));
    }
    if (snapshot_error != ESP_OK || before.fsm_state != ESP_ASYNC_MEMCPY_GDMA_FSM_IDLE ||
        before.rx_start_attempt_count != state->application_callbacks ||
        before.tx_start_attempt_count != state->application_callbacks ||
        before.rx_normal_eof_count != state->application_callbacks ||
        before.tx_eof_count != state->application_callbacks ||
        before.rx_abnormal_eof_count != 0u || before.rx_descriptor_error_count != 0u ||
        before.tx_descriptor_error_count != 0u || before.rx_start_failure_count != 0u ||
        before.tx_start_failure_count != 0u || state->semaphore_give_failures != 0u) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"channel_recreate_idle_barrier\",\"snapshot_error\":%" PRId32
               ",\"fsm_state\":%" PRIu32 ",\"callbacks\":%" PRIu32 ",\"rx_starts\":%" PRIu32
               ",\"tx_starts\":%" PRIu32 ",\"rx_eof\":%" PRIu32 ",\"tx_eof\":%" PRIu32
               ",\"radio_initialized\":false}\n",
               (int32_t)snapshot_error, before.fsm_state, state->application_callbacks,
               before.rx_start_attempt_count, before.tx_start_attempt_count,
               before.rx_normal_eof_count, before.tx_eof_count);
        return false;
    }

    esp_async_memcpy_gdma_channel_recreate_result_t recreated = {0};
    const esp_err_t recreate_error = esp_async_memcpy_gdma_recreate_channels(
        state->frame_dma, &recreated);
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL
    static bool keeper_initialized = false;
    static int32_t keeper_group_id = -1;
    static int32_t keeper_pair_id = -1;
    static uint32_t keeper_group_init_count = UINT32_MAX;
    static uint32_t keeper_group_deinit_count = UINT32_MAX;
    const int32_t expected_keeper_alloc_result = after_trial == 0u ? ESP_OK : INT32_MIN;
    const bool keeper_pass =
        recreated.keeper_alloc_result == expected_keeper_alloc_result &&
        recreated.keeper_query_result == ESP_OK && recreated.keeper_group_id >= 0 &&
        recreated.keeper_pair_id >= 0 && recreated.keeper_group_id == recreated.new_rx_group_id &&
        recreated.keeper_group_id == recreated.old_rx_group_id &&
        recreated.keeper_pair_id != recreated.old_rx_pair_id &&
        recreated.keeper_pair_id != recreated.new_rx_pair_id &&
        recreated.group_ref_count_before > 0 && recreated.group_ref_count_after > 0 &&
        recreated.group_init_count_before != 0u &&
        recreated.group_init_count_before != UINT32_MAX &&
        recreated.group_init_count_after != UINT32_MAX &&
        recreated.group_deinit_count_before != UINT32_MAX &&
        recreated.group_deinit_count_after != UINT32_MAX &&
        recreated.group_init_count_before == recreated.group_init_count_after &&
        recreated.group_deinit_count_before == recreated.group_deinit_count_after &&
        (!keeper_initialized ||
         (recreated.keeper_group_id == keeper_group_id &&
          recreated.keeper_pair_id == keeper_pair_id &&
          recreated.group_init_count_before == keeper_group_init_count &&
          recreated.group_deinit_count_before == keeper_group_deinit_count));
    if (keeper_pass && !keeper_initialized) {
        keeper_initialized = true;
        keeper_group_id = recreated.keeper_group_id;
        keeper_pair_id = recreated.keeper_pair_id;
        keeper_group_init_count = recreated.group_init_count_before;
        keeper_group_deinit_count = recreated.group_deinit_count_before;
    }
#else
    const bool keeper_pass = true;
#endif
    const bool pass = recreate_error == ESP_OK && keeper_pass &&
        recreated.tx_disconnect_result == ESP_OK && recreated.rx_disconnect_result == ESP_OK &&
        recreated.tx_delete_result == ESP_OK && recreated.rx_delete_result == ESP_OK &&
        recreated.tx_create_result == ESP_OK && recreated.rx_create_result == ESP_OK &&
        recreated.rx_connect_result == ESP_OK && recreated.tx_connect_result == ESP_OK &&
        recreated.tx_strategy_result == ESP_OK && recreated.rx_strategy_result == ESP_OK &&
        recreated.tx_transfer_result == ESP_OK && recreated.rx_transfer_result == ESP_OK &&
        recreated.rx_callback_result == ESP_OK && recreated.tx_callback_result == ESP_OK &&
        recreated.new_rx_group_id >= 0 && recreated.new_rx_pair_id >= 0 &&
        recreated.new_tx_group_id >= 0 && recreated.new_tx_pair_id >= 0 &&
        recreated.old_rx_group_id == recreated.old_tx_group_id &&
        recreated.old_rx_pair_id == recreated.old_tx_pair_id &&
        recreated.new_rx_group_id == recreated.new_tx_group_id &&
        recreated.new_rx_pair_id == recreated.new_tx_pair_id &&
        recreated.old_m2m_trigger_instance_id >= 0 && recreated.new_m2m_trigger_instance_id >= 0;
    printf("MCOPY {\"type\":\"channel_recreate\",\"result\":\"%s\",\"after_trial\":%u"
           ",\"api_result\":%" PRId32
           ",\"tx_disconnect_result\":%" PRId32 ",\"rx_disconnect_result\":%" PRId32
           ",\"tx_delete_result\":%" PRId32 ",\"rx_delete_result\":%" PRId32
           ",\"tx_create_result\":%" PRId32 ",\"rx_create_result\":%" PRId32
           ",\"rx_connect_result\":%" PRId32 ",\"tx_connect_result\":%" PRId32
           ",\"tx_strategy_result\":%" PRId32 ",\"rx_strategy_result\":%" PRId32
           ",\"tx_transfer_result\":%" PRId32 ",\"rx_transfer_result\":%" PRId32
           ",\"rx_callback_result\":%" PRId32 ",\"tx_callback_result\":%" PRId32
           ",\"old_rx_group_id\":%" PRId32 ",\"old_rx_pair_id\":%" PRId32
           ",\"old_tx_group_id\":%" PRId32 ",\"old_tx_pair_id\":%" PRId32
           ",\"new_rx_group_id\":%" PRId32 ",\"new_rx_pair_id\":%" PRId32
           ",\"new_tx_group_id\":%" PRId32 ",\"new_tx_pair_id\":%" PRId32
           ",\"old_m2m_trigger_instance_id\":%" PRId32
           ",\"old_m2m_trigger_bus_id\":%" PRId32
           ",\"new_m2m_trigger_instance_id\":%" PRId32
           ",\"new_m2m_trigger_bus_id\":%" PRId32
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL
           ",\"keeper_alloc_result\":%" PRId32
           ",\"keeper_query_result\":%" PRId32
           ",\"keeper_group_id\":%" PRId32
           ",\"keeper_pair_id\":%" PRId32
           ",\"group_ref_count_before\":%" PRId32
           ",\"group_ref_count_after\":%" PRId32
            ",\"group_init_count_before\":%" PRIu32
            ",\"group_init_count_after\":%" PRIu32
            ",\"group_deinit_count_before\":%" PRIu32
            ",\"group_deinit_count_after\":%" PRIu32
#endif
           ",\"channel_generation\":%" PRIu32
           ",\"handle_rx_start_attempts_before\":%" PRIu32
           ",\"handle_tx_start_attempts_before\":%" PRIu32
           ",\"handle_rx_eof_before\":%" PRIu32 ",\"handle_tx_eof_before\":%" PRIu32
           ",\"application_callbacks_before\":%" PRIu32
           ",\"fsm_state_before\":%" PRIu32 ",\"radio_initialized\":false}\n",
           pass ? "PASS" : "FAIL", after_trial, (int32_t)recreate_error,
           recreated.tx_disconnect_result, recreated.rx_disconnect_result,
           recreated.tx_delete_result, recreated.rx_delete_result,
           recreated.tx_create_result, recreated.rx_create_result,
           recreated.rx_connect_result, recreated.tx_connect_result,
           recreated.tx_strategy_result, recreated.rx_strategy_result,
           recreated.tx_transfer_result, recreated.rx_transfer_result,
           recreated.rx_callback_result, recreated.tx_callback_result,
           recreated.old_rx_group_id, recreated.old_rx_pair_id,
           recreated.old_tx_group_id, recreated.old_tx_pair_id,
           recreated.new_rx_group_id, recreated.new_rx_pair_id,
           recreated.new_tx_group_id, recreated.new_tx_pair_id,
           recreated.old_m2m_trigger_instance_id, recreated.old_m2m_trigger_bus_id,
           recreated.new_m2m_trigger_instance_id, recreated.new_m2m_trigger_bus_id,
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL
           recreated.keeper_alloc_result, recreated.keeper_query_result,
           recreated.keeper_group_id, recreated.keeper_pair_id,
           recreated.group_ref_count_before, recreated.group_ref_count_after,
           recreated.group_init_count_before, recreated.group_init_count_after,
           recreated.group_deinit_count_before, recreated.group_deinit_count_after,
#endif
           recreated.channel_generation,
           before.rx_start_attempt_count, before.tx_start_attempt_count,
           before.rx_normal_eof_count, before.tx_eof_count,
           state->application_callbacks, before.fsm_state);
    return pass;
}
#endif

static unsigned mode_trial_count(copy_mode_t mode)
{
    if (mode == COPY_MODE_FRAME_ALIGNED_PSRAM) return 1u;
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) return 2u;
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL)
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) return 4u;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) return 5u;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) return 4u;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) return 4u;
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL) || defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL)
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) return 4u;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) return 5u;
#endif
    if (mode == COPY_MODE_FRAME_ALIGNED_DESTINATION_1052 ||
        mode == COPY_MODE_FRAME_PHASE28_DESTINATION_1052 ||
        mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_1084 ||
        mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084 ||
        mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084 ||
        mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 ||
        mode == COPY_MODE_FRAME_BACKLOG2) return FRAME_BACKLOG2_TRIALS;
    if (mode == COPY_MODE_FRAME_PERMUTE) return FRAME_PERMUTE_TRIALS;
    if (mode == COPY_MODE_FRAME_BACKLOG1) return FRAME_BACKLOG1_TRIALS;
    if (mode == COPY_MODE_FRAME_REINSTALL) return FRAME_REINSTALL_TRIALS;
    if (mode != COPY_MODE_CPU_BATCH) return FRAME_REPEAT_TRIALS;
    return TRIALS;
}

static const char *mode_name(copy_mode_t mode)
{
    if (mode == COPY_MODE_CPU_BATCH) return "cpu_batch";
    if (mode == COPY_MODE_FRAME_ALIGNED_PSRAM) return "aligned_psram";
    if (mode == COPY_MODE_FRAME_ALIGNED_DESTINATION_1052) return "frame_aligned_destination";
    if (mode == COPY_MODE_FRAME_PHASE28_DESTINATION_1052) return "frame_phase28_destination";
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_1084) return "frame_phasecycle_gap_destination";
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084) return "frame_phasecycle_gap_rotate1_destination";
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084) return "frame_phasecycle_gap_rotate8_destination";
    if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) return "frame_phasecycle_gap_source1_rotate8_destination";
    if (mode == COPY_MODE_FRAME_PERMUTE) return "frame_permute";
    if (mode == COPY_MODE_FRAME_BACKLOG2) return "frame_backlog2";
    if (mode == COPY_MODE_FRAME_BACKLOG1) return "frame_backlog1";
    if (mode == COPY_MODE_FRAME_REINSTALL) return "frame_reinstall";
    return "frame_repeat";
}

static bool run_trials(bench_state_t *state, copy_mode_t mode)
{
    static const unsigned order[2][2] = {
        {0u, 1u}, {1u, 0u}
    };
    const bool frame_mode = mode != COPY_MODE_CPU_BATCH;
    const unsigned trial_count = mode_trial_count(mode);
    const char *mode_label = mode_name(mode);
    const unsigned workload_bytes = mode == COPY_MODE_FRAME_ALIGNED_PSRAM
        ? ALIGNMENT_PROBE_TOTAL_BYTES
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
        : (state->reset_interval_operations != 0u &&
           mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
            ? (unsigned)phasecycle_gap_bytes_for_operations(state->reset_interval_operations)
            : TOTAL_BYTES);
    const unsigned workload_operations = mode == COPY_MODE_FRAME_ALIGNED_PSRAM
        ? ALIGNMENT_PROBE_OPERATIONS
        : (state->reset_interval_operations != 0u &&
           mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084
            ? state->reset_interval_operations
            : FULL_FRAME_COUNT + 1u);
#else
        : TOTAL_BYTES;
    const unsigned workload_operations = mode == COPY_MODE_FRAME_ALIGNED_PSRAM
        ? ALIGNMENT_PROBE_OPERATIONS : FULL_FRAME_COUNT + 1u;
#endif
    const bool phase28_destination = mode == COPY_MODE_FRAME_PHASE28_DESTINATION_1052;
    const size_t phasecycle_gap_origin_shift_bytes = phasecycle_gap_origin_shift(mode);
    const bool phasecycle_gap_destination = mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_1084 ||
                                            mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084 ||
                                            mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084 ||
                                            mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
    const size_t destination_stride = phasecycle_gap_destination
#ifdef V420_STRIDE_ROTATION_CONTROL
        ? runtime_phasecycle_destination_stride_bytes
#else
        ? PHASECYCLE_GAP_DESTINATION_STRIDE
#endif
        : ((mode == COPY_MODE_FRAME_ALIGNED_DESTINATION_1052 || phase28_destination)
            ? ALIGNED_DESTINATION_FRAME_STRIDE : FRAME_BYTES);
    const size_t prefix_canary_bytes = state->destination_prefix_bytes;
    const size_t prefix_alignment_padding_bytes = phasecycle_gap_origin_shift_bytes != 0u
        ? phasecycle_gap_origin_shift_bytes
        : (phase28_destination ? PHASE28_DESTINATION_OFFSET : 0u);
    const size_t allocation_bytes = state->destination_capacity_bytes +
        prefix_canary_bytes + GUARD_BYTES
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
        + 5106u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
#if defined(V420_STRIDE_ROTATION_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)
        + 117u
#else
        + 87u
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL)
        + 87u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL)
        + 86u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL)
        + 85u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL)
        + 84u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL)
        + 52u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
        + 48u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL)
        + 44u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL)
        + 40u
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL)
        + 36u
#else
        + 32u
#endif
#endif
        ;
    printf("MCOPY {\"type\":\"setup\",\"mode\":\"%s\",\"trials\":%u,\"bytes\":%u,"
           "\"operations\":%u,\"destination_bytes\":%u,\"destination_stride_bytes\":%u,"
           "\"destination_origin_mod32\":%u,\"destination_prefix_canary_bytes\":%u,"
           "\"destination_prefix_guard_bytes\":%u,\"destination_prefix_alignment_padding_bytes\":%u,"
           "\"destination_trailing_guard_bytes\":%u,\"destination_allocation_bytes\":%u,"
           "\"state_bytes\":%u,"
           "\"source_period_bytes\":%u,\"frame_dma_install_us\":%" PRId64 ","
           "\"frame_dma_backlog\":%u,"
           "\"batch_dma_install_us\":%" PRId64 ",\"internal_free_after_alloc\":%u,"
           "\"internal_largest_after_alloc\":%u,\"psram_free_after_alloc\":%u,"
           "\"psram_largest_after_alloc\":%u,\"internal_free_after_dma_install\":%u,"
           "\"internal_largest_after_dma_install\":%u,\"radio_initialized\":false",
           mode_label, trial_count, workload_bytes, workload_operations,
           mode == COPY_MODE_FRAME_ALIGNED_PSRAM ? (unsigned)ALIGNMENT_PROBE_RING_BYTES
               : (unsigned)state->destination_capacity_bytes,
           (unsigned)destination_stride,
           phasecycle_gap_origin_shift_bytes != 0u ? (unsigned)phasecycle_gap_origin_shift_bytes
               : (phase28_destination ? (unsigned)PHASE28_DESTINATION_OFFSET : 0u),
           (unsigned)prefix_canary_bytes, (unsigned)GUARD_BYTES,
           (unsigned)prefix_alignment_padding_bytes, (unsigned)GUARD_BYTES,
           (unsigned)allocation_bytes,
           (unsigned)sizeof(bench_state_t), (unsigned)SOURCE_PERIOD,
           state->frame_dma_install_us, (unsigned)state->frame_dma_backlog,
           state->batch_dma_install_us,
           (unsigned)state->internal_free_after_alloc,
           (unsigned)state->internal_largest_after_alloc,
           (unsigned)state->psram_free_after_alloc,
           (unsigned)state->psram_largest_after_alloc,
           (unsigned)state->internal_free_after_dma_install,
           (unsigned)state->internal_largest_after_dma_install);
#ifdef V420_STRIDE_ROTATION_CONTROL
    const size_t mapped_destination_span_bytes =
        phasecycle_gap_destination_span_bytes(runtime_phasecycle_destination_stride_bytes);
    printf(",\"runtime_destination_stride_rotation_control\":true"
           ",\"destination_base_shift_bytes\":%u"
           ",\"trial0_destination_stride_bytes\":%u"
           ",\"pre_boundary_destination_rotation\":%u"
           ",\"post_reset_destination_rotation\":3"
           ",\"post_reset_destination_rotation_start_operation\":655"
           ",\"destination_rotation_scope\":\"runtime_pre_boundary_and_post_reset\""
           ",\"destination_allocation_capacity_bytes\":%u"
           ",\"trial0_logical_destination_span_bytes\":%u"
           ",\"mapped_trial1_logical_destination_span_bytes\":%u"
           ",\"mapped_trial_1_destination_base_address\":\"0x%" PRIxPTR "\""
           ",\"mapped_trial_1_destination_base_phase_mod32\":%u",
           (unsigned)runtime_destination_base_shift_bytes,
           (unsigned)PHASECYCLE_GAP_DESTINATION_STRIDE,
           runtime_pre_boundary_destination_rotation,
           (unsigned)allocation_bytes,
           (unsigned)PHASECYCLE_GAP_DESTINATION_BYTES,
           (unsigned)mapped_destination_span_bytes,
           (uintptr_t)state->destination + runtime_destination_base_shift_bytes,
           (unsigned)(((uintptr_t)state->destination + runtime_destination_base_shift_bytes) & 31u));
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
#if defined(V420_STRIDE_ROTATION_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":%u,\"destination_base_shift_scope\":\"mapped_trial_1_only\",\"destination_allocation_shift_slack_bytes\":117,\"destination_base_shift_selection\":\"runtime_operator_command\"",
           (unsigned)state->post_canary_destination_base_shift_bytes);
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":%u,\"destination_base_shift_scope\":\"mapped_trial_1_only\",\"destination_allocation_shift_slack_bytes\":117,\"destination_base_shift_selection\":\"runtime_operator_command\",\"mapped_trial_1_destination_base_address\":\"0x%" PRIxPTR "\"",
           (unsigned)state->post_canary_destination_base_shift_bytes,
           (uintptr_t)state->destination + state->post_canary_destination_base_shift_bytes);
#else
    printf(",\"post_canary_destination_base_shift_bytes\":%u,\"destination_base_shift_scope\":\"mapped_trial_1_only\",\"destination_allocation_shift_slack_bytes\":87,\"destination_base_shift_selection\":\"runtime_operator_command\"",
           (unsigned)state->post_canary_destination_base_shift_bytes);
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":87,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":86,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":85,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":84,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":52,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":48,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":44,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":40,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL)
    printf(",\"post_canary_destination_base_shift_bytes\":36,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#else
    printf(",\"post_canary_destination_base_shift_bytes\":32,\"destination_base_shift_scope\":\"mapped_trial_1_only\"");
#endif
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
    if (state->op651_prefix_mode) {
        printf(",\"op651_prefix_crossover\":true,\"baseline_operations\":%u"
               ",\"mapped_prefix_operations\":%u,\"operation_651_bias_bytes\":%d"
               ",\"reset_events_planned\":0,\"global_mapped_attempt_range\":[1100,1752]"
               ",\"next_boundary_start_attempt\":1755,\"boundary_reached\":false",
               (unsigned)(FULL_FRAME_COUNT + 1u), state->reset_interval_operations,
               state->operation_651_bias_bytes);
    } else
#endif
    if (state->reset_interval_operations != 0u) {
        printf(",\"unique_payload_bytes\":%u,\"baseline_operations\":%u"
               ",\"reset_interval_operations\":%u,\"mapping_cycle_operations\":%u"
               ",\"full_mapping_cycles\":%u,\"partial_cycle_operations\":%u",
               (unsigned)TOTAL_BYTES, (unsigned)(FULL_FRAME_COUNT + 1u),
               state->reset_interval_operations, (unsigned)(FULL_FRAME_COUNT + 1u),
               state->reset_interval_operations / (FULL_FRAME_COUNT + 1u),
               state->reset_interval_operations % (FULL_FRAME_COUNT + 1u));
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
        printf(",\"reset_mode\":\"BOUNDARY_DUAL_ORDER\",\"reset_sequence_order\":\"%s\",\"reset_events_planned\":2"
               ",\"boundary_reset_attempt\":1755,\"boundary_reset_completed_copies\":1754"
               ",\"boundary_internal_canary_bytes\":%u,\"boundary_internal_canary_reset_api_calls\":2"
               ",\"global_boundary_attempts\":[1755,2854]",
               state->boundary_dual_reset_order == 0u ? "RX-TX" : "TX-RX",
               (unsigned)FRAME_BYTES);
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL)
        printf(",\"boundary_selective_reset_channel\":\"%s\",\"reset_events_planned\":1"
               ",\"boundary_reset_attempt\":1755,\"boundary_reset_completed_copies\":1754"
               ",\"global_boundary_attempts\":[1755,2854]",
               state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL)
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL
        if (state->selective_reset_mask == 0u) {
            printf(",\"selective_epoch_operations\":%u,\"selective_reset_channel\":\"NONE\",\"reset_events_planned\":0"
                   ",\"global_boundary_attempts\":[1755,2854]",
                   state->reset_interval_operations);
        } else
#endif
        {
            printf(",\"selective_epoch_operations\":%u,\"selective_reset_channel\":\"%s\",\"reset_events_planned\":1"
                   ",\"unreset_channel_boundary_attempt\":1755"
                   ",\"selected_channel_boundary_attempt\":2854",
                   state->reset_interval_operations,
                   state->selective_reset_mask == ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX ? "RX" : "TX");
        }
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
        printf(",\"reset_mode\":\"NONE\",\"selected_reset_channel\":\"NONE\",\"reset_events_planned\":0"
               ",\"boundary_internal_canary_bytes\":%u,\"boundary_internal_canary_reset_api_calls\":0"
               ",\"global_boundary_attempts\":[1755,2854]", (unsigned)FRAME_BYTES);
#endif
    }
#endif
#ifndef V420_STRIDE_ROTATION_CONTROL
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL)
    printf(",\"post_reset_destination_rotation\":3,\"destination_rotation_scope\":\"post_canary_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL)
    printf(",\"post_reset_destination_rotation\":2,\"destination_rotation_scope\":\"post_canary_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL)
    printf(",\"post_reset_destination_rotation\":1,\"destination_rotation_scope\":\"post_canary_only\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL)
    printf(",\"post_reset_destination_rotation\":1,\"destination_rotation_scope\":\"whole_mapped_epoch\"");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL)
    printf(",\"post_reset_destination_rotation\":0,\"destination_rotation_scope\":\"none\"");
#endif
#endif
    printf("}\n");
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
    if (state->op651_prefix_mode && !wait_for_operation_651_host_ack(state)) {
        return false;
    }
#endif
    if (frame_mode) {
        for (unsigned trial = 0; trial < trial_count; ++trial) {
            if (mode == COPY_MODE_FRAME_ALIGNED_PSRAM) {
                if (!trial_frame_aligned_psram(state, trial)) {
                    return false;
                }
                if (state->collect_heap_samples) {
                    emit_heap_samples(state, trial);
                }
                continue;
            }
            const bool permuted = mode == COPY_MODE_FRAME_PERMUTE && trial == 1u;
            const bool phase28_destination = mode == COPY_MODE_FRAME_PHASE28_DESTINATION_1052;
            const bool phasecycle_gap_destination = mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_1084 ||
                                                    mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084 ||
                                                    mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084 ||
                                                    mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
            const unsigned destination_rotation = 0u;
            const unsigned source_rotation = 0u;
#else
            const unsigned destination_rotation =
                mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084 && trial > 0u ? 1u :
                ((mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084 ||
                  mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084) && trial > 0u ? 8u : 0u);
            const unsigned source_rotation =
                mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 && trial > 0u ? 1u : 0u;
#endif
            const bool aligned_destination = mode == COPY_MODE_FRAME_ALIGNED_DESTINATION_1052 ||
                                             phase28_destination || phasecycle_gap_destination;
            state->expected_crc = phasecycle_gap_destination
                ? expected_phasecycle_gap_mapped_crc32(destination_rotation, source_rotation)
                : expected_crc32(permuted);
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
            const bool trial_ok = mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 &&
                                  trial > 0u
                ? trial_frame_dma_reset_interval(state, trial, state->reset_interval_operations)
                : trial_frame_dma(state, trial, permuted, aligned_destination,
                                  phase28_destination, phasecycle_gap_destination,
                                  destination_rotation, source_rotation);
#else
            const bool trial_ok = trial_frame_dma(state, trial, permuted, aligned_destination,
                                                   phase28_destination, phasecycle_gap_destination,
                                                   destination_rotation, source_rotation);
#endif
            if (!trial_ok) {
                return false;
            }
            if (state->collect_heap_samples) {
                emit_heap_samples(state, trial);
            }
            printf("MCOPY {\"type\":\"stack_watermark\",\"stage\":\"after_trial\","
                   "\"trial\":%u,\"free_bytes\":%u,\"radio_initialized\":false}\n",
                   trial, (unsigned)uxTaskGetStackHighWaterMark(NULL));
            bool reinstall_after_control = false;
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL
            reinstall_after_control = mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 &&
                                      trial == 0u;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL
            reinstall_after_control = mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 &&
                                      trial == 0u;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL
            reinstall_after_control = mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 &&
                                      trial + 1u < trial_count;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL
            reinstall_after_control = mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 &&
                                      trial + 1u < trial_count;
#endif
            if (((mode == COPY_MODE_FRAME_REINSTALL && trial == 0u) || reinstall_after_control) &&
                !reinstall_frame_dma(state)) {
                return false;
            }
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL)
            if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 &&
                trial + 1u < trial_count && !reset_frame_dma_channels(state, trial)) {
                return false;
            }
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL)
            if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 && trial == 0u &&
                !reset_frame_dma_channels(state, trial)) {
                return false;
            }
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL) || defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL)
            if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 &&
                trial + 1u < trial_count &&
                !recreate_frame_dma_channels(state, trial)) {
                return false;
            }
#endif
        }
    } else {
        for (unsigned trial = 0; trial < trial_count; ++trial) {
            for (unsigned position = 0; position < 2u; ++position) {
                const unsigned path = order[trial % 2u][position];
                const bool ok = path == 0u ? trial_cpu(state, trial)
                                           : trial_dma_batch(state, trial);
                if (!ok) {
                    return false;
                }
            }
        }
    }
#ifndef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS
    printf("MCOPY {\"type\":\"done\",\"mode\":\"%s\",\"trials\":%u,\"radio_initialized\":false}\n",
           mode_label, trial_count);
#endif
    return true;
}

static void release(bench_state_t *state)
{
    if (state->batch_dma) {
        esp_async_memcpy_uninstall(state->batch_dma);
    }
    if (state->frame_dma) {
        esp_async_memcpy_uninstall(state->frame_dma);
    }
    if (state->completion) {
        vSemaphoreDelete(state->completion);
    }
    free(state->source);
    free(state->stage);
    free(state->storage);
}

void app_main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    vTaskDelay(pdMS_TO_TICKS(1500));
    char line[32];
    while (true) {
        if (!fgets(line, sizeof(line), stdin)) {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        line[strcspn(line, "\r\n")] = '\0';
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL
        printf("TRACE command=%s\n", line);
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL
        // Temporary command-path trace for radio-off protocol diagnosis. This
        // is emitted before dispatch so a missing INFO reply can be separated
        // from an INFO request that never reached the firmware reader.
        printf("TRACE command=%s", line);
#endif
        if (!strncmp(line, "SAFEINFO?", 9)) {
            printf("SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000\n");
#ifdef V420_STRIDE_ROTATION_CONTROL
        } else if (!strcmp(line, "DSTMAP?")) {
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL)
            printf("DSTMAP configured=%s shift=%u stride=%u pre_rotation=%u allowed=5068/1084/0\n",
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
            printf("DSTMAP configured=%s shift=%u stride=%u pre_rotation=%u allowed=5076/1084/0,740/1084/4,4424/1085/0,84/1085/4\n",
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL)
            printf("DSTMAP configured=%s shift=%u stride=%u pre_rotation=%u allowed=84/1084/0,84/1085/4\n",
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL)
            printf("DSTMAP configured=%s shift=%u stride=%u pre_rotation=%u allowed=84/1084/0,84/1084/8,87/1084/0,87/1084/8\n",
#else
            printf("DSTMAP configured=%s shift=%u stride=%u pre_rotation=%u allowed="
                   "84/1084/0,87/1084/0,84/1085/3,84/1085/4,87/1085/4,87/1085/5\n",
#endif
                   runtime_stride_rotation_configured ? "true" : "false",
                   (unsigned)runtime_destination_base_shift_bytes,
                   (unsigned)runtime_phasecycle_destination_stride_bytes,
                   runtime_pre_boundary_destination_rotation);
        } else if (!strncmp(line, "DSTMAP", sizeof("DSTMAP") - 1u)) {
            unsigned requested_shift = 0u;
            unsigned requested_stride = 0u;
            unsigned requested_pre_rotation = 0u;
            int command_end = 0;
            if (sscanf(line, "DSTMAP %u %u %u%n", &requested_shift,
                       &requested_stride, &requested_pre_rotation, &command_end) != 3 ||
                line[command_end] != '\0' ||
                !v420_mapping_tuple_allowed(requested_shift, requested_stride,
                                            requested_pre_rotation)) {
                runtime_stride_rotation_configured = false;
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL)
                runtime_operation_651_bias_configured = false;
                runtime_operation_651_history_order = OP651_HISTORY_UNCONFIGURED;
                printf("DSTMAP ERROR allowed=5068/1084/0 radio_initialized=false\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
                runtime_operation_651_bias_configured = false;
                printf("DSTMAP ERROR allowed=5076/1084/0,740/1084/4,4424/1085/0,84/1085/4 radio_initialized=false\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL)
                runtime_operation_651_bias_configured = false;
                printf("DSTMAP ERROR allowed=84/1084/0,84/1085/4 radio_initialized=false\n");
#else
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL)
                printf("DSTMAP ERROR allowed=84/1084/0,84/1084/8,87/1084/0,87/1084/8 radio_initialized=false\n");
#else
                printf("DSTMAP ERROR allowed=84/1084/0,87/1084/0,84/1085/3,84/1085/4,87/1085/4,87/1085/5 radio_initialized=false\n");
#endif
#endif
            } else {
                runtime_destination_base_shift_bytes = requested_shift;
                runtime_phasecycle_destination_stride_bytes = requested_stride;
                runtime_pre_boundary_destination_rotation = requested_pre_rotation;
                runtime_stride_rotation_configured = true;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
                runtime_operation_651_bias_configured = false;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
                runtime_operation_651_history_order = OP651_HISTORY_UNCONFIGURED;
#endif
                printf("DSTMAP OK shift=%u stride=%u pre_rotation=%u\n",
                       requested_shift, requested_stride, requested_pre_rotation);
            }
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
        } else if (!strcmp(line, "OP651BIAS?")) {
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
            printf("OP651BIAS configured=%s bytes=%d allowed=0 radio_initialized=false\n",
                   runtime_operation_651_bias_configured ? "true" : "false",
                   runtime_operation_651_bias_bytes);
#else
            printf("OP651BIAS configured=%s bytes=%d allowed=%s radio_initialized=false\n",
                   runtime_operation_651_bias_configured ? "true" : "false",
                   runtime_operation_651_bias_bytes,
                   runtime_phasecycle_destination_stride_bytes == 1084u ? "0,-1" : "0,+1");
#endif
        } else if (!strncmp(line, "OP651BIAS ", sizeof("OP651BIAS ") - 1u)) {
            int requested_bias = 0;
            int command_end = 0;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
            runtime_operation_651_history_order = OP651_HISTORY_UNCONFIGURED;
#endif
            if (sscanf(line, "OP651BIAS %d%n", &requested_bias, &command_end) != 1 ||
                line[command_end] != '\0' || !runtime_stride_rotation_configured ||
                !operation_651_bias_allowed(requested_bias)) {
                runtime_operation_651_bias_configured = false;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_MATCHED_PREDECESSOR_CROSSOVER_CONTROL
                printf("OP651BIAS ERROR requires an admitted DSTMAP and bias 0 for stride 1084 or +1 for stride 1085 radio_initialized=false\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
                printf("OP651BIAS ERROR requires an admitted DSTMAP and bias 0 radio_initialized=false\n");
#else
                printf("OP651BIAS ERROR requires an admitted DSTMAP and bias 0/-1 or 0/+1 radio_initialized=false\n");
#endif
            } else {
                runtime_operation_651_bias_bytes = requested_bias;
                runtime_operation_651_bias_configured = true;
                printf("OP651BIAS OK bytes=%d\n", requested_bias);
            }
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL
        } else if (!strncmp(line, "OP651TXPREUNLOCK ", sizeof("OP651TXPREUNLOCK ") - 1u)) {
            unsigned requested_enabled = 0u;
            int command_end = 0;
            if (sscanf(line, "OP651TXPREUNLOCK %u%n", &requested_enabled, &command_end) != 1 ||
                line[command_end] != '\0' || requested_enabled > 1u ||
                !runtime_stride_rotation_configured || !runtime_operation_651_bias_configured ||
                runtime_operation_651_bias_bytes != 0 ||
                runtime_operation_651_history_order == OP651_HISTORY_UNCONFIGURED) {
                runtime_tx_pre_unlock_fifo_capture_enabled = false;
                printf("OP651TXPREUNLOCK ERROR requires admitted DSTMAP, OP651BIAS 0, selected history, and 0 or 1 radio_initialized=false\n");
            } else {
                runtime_tx_pre_unlock_fifo_capture_enabled = requested_enabled != 0u;
                printf("OP651TXPREUNLOCK OK enabled=%u applied_at_idle_install=1 radio_initialized=false\n",
                       requested_enabled);
            }
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL
        } else if (!strncmp(line, "OP651RXDONEOBS ", sizeof("OP651RXDONEOBS ") - 1u)) {
            unsigned requested_enabled = 0u;
            int command_end = 0;
            if (sscanf(line, "OP651RXDONEOBS %u%n", &requested_enabled, &command_end) != 1 ||
                line[command_end] != '\0' || requested_enabled > 1u ||
                !runtime_stride_rotation_configured || !runtime_operation_651_bias_configured ||
                runtime_operation_651_bias_bytes != 0 ||
                runtime_operation_651_history_order == OP651_HISTORY_UNCONFIGURED) {
                runtime_rx_done_observer_enabled = false;
                printf("OP651RXDONEOBS ERROR requires admitted DSTMAP, OP651BIAS 0, selected history, and 0 or 1 radio_initialized=false\n");
            } else {
                runtime_rx_done_observer_enabled = requested_enabled != 0u;
                printf("OP651RXDONEOBS OK enabled=%u applied_at_idle_install=1 radio_initialized=false\n",
                       requested_enabled);
            }
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL
        } else if (!strncmp(line, "OP651RXDONEPTR ", sizeof("OP651RXDONEPTR ") - 1u)) {
            unsigned requested_enabled = 0u;
            int command_end = 0;
            if (sscanf(line, "OP651RXDONEPTR %u%n", &requested_enabled, &command_end) != 1 ||
                line[command_end] != '\0' || requested_enabled > 1u ||
                !runtime_stride_rotation_configured || !runtime_operation_651_bias_configured ||
                runtime_operation_651_bias_bytes != 0 ||
                runtime_operation_651_history_order == OP651_HISTORY_UNCONFIGURED ||
                (requested_enabled != 0u && !runtime_rx_done_observer_enabled)) {
                runtime_rx_done_pointer_capture_enabled = false;
                printf("OP651RXDONEPTR ERROR requires admitted DSTMAP, OP651BIAS 0, selected history, enabled RXDONEOBS when capture is enabled, and 0 or 1 radio_initialized=false\n");
            } else {
                runtime_rx_done_pointer_capture_enabled = requested_enabled != 0u;
                printf("OP651RXDONEPTR OK enabled=%u applied_at_idle_install=1 radio_initialized=false\n",
                       requested_enabled);
            }
#endif
#ifdef OP651_HISTORY_SCHEDULE_CONTROL
        } else if (!strcmp(line, "OP651HISTORY?")) {
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
            printf("OP651HISTORY configured=%s mode=%s allowed=head,early,late radio_initialized=false\n",
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
            printf("OP651HISTORY configured=%s mode=%s allowed=head radio_initialized=false\n",
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
            printf("OP651HISTORY configured=%s mode=%s allowed=early,late radio_initialized=false\n",
#else
            printf("OP651HISTORY configured=%s mode=%s allowed=grouped,alternating radio_initialized=false\n",
#endif
                   runtime_operation_651_history_order != OP651_HISTORY_UNCONFIGURED ? "true" : "false",
                   operation_651_history_order_name());
        } else if (!strncmp(line, "OP651HISTORY ", sizeof("OP651HISTORY ") - 1u)) {
            char requested_mode[24] = {0};
            int command_end = 0;
            const int parsed_mode = sscanf(line, "OP651HISTORY %23s%n", requested_mode, &command_end);
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
            const bool head_mode = strcmp(requested_mode, "HEAD") == 0;
            const bool early_mode = strcmp(requested_mode, "EARLY") == 0;
            const bool late_mode = strcmp(requested_mode, "LATE") == 0;
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
            const bool head_mode = strcmp(requested_mode, "HEAD") == 0;
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
            const bool early_mode = strcmp(requested_mode, "EARLY") == 0;
            const bool late_mode = strcmp(requested_mode, "LATE") == 0;
#endif
            if (parsed_mode != 1 ||
                line[command_end] != '\0' || !runtime_stride_rotation_configured ||
                !runtime_operation_651_bias_configured || runtime_operation_651_bias_bytes != 0 ||
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
                (!head_mode && !early_mode && !late_mode)) {
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
                !head_mode) {
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
                (!early_mode && !late_mode)) {
#else
                (strcmp(requested_mode, "GROUPED") != 0 &&
                 strcmp(requested_mode, "ALTERNATING") != 0)) {
#endif
                runtime_operation_651_history_order = OP651_HISTORY_UNCONFIGURED;
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
                printf("OP651HISTORY ERROR requires admitted DSTMAP, OP651BIAS 0, and HEAD, EARLY, or LATE radio_initialized=false\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
                printf("OP651HISTORY ERROR requires admitted DSTMAP, OP651BIAS 0, and HEAD radio_initialized=false\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
                printf("OP651HISTORY ERROR requires admitted DSTMAP, OP651BIAS 0, and EARLY or LATE radio_initialized=false\n");
#else
                printf("OP651HISTORY ERROR requires admitted DSTMAP, OP651BIAS 0, and GROUPED or ALTERNATING radio_initialized=false\n");
#endif
            } else {
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
                runtime_operation_651_history_order = head_mode ? OP651_HISTORY_HEAD
                    : early_mode ? OP651_HISTORY_EARLY : OP651_HISTORY_LATE;
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
                runtime_operation_651_history_order = OP651_HISTORY_HEAD;
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
                runtime_operation_651_history_order = early_mode
                    ? OP651_HISTORY_EARLY : OP651_HISTORY_LATE;
#else
                runtime_operation_651_history_order = strcmp(requested_mode, "GROUPED") == 0
                    ? OP651_HISTORY_GROUPED : OP651_HISTORY_ALTERNATING;
#endif
                printf("OP651HISTORY OK mode=%s\n", operation_651_history_order_name());
            }
#endif
#endif
        } else if (!strncmp(line, "DSTSHIFT", sizeof("DSTSHIFT") - 1u)) {
            runtime_stride_rotation_configured = false;
            printf("DSTSHIFT ERROR use=DSTMAP radio_initialized=false\n");
#endif
#if !defined(V420_STRIDE_ROTATION_CONTROL) && (defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL) || defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL) || defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL))
        } else if (!strcmp(line, "DSTSHIFT?")) {
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)
            printf("DSTSHIFT current=%u allocation_slack_bytes=117 allowed=84-117\n",
                   (unsigned)runtime_destination_base_shift_bytes);
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL)
            printf("DSTSHIFT current=%u allocation_slack_bytes=117 allowed=84,85,116,117\n",
                   (unsigned)runtime_destination_base_shift_bytes);
#else
            printf("DSTSHIFT current=%u allocation_slack_bytes=117 allowed=84-87\n",
                   (unsigned)runtime_destination_base_shift_bytes);
#endif
        } else if (!strncmp(line, "DSTSHIFT ", sizeof("DSTSHIFT ") - 1u)) {
            unsigned requested_shift = 0u;
            int command_end = 0;
            if (sscanf(line, "DSTSHIFT %u%n", &requested_shift, &command_end) != 1 ||
                line[command_end] != '\0' ||
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)
                (requested_shift < 84u || requested_shift > 117u)) {
                printf("DSTSHIFT ERROR allowed=84-117 radio_initialized=false\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL)
                (requested_shift != 84u && requested_shift != 85u &&
                 requested_shift != 116u && requested_shift != 117u)) {
                printf("DSTSHIFT ERROR allowed=84,85,116,117 radio_initialized=false\n");
#else
                (requested_shift < 84u || requested_shift > 87u)) {
                printf("DSTSHIFT ERROR allowed=84-87 radio_initialized=false\n");
#endif
            } else {
                runtime_destination_base_shift_bytes = requested_shift;
                printf("DSTSHIFT OK bytes=%u allocation_slack_bytes=117\n", requested_shift);
            }
#endif
        } else if (!strncmp(line, "VERSION?", 8)) {
            printf("VERSION {\"revision\":\"s3-quad-psram-copybench-%s\",\"profile\":\"esp32s3\"}\n",
#ifdef PSRAM_COPY_BENCH_GDMA_FREEZE_FRAME
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_STATUS
#if defined(V420_STRIDE_ROTATION_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL)
                   "4.45.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control");
#else
                   "4.44.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-observer-ab-1752-v3.19-control");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS)
                   "4.43.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET)
                   "4.42.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS)
                   "4.41.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY)
                   "4.40.4-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_VERSION_IDENTITY_CORRECTED)
                   "4.40.3-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control");
#else
                   "4.40.2-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_COMPACT_CAPS)
                   "4.40.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_CONTROL)
                   "4.40.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-capture-v3.18-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_DESCRIPTOR_OWNERSHIP_1752_CONTROL)
                   "4.39.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control");
#else
                   "4.38.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control");
#endif
#else
                   "4.37.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CONTROL)
                   "4.36.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CONTROL)
                   "4.35.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL)
                   "4.34.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL)
                   "4.33.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CONTROL)
                   "4.32.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CONTROL)
                   "4.31.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_CONTROL)
                   "4.30.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control");
#else
                   "4.29.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
                   "4.28.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
                   "4.27.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL)
                   "4.26.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_MATCHED_PREDECESSOR_CROSSOVER_CONTROL)
                   "4.25.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
                   "4.24.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_ACK_POLLING_CONTROL)
                   "4.23.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL)
                   "4.22.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-transaction-geometry-v3.7-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_TRANSACTION_GEOMETRY)
                   "4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL)
                   "4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control");
#else
                   "4.20.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)
                   "4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL)
                   "4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
                   "4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL)
                   "4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL)
                   "4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL)
                   "4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL)
                   "4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL)
                   "4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
                   "4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL)
                   "4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL)
                   "4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL)
                   "4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL)
                   "4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL)
                   "4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL)
                   "4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL)
                   "4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL)
                   "4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL)
                   "4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL)
                   "4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                   "4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL)
                   "4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL)
                   "2.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL)
                   "3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL)
                   "3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL)
                   "3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL)
                   "3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL)
                   "3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL)
                   "3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL)
                   "3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL)
                   "3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL)
                   "3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL)
                   "3.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL)
                   "2.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL)
                   "2.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL)
                   "2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL)
                   "2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL)
                   "2.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL)
                   "2.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL)
                   "2.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL)
                   "2.1.0-rx-null-extmem-phasecycle-gap32-rotate8-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL)
                   "2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL)
                   "1.9.0-rx-null-extmem-phasecycle-gap32-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASE28_DESTINATION_CONTROL)
                   "1.8.0-rx-null-extmem-phase28-guard-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL)
                   "1.6.0-rx-null-extmem-aligned-destination-control");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_BACKLOG_CONTROL)
                   "1.5.0-rx-null-extmem-backlog-control");
#else
                   "1.4.0-rx-null-extmem-status");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_LIVE_STATUS)
                   "1.3.0-rx-null-live-status");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_TERMINATION)
                   "1.2.0-rx-null-termination");
#else
                   "1.1.0-aligned-psram");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RAW_STATUS)
                   "0.9.0-gdma-raw-status");
#elif defined(PSRAM_COPY_BENCH_GDMA_DIAG)
                   "0.8.0-gdma-diag");
#else
                   "0.7.0");
#endif
        } else if (!strncmp(line, "INFO?", 5)) {
#ifdef PSRAM_COPY_BENCH_GDMA_FREEZE_FRAME
  #ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_STATUS
#if defined(V420_STRIDE_ROTATION_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.45.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control\","
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.44.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-observer-ab-1752-v3.19-control\","
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.43.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.42.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.41.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.40.4-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.40.3-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control\","
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.40.2-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control\","
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_COMPACT_CAPS)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.40.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.40.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-capture-v3.18-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_DESCRIPTOR_OWNERSHIP_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.39.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control\","
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.38.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control\","
#endif
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.37.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control\","
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.36.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.35.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.34.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.33.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.32.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.31.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.30.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control\","
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.29.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control\","
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.28.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.27.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.26.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_MATCHED_PREDECESSOR_CROSSOVER_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.25.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.24.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_ACK_POLLING_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.23.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.22.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-transaction-geometry-v3.7-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_TRANSACTION_GEOMETRY)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control\","
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.20.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control\","
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control\",")
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control\",")
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-3.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.1.0-rx-null-extmem-phasecycle-gap32-rotate8-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-1.9.0-rx-null-extmem-phasecycle-gap32-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASE28_DESTINATION_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-1.8.0-rx-null-extmem-phase28-guard-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-1.6.0-rx-null-extmem-aligned-destination-control\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_BACKLOG_CONTROL)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-1.5.0-rx-null-extmem-backlog-control\","
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-1.4.0-rx-null-extmem-status\","
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_LIVE_STATUS)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-1.3.0-rx-null-live-status\","
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_TERMINATION)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-1.2.0-rx-null-termination\","
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-1.1.0-aligned-psram\","
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RAW_STATUS)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-0.9.0-gdma-raw-status\","
#elif defined(PSRAM_COPY_BENCH_GDMA_DIAG)
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-0.8.0-gdma-diag\","
#else
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-0.7.0\","
#endif
                   "\"cpu_mhz\":%u,\"psram_mhz\":40,\"psram_initialized\":%s,"
                   "\"psram_bytes\":%u,\"radio_initialized\":false}\n",
                   CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,
                   esp_psram_is_initialized() ? "true" : "false",
                   (unsigned)esp_psram_get_size());
        } else if (!strncmp(line, "CAPS", 4)) {
#ifdef PSRAM_COPY_BENCH_GDMA_FREEZE_FRAME
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_STATUS
#if defined(V420_STRIDE_ROTATION_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_TRANSACTION_GEOMETRY)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL)
#if defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS)
#if defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4450_RX_DONE_POINTER_CAPTURE_AB_1752_V320_CONTROL RXDONEOBS RXDONEPTR COPYBENCH_V4440_RX_DONE_OBSERVER_AB_1752_V319_CONTROL COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4440_RX_DONE_OBSERVER_AB_1752_V319_CONTROL RXDONEOBS COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS)
            printf("CAPS SAFEINFO COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET)
            printf("CAPS SAFEINFO COPYBENCH_V4420_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS)
            printf("CAPS SAFEINFO COPYBENCH_V4410_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY)
            printf("CAPS SAFEINFO COPYBENCH_V4404_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY)
            printf("CAPS SAFEINFO COPYBENCH_V4403_GDMA_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#else
            printf("CAPS SAFEINFO COPYBENCH_V4402_GDMA_STATE_REGISTERS_1752_POST_RESULT_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_COMPACT_CAPS)
            printf("CAPS SAFEINFO COPYBENCH_V4401_GDMA_STATE_REGISTERS_1752_V318_COMPACT_CAPS COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4400_GDMA_STATE_REGISTERS_1752_V318_CONTROL COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_DESCRIPTOR_OWNERSHIP_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#else
            printf("CAPS SAFEINFO COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY OP651TXPREUNLOCK FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#endif
#else
            printf("CAPS SAFEINFO COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#else
            printf("CAPS SAFEINFO COPYBENCH_V4290_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_V37_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4280_OP651_HEAD_PITCH_WINDOW_V37_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4270_OP651_HISTORY_WINDOW_RELOCATION_V37_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4260_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_V37_CONTROL DSTMAP_OP651 OP651BIAS OP651HISTORY FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_MATCHED_PREDECESSOR_CROSSOVER_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4250_OP651_MATCHED_PREDECESSOR_CROSSOVER_V37_CONTROL DSTMAP_OP651 OP651BIAS FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652 OP651MATCHED\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4240_OP651_FIXED_TARGET_CROSSOVER_V37_CONTROL DSTMAP_OP651 OP651BIAS FRAMEGAP8SRC1P653 OP651ACKPOLL5S OP651TARGET652\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_ACK_POLLING_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4230_OP651_PREFIX_CROSSOVER_ACK_POLLING_V37_CONTROL DSTMAP_OP651 OP651BIAS FRAMEGAP8SRC1P653 OP651ACKPOLL5S\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4220_OP651_PREFIX_CROSSOVER_V37_CONTROL DSTMAP_OP651 OP651BIAS FRAMEGAP8SRC1P653\n");
#else
            printf("CAPS SAFEINFO COPYBENCH_V4201_GDMA_TRANSACTION_GEOMETRY_V37_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX DSTMAP_V420\n");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4210_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX DSTMAP_V421\n");
#else
            printf("CAPS SAFEINFO COPYBENCH_V4200_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_STRIDE_ROTATION_1084_1085_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX DSTMAP_V420\n");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4190_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX DSTSHIFT_84_117\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4180_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX DSTSHIFT_84_85_116_117\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4170_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX DSTSHIFT_84_87\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4160_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4150_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4140_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4131_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4120_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4110_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V4100_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V490_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V480_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V470_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V460_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V450_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V441_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V44_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V43_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL FRAMEGAP8SRC1E5920RXTX FRAMEGAP8SRC1E5920TXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V42_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL FRAMEGAP8SRC1DRXTX FRAMEGAP8SRC1DTXRX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V41_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL FRAMEGAP8SRC1SNONECAN\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V40_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL COPYBENCH_V39_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL FRAMEGAP8SRC1SRXCAN FRAMEGAP8SRC1STXCAN\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V28_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V38_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL COPYBENCH_V39_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL FRAMEGAP8SRC1SRX FRAMEGAP8SRC1STX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V38_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL FRAMEGAP8SRC1SRX FRAMEGAP8SRC1STX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V37_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL FRAMEGAP8SRC1SRX FRAMEGAP8SRC1STX FRAMEGAP8SRC1SNONE\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V36_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL FRAMEGAP8SRC1SRX FRAMEGAP8SRC1STX\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V35_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL FRAMEGAP8SRC1_INTERVAL_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V34_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V31_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V33_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V32_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V30_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V29_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V24_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V26_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V27_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V25_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V23_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V22_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL FRAMEGAP8SRC1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V21_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL FRAMEGAPROT8_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V20_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL FRAMEGAPROT1_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V19_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL FRAMEGAP321084_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASE28_DESTINATION_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V18_GDMA_RX_NULL_EXTMEM_PHASE28_GUARD_CONTROL FRAMEPHASE281052_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V16_GDMA_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL FRAMEALIGN1052_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_BACKLOG_CONTROL)
            printf("CAPS SAFEINFO COPYBENCH_V15_GDMA_RX_NULL_EXTMEM_BACKLOG_CONTROL FRAMEBACKLOG1_V1 FRAMEBACKLOG2_V1 FRAMEALIGN1024_V1\n");
#else
            printf("CAPS SAFEINFO COPYBENCH_V14_GDMA_RX_NULL_EXTMEM_STATUS FRAMEALIGN1024_V1 FRAMEBACKLOG2_V1\n");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_LIVE_STATUS)
            printf("CAPS SAFEINFO COPYBENCH_V13_GDMA_RX_NULL_LIVE_STATUS FRAMEALIGN1024_V1 FRAMEBACKLOG2_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_TERMINATION)
            printf("CAPS SAFEINFO COPYBENCH_V12_GDMA_RX_NULL FRAMEALIGN1024_V1 FRAMEBACKLOG2_V1\n");
#else
            printf("CAPS SAFEINFO COPYBENCH_V11_GDMA_ALIGNED_PSRAM FRAMEALIGN1024_V1 FRAMEBACKLOG2_V1\n");
#endif
#elif defined(PSRAM_COPY_BENCH_GDMA_RAW_STATUS)
            printf("CAPS SAFEINFO COPYBENCH_V9_GDMA_RAW_STATUS FRAMEBACKLOG2_V1\n");
#elif defined(PSRAM_COPY_BENCH_GDMA_DIAG)
            printf("CAPS SAFEINFO COPYBENCH_V8_GDMA_DIAG FRAMEBACKLOG2_V1\n");
#else
            printf("CAPS SAFEINFO COPYBENCH_V7 FRAMEONLY_V1 FRAMEPERMUTE_V2 FRAMEREINSTALL_V1 FRAMEBACKLOG2_V1\n");
#endif
        } else if ((!strncmp(line, "FRAMEGAP8SRC1SNONE", sizeof("FRAMEGAP8SRC1SNONE") - 1u) &&
                    strcmp(line, "FRAMEGAP8SRC1SNONE") != 0
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL
                    && strcmp(line, "FRAMEGAP8SRC1SNONECAN") != 0
#endif
                    ) ||
                   (!strncmp(line, "FRAMEGAP8SRC1SRX", sizeof("FRAMEGAP8SRC1SRX") - 1u) &&
                    strcmp(line, "FRAMEGAP8SRC1SRX") != 0
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                    && strcmp(line, "FRAMEGAP8SRC1SRXCAN") != 0
#endif
                    ) ||
                   (!strncmp(line, "FRAMEGAP8SRC1STX", sizeof("FRAMEGAP8SRC1STX") - 1u) &&
                    strcmp(line, "FRAMEGAP8SRC1STX") != 0
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                    && strcmp(line, "FRAMEGAP8SRC1STXCAN") != 0
#endif
                    )) {
            printf("MCOPY {\"type\":\"error\",\"stage\":\"selective_channel_reset_command\",\"radio_initialized\":false}\n");
        } else if (!strncmp(line, "COPYBENCH", 9) || !strncmp(line, "FRAMEONLY", 9) ||
                   !strncmp(line, "FRAMEPERMUTE", 12) || !strncmp(line, "FRAMEREINSTALL", 14) ||
                   !strncmp(line, "FRAMEBACKLOG1", 13) || !strncmp(line, "FRAMEBACKLOG2", 13) ||
                   !strncmp(line, "FRAMEALIGN1024", 14) ||
                   !strncmp(line, "FRAMEALIGN1052", 14) ||
                   !strncmp(line, "FRAMEPHASE281052", 16) ||
                   !strncmp(line, "FRAMEGAP321084", 14) ||
                   !strncmp(line, "FRAMEGAPROT1", 12) ||
                   !strncmp(line, "FRAMEGAPROT8", 12) ||
                   !strncmp(line, "FRAMEGAP8SRC1SNONE", sizeof("FRAMEGAP8SRC1SNONE") - 1u) ||
                   !strncmp(line, "FRAMEGAP8SRC1SRX", sizeof("FRAMEGAP8SRC1SRX") - 1u) ||
                   !strncmp(line, "FRAMEGAP8SRC1STX", sizeof("FRAMEGAP8SRC1STX") - 1u) ||
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
                   !strcmp(line, "FRAMEGAP8SRC1P653") ||
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
                   !strcmp(line, "FRAMEGAP8SRC1DRXTX") ||
                   !strcmp(line, "FRAMEGAP8SRC1DTXRX") ||
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL
                    !strcmp(line, "FRAMEGAP8SRC1E5920RXTX") ||
                    !strcmp(line, "FRAMEGAP8SRC1E5920TXRX") ||
#endif
                   !strncmp(line, "FRAMEGAP8SRC1I", 14) ||
                   !strncmp(line, "FRAMEGAP8SRC1", 13)) {
            copy_mode_t mode = COPY_MODE_CPU_BATCH;
            unsigned reset_interval_operations = 0u;
            uint32_t selective_reset_mask = 0u;
            uint8_t boundary_dual_reset_order = 0u;
            bool boundary_internal_canary_command = false;
            bool op651_prefix_command = false;
            if (!strncmp(line, "FRAMEPERMUTE", 12)) {
                mode = COPY_MODE_FRAME_PERMUTE;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
            } else if (!strcmp(line, "FRAMEGAP8SRC1P653")) {
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL
                if (!runtime_stride_rotation_configured ||
                    !runtime_operation_651_bias_configured ||
                    runtime_operation_651_history_order == OP651_HISTORY_UNCONFIGURED) {
                    printf("MCOPY {\"type\":\"error\",\"stage\":\"op651_history_order_not_configured\",\"radio_initialized\":false}\n");
                    continue;
                }
#endif
                mode = COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
                reset_interval_operations = 653u;
                op651_prefix_command = true;
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL)
            } else if (!strcmp(line, "FRAMEGAP8SRC1DRXTX") || !strcmp(line, "FRAMEGAP8SRC1DTXRX")
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL
                       || !strcmp(line, "FRAMEGAP8SRC1E5920RXTX") || !strcmp(line, "FRAMEGAP8SRC1E5920TXRX")
#endif
                       ) {
                boundary_dual_reset_order =
                    (!strcmp(line, "FRAMEGAP8SRC1DTXRX") || !strcmp(line, "FRAMEGAP8SRC1E5920TXRX")) ? 1u : 0u;
                selective_reset_mask = boundary_dual_reset_order == 0u
                    ? ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX : ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX;
                boundary_internal_canary_command = true;
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL
                reset_interval_operations =
                    (!strcmp(line, "FRAMEGAP8SRC1E5920RXTX") || !strcmp(line, "FRAMEGAP8SRC1E5920TXRX"))
                        ? EXTENDED_EPOCH_OPERATIONS : 1755u;
#else
                reset_interval_operations = 1755u;
#endif
                mode = COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
#endif
            } else if (!strcmp(line, "FRAMEGAP8SRC1SRX") || !strcmp(line, "FRAMEGAP8SRC1STX") ||
                       !strcmp(line, "FRAMEGAP8SRC1SNONE")
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                       || !strcmp(line, "FRAMEGAP8SRC1SRXCAN") || !strcmp(line, "FRAMEGAP8SRC1STXCAN")
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL
                       || !strcmp(line, "FRAMEGAP8SRC1SNONECAN")
#endif
                       ) {
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                selective_reset_mask = (!strcmp(line, "FRAMEGAP8SRC1SRX")
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                    || !strcmp(line, "FRAMEGAP8SRC1SRXCAN")
#endif
                    )
                    ? ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_RX
                    : ((!strcmp(line, "FRAMEGAP8SRC1STX")
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                       || !strcmp(line, "FRAMEGAP8SRC1STXCAN")
#endif
                       )
                       ? ESP_ASYNC_MEMCPY_GDMA_RESET_MASK_TX : 0u);
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                boundary_internal_canary_command =
                    !strcmp(line, "FRAMEGAP8SRC1SRXCAN") || !strcmp(line, "FRAMEGAP8SRC1STXCAN")
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL
                    || !strcmp(line, "FRAMEGAP8SRC1SNONECAN")
#endif
                    ;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL
                if (selective_reset_mask == 0u) {
                    printf("MCOPY {\"type\":\"error\",\"stage\":\"boundary_selective_reset_requires_rx_or_tx\",\"radio_initialized\":false}\n");
                    continue;
                }
#elif !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL) && \
      !defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
                if (!strcmp(line, "FRAMEGAP8SRC1SNONE")) {
                    printf("MCOPY {\"type\":\"error\",\"stage\":\"no_reset_unsupported\",\"radio_initialized\":false}\n");
                    continue;
                }
#endif
                reset_interval_operations = 1755u;
                mode = COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
#else
                printf("MCOPY {\"type\":\"error\",\"stage\":\"selective_channel_reset_unsupported\",\"radio_initialized\":false}\n");
                continue;
#endif
            } else if (!strncmp(line, "FRAMEGAP8SRC1I", 14)) {
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL
                int command_end = 0;
                if (sscanf(line, "FRAMEGAP8SRC1I%u%n", &reset_interval_operations, &command_end) != 1 ||
                    line[command_end] != '\0' ||
                    (reset_interval_operations != 1754u && reset_interval_operations != 1755u)) {
                    printf("MCOPY {\"type\":\"error\",\"stage\":\"reset_interval_command\",\"radio_initialized\":false}\n");
                    continue;
                }
                mode = COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
#else
                printf("MCOPY {\"type\":\"error\",\"stage\":\"reset_interval_unsupported\",\"radio_initialized\":false}\n");
                continue;
#endif
            } else if (!strncmp(line, "FRAMEGAP8SRC1", 13)) {
                mode = COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084;
            } else if (!strncmp(line, "FRAMEGAPROT8", 12)) {
                mode = COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE8_1084;
            } else if (!strncmp(line, "FRAMEGAPROT1", 12)) {
                mode = COPY_MODE_FRAME_PHASECYCLE_GAP32_ROTATE1_1084;
            } else if (!strncmp(line, "FRAMEGAP321084", 14)) {
                mode = COPY_MODE_FRAME_PHASECYCLE_GAP32_1084;
            } else if (!strncmp(line, "FRAMEPHASE281052", 16)) {
                mode = COPY_MODE_FRAME_PHASE28_DESTINATION_1052;
            } else if (!strncmp(line, "FRAMEALIGN1052", 14)) {
                mode = COPY_MODE_FRAME_ALIGNED_DESTINATION_1052;
            } else if (!strncmp(line, "FRAMEALIGN1024", 14)) {
                mode = COPY_MODE_FRAME_ALIGNED_PSRAM;
            } else if (!strncmp(line, "FRAMEBACKLOG1", 13)) {
                mode = COPY_MODE_FRAME_BACKLOG1;
            } else if (!strncmp(line, "FRAMEBACKLOG2", 13)) {
                mode = COPY_MODE_FRAME_BACKLOG2;
            } else if (!strncmp(line, "FRAMEREINSTALL", 14)) {
                mode = COPY_MODE_FRAME_REINSTALL;
            } else if (!strncmp(line, "FRAMEONLY", 9)) {
                mode = COPY_MODE_FRAME_REPEAT;
            }
#ifdef V420_STRIDE_ROTATION_CONTROL
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
            if (!op651_prefix_command) {
                printf("MCOPY {\"type\":\"error\",\"stage\":\"op651_prefix_command_required\",\"radio_initialized\":false}\n");
                continue;
            }
#endif
            if (mode == COPY_MODE_FRAME_PHASECYCLE_GAP32_SOURCE1_ROTATE8_1084 &&
                (!runtime_stride_rotation_configured ||
                 !v420_mapping_tuple_allowed((unsigned)runtime_destination_base_shift_bytes,
                                             (unsigned)runtime_phasecycle_destination_stride_bytes,
                                             runtime_pre_boundary_destination_rotation) ||
                 reset_interval_operations !=
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
                    (op651_prefix_command ? 653u : EXTENDED_EPOCH_OPERATIONS) ||
                 !op651_prefix_command || !runtime_operation_651_bias_configured)) {
#else
                    EXTENDED_EPOCH_OPERATIONS)) {
#endif
                runtime_stride_rotation_configured = false;
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
                runtime_operation_651_bias_configured = false;
#endif
                printf("MCOPY {\"type\":\"error\",\"stage\":\"runtime_stride_rotation_not_configured\",\"radio_initialized\":false}\n");
                continue;
            }
#else
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL
            if (runtime_destination_base_shift_bytes < 84u || runtime_destination_base_shift_bytes > 117u) {
                printf("MCOPY {\"type\":\"error\",\"stage\":\"runtime_destination_shift_not_configured\",\"allowed_min\":84,\"allowed_max\":117,\"radio_initialized\":false}\n");
                continue;
            }
#elif defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL)
            if (runtime_destination_base_shift_bytes != 84u && runtime_destination_base_shift_bytes != 85u &&
                runtime_destination_base_shift_bytes != 116u && runtime_destination_base_shift_bytes != 117u) {
                printf("MCOPY {\"type\":\"error\",\"stage\":\"runtime_destination_shift_not_configured\",\"allowed\":[84,85,116,117],\"radio_initialized\":false}\n");
                continue;
            }
#else
#endif
#endif
#endif
            bench_state_t *state = heap_caps_calloc(1, sizeof(*state),
                                                     MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
            if (!state) {
                printf("MCOPY {\"type\":\"error\",\"stage\":\"state_allocation\",\"radio_initialized\":false}\n");
                continue;
            }
            if (!prepare(state, mode)) {
                release(state);
                free(state);
                continue;
            }
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL
            state->post_canary_destination_base_shift_bytes = runtime_destination_base_shift_bytes;
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
            state->reset_interval_operations = reset_interval_operations;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL
            state->op651_prefix_mode = op651_prefix_command;
            state->operation_651_bias_bytes = runtime_operation_651_bias_bytes;
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
            state->selective_reset_mask = selective_reset_mask;
#endif
#ifdef PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL
            state->boundary_dual_reset_order = boundary_dual_reset_order;
            state->boundary_dual_reset_step = 0u;
#endif
#if defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL) || \
    defined(PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL)
            state->boundary_internal_canary_enabled = boundary_internal_canary_command;
#endif
            const bool ok = run_trials(state, mode);
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS
            emit_post_result_gdma_snapshots(state->frame_dma);
#endif
            if (!ok) {
                printf("MCOPY {\"type\":\"done\",\"result\":\"FAIL\",\"mode\":\"%s\",\"trials\":%u,\"radio_initialized\":false}\n",
                       mode_name(mode), mode_trial_count(mode));
                fflush(stdout);
                if (state->dma_may_be_active) {
                    // Do not free buffers while timed-out GDMA might own them.
                    // Reset the peripheral before driver or heap cleanup.
                    vTaskDelay(pdMS_TO_TICKS(100));
                    esp_restart();
                }
            }
#ifdef PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS
            else {
                printf("MCOPY {\"type\":\"done\",\"mode\":\"%s\",\"trials\":%u,\"radio_initialized\":false}\n",
                       mode_name(mode), mode_trial_count(mode));
                fflush(stdout);
            }
#endif
            release(state);
            free(state);
        }
    }
}
