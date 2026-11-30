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
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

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
#define MAX_OPS (FULL_FRAME_COUNT + 1u)
#define GUARD_BYTES 32u
#define HEAP_SAMPLE_INTERVAL 128u
#define MAX_HEAP_SAMPLES 20u

_Static_assert(TOTAL_BYTES == 1156004u, "spool byte count changed");
_Static_assert(BATCH_BYTES == 8416u && (BATCH_BYTES % 32u) == 0u,
               "eight-frame DMA burst alignment changed");
_Static_assert((FRAME_BYTES % 32u) == 28u, "frame alignment characterization changed");
_Static_assert(BATCH_COUNT == 137u && TAIL_BYTES == 3012u,
               "batched DMA tail characterization changed");

typedef enum {
    COPY_MODE_CPU_BATCH,
    COPY_MODE_FRAME_REPEAT,
    COPY_MODE_FRAME_PERMUTE,
    COPY_MODE_FRAME_REINSTALL,
    COPY_MODE_FRAME_BACKLOG2,
} copy_mode_t;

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
    volatile uint32_t application_callbacks;
    volatile uint32_t semaphore_give_failures;
    bool collect_heap_samples;
    heap_sample_t heap_samples[MAX_HEAP_SAMPLES];
    size_t heap_sample_count;
} bench_state_t;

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

static bool verify_guards(const bench_state_t *state)
{
    for (size_t i = 0; i < GUARD_BYTES; ++i) {
        if (state->storage[i] != 0xa5u ||
            state->destination[TOTAL_BYTES + i] != 0x5au) {
            return false;
        }
    }
    return true;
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
                                  mode == COPY_MODE_FRAME_BACKLOG2;
    if (!esp_psram_is_initialized() || esp_psram_get_size() != 2097152u) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"psram_identity\",\"radio_initialized\":false}\n");
        return false;
    }
    state->source = heap_caps_aligned_alloc(32u, SOURCE_PERIOD,
                                            MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA | MALLOC_CAP_8BIT);
    state->stage = heap_caps_aligned_alloc(32u, BATCH_BYTES,
                                          MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA | MALLOC_CAP_8BIT);
    state->storage = heap_caps_aligned_alloc(32u, TOTAL_BYTES + 2u * GUARD_BYTES,
                                             MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    state->completion = xSemaphoreCreateBinary();
    if (!state->source || !state->stage || !state->storage || !state->completion) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"allocation\",\"radio_initialized\":false}\n");
        return false;
    }
    state->destination = state->storage + GUARD_BYTES;
    if (!esp_ptr_internal(state->source) || !esp_ptr_internal(state->stage) ||
        !esp_ptr_external_ram(state->storage) ||
        (((uintptr_t)state->source | (uintptr_t)state->stage |
          (uintptr_t)state->destination) & 31u) != 0u) {
        printf("MCOPY {\"type\":\"error\",\"stage\":\"memory_placement_or_alignment\",\"radio_initialized\":false}\n");
        return false;
    }
    for (size_t i = 0; i < SOURCE_PERIOD; ++i) {
        state->source[i] = sample_byte(i);
    }
    state->expected_crc = expected_crc32(false);
    memset(state->stage, 0, BATCH_BYTES);
    memset(state->storage, 0xa5, GUARD_BYTES);
    memset(state->destination, 0, TOTAL_BYTES);
    memset(state->destination + TOTAL_BYTES, 0x5a, GUARD_BYTES);
    state->internal_free_after_alloc = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    state->internal_largest_after_alloc = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    state->psram_free_after_alloc = heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    state->psram_largest_after_alloc = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);

    state->frame_dma_backlog = frame_mode
        ? (mode == COPY_MODE_FRAME_BACKLOG2 ? 2u : 1u)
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
    state->internal_free_after_dma_install = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    state->internal_largest_after_dma_install = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    return true;
}

static bool dma_copy(bench_state_t *state, async_memcpy_handle_t dma,
                     uint8_t *destination, const uint8_t *source, size_t length,
                     unsigned trial, const char *path, unsigned operation,
                     size_t source_offset,
                     uint32_t *submit_cycles, uint32_t *completion_cycles)
{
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
               "\"operation_index\":%u,\"src_offset\":%u,\"dst_offset\":%u,\"bytes\":%u,"
               "\"application_callbacks\":%" PRIu32 ",\"semaphore_give_failures\":%" PRIu32 ","
               "\"callback_timeout_ms\":5000,",
               trial, path, operation, (unsigned)source_offset,
               (unsigned)(destination - state->destination), (unsigned)length,
               callbacks, give_failures);
        print_heap_samples_array(state);
        printf(",\"radio_initialized\":false}\n");
        return false;
    }
    state->dma_may_be_active = false;
    *completion_cycles = esp_cpu_get_cycle_count() - start;
    return true;
}

static bool finish_trial(bench_state_t *state, const char *path, unsigned trial,
                         size_t operation_count, size_t dma_operation_count,
                         uint32_t tail_cycles, uint32_t *latency,
                         uint32_t *submission, uint32_t *staging,
                         size_t metric_count, int64_t elapsed_us, bool permuted)
{
    uint32_t actual_crc = 0;
    const uint32_t data_errors = verify_content(state, &actual_crc, permuted);
    const bool guards_ok = verify_guards(state);
    const uint32_t expected_crc = state->expected_crc;
    const cycle_stats_t latency_stats = stats(latency, metric_count);
    const cycle_stats_t submission_stats = stats(submission, dma_operation_count);
    const cycle_stats_t staging_stats = stats(staging, strcmp(path, "dma_batch8") == 0 ? dma_operation_count : 0u);
    const uint64_t rate = elapsed_us > 0 ? ((uint64_t)TOTAL_BYTES * 1000000u) / (uint64_t)elapsed_us : 0u;
    const bool pass = data_errors == 0u && guards_ok && actual_crc == expected_crc;
    uint32_t callbacks;
    uint32_t give_failures;
    portENTER_CRITICAL(&callback_counter_lock);
    callbacks = state->application_callbacks;
    give_failures = state->semaphore_give_failures;
    portEXIT_CRITICAL(&callback_counter_lock);
    printf("MCOPY {\"type\":\"trial\",\"path\":\"%s\",\"trial\":%u,\"destination_mapping\":\"%s\","
           "\"result\":\"%s\",\"bytes\":%u,\"operations\":%u,"
           "\"dma_operations\":%u,\"elapsed_us\":%" PRId64 ",\"bytes_per_second\":%" PRIu64 ","
           "\"latency_p50_cycles\":%" PRIu32 ",\"latency_p95_cycles\":%" PRIu32 ",\"latency_max_cycles\":%" PRIu32 ","
           "\"submission_p50_cycles\":%" PRIu32 ",\"submission_p95_cycles\":%" PRIu32 ",\"submission_max_cycles\":%" PRIu32 ","
           "\"staging_p50_cycles\":%" PRIu32 ",\"staging_p95_cycles\":%" PRIu32 ",\"staging_max_cycles\":%" PRIu32 ","
           "\"application_callbacks\":%" PRIu32 ",\"semaphore_give_failures\":%" PRIu32 ","
           "\"tail_cpu_cycles\":%" PRIu32 ",\"expected_crc32\":\"%08" PRIX32 "\","
           "\"actual_crc32\":\"%08" PRIX32 "\",\"data_errors\":%" PRIu32 ","
           "\"guards_ok\":%s,\"radio_initialized\":false}\n",
           path, trial, permuted ? "source_frame_i_to_slot_7i_mod_1098" : "sequential",
           pass ? "PASS" : "FAIL", (unsigned)TOTAL_BYTES,
           (unsigned)operation_count, (unsigned)dma_operation_count, elapsed_us, rate,
           latency_stats.p50, latency_stats.p95, latency_stats.maximum,
           submission_stats.p50, submission_stats.p95, submission_stats.maximum,
           staging_stats.p50, staging_stats.p95, staging_stats.maximum,
           callbacks, give_failures, tail_cycles, expected_crc, actual_crc, data_errors,
           guards_ok ? "true" : "false");
    return pass;
}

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
    return finish_trial(state, "cpu_frame", trial, FULL_FRAME_COUNT + 1u, 0u, 0u,
                        state->latency, state->submission, state->staging,
                        FULL_FRAME_COUNT + 1u, elapsed, false);
}

static bool trial_frame_dma(bench_state_t *state, unsigned trial, bool permuted)
{
    memset(state->destination, 0, TOTAL_BYTES);
    record_heap_sample(state, trial, 0u);
    int64_t begin = esp_timer_get_time();
    for (unsigned frame = 0; frame < FULL_FRAME_COUNT; ++frame) {
        const size_t source_offset = ((size_t)frame * FRAME_BYTES) % SOURCE_PERIOD;
        const size_t destination_slot = permuted
            ? ((size_t)DESTINATION_PERMUTATION_FACTOR * frame) % FULL_FRAME_COUNT
            : frame;
        const size_t destination_offset = destination_slot * FRAME_BYTES;
        if (!dma_copy(state, state->frame_dma, state->destination + destination_offset,
                      state->source + source_offset, FRAME_BYTES,
                      trial, "dma_frame", frame,
                      source_offset,
                      &state->submission[frame], &state->latency[frame])) {
            return false;
        }
        if (((frame + 1u) % HEAP_SAMPLE_INTERVAL) == 0u) {
            record_heap_sample(state, trial, frame + 1u);
        }
    }
    const size_t last_offset = ((size_t)FULL_FRAME_COUNT * FRAME_BYTES) % SOURCE_PERIOD;
    const size_t last_destination_offset = FULL_FRAME_COUNT * FRAME_BYTES;
    if (!dma_copy(state, state->frame_dma, state->destination + last_destination_offset,
                  state->source + last_offset, LAST_FRAME_BYTES,
                  trial, "dma_frame", FULL_FRAME_COUNT,
                  last_offset,
                  &state->submission[FULL_FRAME_COUNT], &state->latency[FULL_FRAME_COUNT])) {
        return false;
    }
    record_heap_sample(state, trial, FULL_FRAME_COUNT + 1u);
    const int64_t elapsed = esp_timer_get_time() - begin;
    return finish_trial(state, "dma_frame", trial, FULL_FRAME_COUNT + 1u,
                        FULL_FRAME_COUNT + 1u, 0u, state->latency,
                        state->submission, state->staging, FULL_FRAME_COUNT + 1u, elapsed,
                        permuted);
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
                      trial, "dma_batch8", batch,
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
                        BATCH_COUNT, tail_cycles, state->latency, state->submission,
                        state->staging, BATCH_COUNT, elapsed, false);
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
        .backlog = 1u,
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
    portENTER_CRITICAL(&callback_counter_lock);
    state->application_callbacks = 0u;
    state->semaphore_give_failures = 0u;
    portEXIT_CRITICAL(&callback_counter_lock);
    printf("MCOPY {\"type\":\"reinstall\",\"result\":\"PASS\",\"install_us\":%" PRId64 ","
           "\"internal_free\":%u,\"internal_largest\":%u,\"radio_initialized\":false}\n",
           state->frame_dma_reinstall_us,
           (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
           (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
    return true;
}

static bool run_trials(bench_state_t *state, copy_mode_t mode)
{
    static const unsigned order[2][2] = {
        {0u, 1u}, {1u, 0u}
    };
    const bool frame_mode = mode != COPY_MODE_CPU_BATCH;
    const unsigned trial_count = mode == COPY_MODE_FRAME_PERMUTE
        ? FRAME_PERMUTE_TRIALS
        : (mode == COPY_MODE_FRAME_BACKLOG2 ? FRAME_BACKLOG2_TRIALS
           : (mode == COPY_MODE_FRAME_REINSTALL ? FRAME_REINSTALL_TRIALS
              : (frame_mode ? FRAME_REPEAT_TRIALS : TRIALS)));
    const char *mode_name = mode == COPY_MODE_CPU_BATCH ? "cpu_batch"
        : (mode == COPY_MODE_FRAME_PERMUTE ? "frame_permute"
           : (mode == COPY_MODE_FRAME_BACKLOG2 ? "frame_backlog2"
              : (mode == COPY_MODE_FRAME_REINSTALL ? "frame_reinstall" : "frame_repeat")));
    printf("MCOPY {\"type\":\"setup\",\"mode\":\"%s\",\"trials\":%u,\"bytes\":%u,\"state_bytes\":%u,"
           "\"source_period_bytes\":%u,\"frame_dma_install_us\":%" PRId64 ","
           "\"frame_dma_backlog\":%u,"
           "\"batch_dma_install_us\":%" PRId64 ",\"internal_free_after_alloc\":%u,"
           "\"internal_largest_after_alloc\":%u,\"psram_free_after_alloc\":%u,"
           "\"psram_largest_after_alloc\":%u,\"internal_free_after_dma_install\":%u,"
           "\"internal_largest_after_dma_install\":%u,\"radio_initialized\":false}\n",
           mode_name, trial_count,
           (unsigned)TOTAL_BYTES, (unsigned)sizeof(bench_state_t), (unsigned)SOURCE_PERIOD,
           state->frame_dma_install_us, (unsigned)state->frame_dma_backlog,
           state->batch_dma_install_us,
           (unsigned)state->internal_free_after_alloc,
           (unsigned)state->internal_largest_after_alloc,
           (unsigned)state->psram_free_after_alloc,
           (unsigned)state->psram_largest_after_alloc,
           (unsigned)state->internal_free_after_dma_install,
           (unsigned)state->internal_largest_after_dma_install);
    if (frame_mode) {
        for (unsigned trial = 0; trial < trial_count; ++trial) {
            const bool permuted = mode == COPY_MODE_FRAME_PERMUTE && trial == 1u;
            state->expected_crc = expected_crc32(permuted);
            if (!trial_frame_dma(state, trial, permuted)) {
                return false;
            }
            if (state->collect_heap_samples) {
                emit_heap_samples(state, trial);
            }
            if (mode == COPY_MODE_FRAME_REINSTALL && trial == 0u &&
                !reinstall_frame_dma(state)) {
                return false;
            }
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
    printf("MCOPY {\"type\":\"done\",\"mode\":\"%s\",\"trials\":%u,\"radio_initialized\":false}\n",
           mode_name, trial_count);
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
        if (!strncmp(line, "SAFEINFO?", 9)) {
            printf("SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000\n");
        } else if (!strncmp(line, "VERSION?", 8)) {
            printf("VERSION {\"revision\":\"s3-quad-psram-copybench-0.7.0\",\"profile\":\"esp32s3\"}\n");
        } else if (!strncmp(line, "INFO?", 5)) {
            printf("MCOPY {\"type\":\"info\",\"profile\":\"s3-quad-psram-copybench-0.7.0\","
                   "\"cpu_mhz\":%u,\"psram_mhz\":40,\"psram_initialized\":%s,"
                   "\"psram_bytes\":%u,\"radio_initialized\":false}\n",
                   CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,
                   esp_psram_is_initialized() ? "true" : "false",
                   (unsigned)esp_psram_get_size());
        } else if (!strncmp(line, "CAPS", 4)) {
            printf("CAPS SAFEINFO COPYBENCH_V7 FRAMEONLY_V1 FRAMEPERMUTE_V2 FRAMEREINSTALL_V1 FRAMEBACKLOG2_V1\n");
        } else if (!strncmp(line, "COPYBENCH", 9) || !strncmp(line, "FRAMEONLY", 9) ||
                   !strncmp(line, "FRAMEPERMUTE", 12) || !strncmp(line, "FRAMEREINSTALL", 14) ||
                   !strncmp(line, "FRAMEBACKLOG2", 13)) {
            const copy_mode_t mode = !strncmp(line, "FRAMEPERMUTE", 12)
                ? COPY_MODE_FRAME_PERMUTE
                : (!strncmp(line, "FRAMEBACKLOG2", 13) ? COPY_MODE_FRAME_BACKLOG2
                   : (!strncmp(line, "FRAMEREINSTALL", 14) ? COPY_MODE_FRAME_REINSTALL
                      : (!strncmp(line, "FRAMEONLY", 9) ? COPY_MODE_FRAME_REPEAT : COPY_MODE_CPU_BATCH)));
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
            const bool ok = run_trials(state, mode);
            if (!ok) {
                printf("MCOPY {\"type\":\"done\",\"result\":\"FAIL\",\"radio_initialized\":false}\n");
                fflush(stdout);
                if (state->dma_may_be_active) {
                    // Do not free buffers while timed-out GDMA might own them.
                    // Reset the peripheral before driver or heap cleanup.
                    vTaskDelay(pdMS_TO_TICKS(100));
                    esp_restart();
                }
            }
            release(state);
            free(state);
        }
    }
}
