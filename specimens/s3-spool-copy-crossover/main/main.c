#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_async_memcpy.h"
#include "esp_attr.h"
#include "esp_cpu.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_memory_utils.h"
#include "esp_psram.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_private/esp_clk.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

#define PROFILE "s3-spool-copy-crossover-0.1.0"
#define FRAME_BYTES 1052u
#define FULL_FRAME_COUNT 1098u
#define FINAL_FRAME_BYTES 908u
#define FRAME_COUNT (FULL_FRAME_COUNT + 1u)
#define GROUP_FRAMES 8u
#define GROUP_BYTES (GROUP_FRAMES * FRAME_BYTES)
#define GROUP_COUNT (FULL_FRAME_COUNT / GROUP_FRAMES)
#define BATCH_FULL_FRAME_COUNT (GROUP_COUNT * GROUP_FRAMES)
#define TAIL_FRAME_COUNT (FRAME_COUNT - BATCH_FULL_FRAME_COUNT)
#define TAIL_BYTES ((FULL_FRAME_COUNT - BATCH_FULL_FRAME_COUNT) * FRAME_BYTES + FINAL_FRAME_BYTES)
#define DATA_BYTES ((size_t)FULL_FRAME_COUNT * FRAME_BYTES + FINAL_FRAME_BYTES)
#define GUARD_BYTES 32u
#define GUARD_HEAD_BYTE 0xC3u
#define GUARD_TAIL_BYTE 0x3Cu
#define DESTINATION_FILL_BYTE 0xA5u
#define TRIAL_COUNT 12u
#define PATH_COUNT 3u
#define DMA_WAIT_MS 2000u

_Static_assert(GROUP_COUNT == 137u, "plan expects 137 eight-frame transfers");
_Static_assert(BATCH_FULL_FRAME_COUNT == 1096u, "plan expects 1,096 staged frames");
_Static_assert(TAIL_BYTES == 3012u, "plan expects a 3,012-byte CPU tail");
_Static_assert(TAIL_FRAME_COUNT == 3u, "plan expects three synthetic tail blocks");
_Static_assert(GROUP_BYTES == 8416u && (GROUP_BYTES % 32u) == 0u,
               "eight IQS-sized frames must be 32-byte aligned");
_Static_assert(DATA_BYTES == 1156004u, "unexpected spool extent");

typedef enum {
    PATH_CPU = 0,
    PATH_GDMA_FRAME = 1,
    PATH_GDMA_BATCH = 2,
} path_id_t;

typedef struct {
    uint32_t count;
    uint32_t median_cycles;
    uint32_t p95_cycles;
    uint32_t max_cycles;
} latency_summary_t;

typedef struct {
    volatile uint32_t completion_ccount;
    volatile int64_t completion_us;
} transfer_context_t;

typedef struct {
    path_id_t path;
    unsigned trial;
    unsigned order_index;
    path_id_t order[PATH_COUNT];
    int64_t elapsed_us;
    uint64_t fixture_generation_us;
    uint64_t cpu_copy_cycles;
    uint64_t stage_copy_cycles;
    uint64_t dma_submission_cycles;
    uint64_t dma_callback_latency_cycles;
    uint64_t dma_completion_after_return_cycles;
    uint64_t dma_completion_after_return_us;
    uint64_t dma_task_wait_us;
    uint32_t cpu_copy_count;
    uint32_t stage_copy_count;
    uint32_t stage_bytes;
    uint32_t tail_stage_copy_count;
    uint32_t tail_stage_bytes;
    uint64_t tail_stage_cycles;
    uint32_t dma_copy_count;
    uint32_t dma_burst_bytes;
    uint32_t frame_latency[FRAME_COUNT];
    uint32_t batch_dma_latency[GROUP_COUNT];
    uint32_t stage_group_latency[GROUP_COUNT];
    uint32_t tail_stage_latency[TAIL_FRAME_COUNT];
    uint32_t tail_latency[1];
    latency_summary_t frame_summary;
    latency_summary_t batch_dma_summary;
    latency_summary_t stage_summary;
    latency_summary_t tail_stage_summary;
    latency_summary_t tail_summary;
    uint64_t driver_install_us;
    uint64_t driver_uninstall_us;
    size_t internal_free_before;
    size_t internal_free_after_install;
    size_t internal_free_after_uninstall;
    size_t internal_largest_before;
    size_t internal_largest_after_install;
    size_t psram_free_before;
    size_t psram_free_after;
    size_t psram_largest_before;
    size_t psram_largest_after;
    uint32_t content_mismatches;
    uint32_t frame_crc_mismatches;
    uint32_t expected_crc32;
    uint32_t actual_crc32;
    bool leading_guard_ok;
    bool trailing_guard_ok;
    bool callbacks_ok;
} path_metrics_t;

static DRAM_ATTR uint8_t frame_buffer[FRAME_BYTES] __attribute__((aligned(32)));
static DRAM_ATTR uint8_t stage_buffer[GROUP_BYTES] __attribute__((aligned(32)));
static DRAM_ATTR uint8_t tail_buffer[TAIL_BYTES] __attribute__((aligned(32)));
static SemaphoreHandle_t copy_done_semaphore;
static uint8_t *destination_allocation;
static uint8_t *destination_data;
static async_memcpy_handle_t async_copy_driver;
static uint32_t expected_stream_crc32;
static uint32_t cpu_frequency_hz;
static path_metrics_t active_path_metrics;
static uint32_t crc32_table[256];

static const path_id_t path_orders[TRIAL_COUNT][PATH_COUNT] = {
    {PATH_CPU, PATH_GDMA_FRAME, PATH_GDMA_BATCH},
    {PATH_CPU, PATH_GDMA_BATCH, PATH_GDMA_FRAME},
    {PATH_GDMA_FRAME, PATH_CPU, PATH_GDMA_BATCH},
    {PATH_GDMA_FRAME, PATH_GDMA_BATCH, PATH_CPU},
    {PATH_GDMA_BATCH, PATH_CPU, PATH_GDMA_FRAME},
    {PATH_GDMA_BATCH, PATH_GDMA_FRAME, PATH_CPU},
    {PATH_CPU, PATH_GDMA_FRAME, PATH_GDMA_BATCH},
    {PATH_CPU, PATH_GDMA_BATCH, PATH_GDMA_FRAME},
    {PATH_GDMA_FRAME, PATH_CPU, PATH_GDMA_BATCH},
    {PATH_GDMA_FRAME, PATH_GDMA_BATCH, PATH_CPU},
    {PATH_GDMA_BATCH, PATH_CPU, PATH_GDMA_FRAME},
    {PATH_GDMA_BATCH, PATH_GDMA_FRAME, PATH_CPU},
};

static const char *path_name(path_id_t path)
{
    switch (path) {
    case PATH_CPU: return "cpu_memcpy_per_frame";
    case PATH_GDMA_FRAME: return "ahb_gdma_per_frame_no_burst";
    case PATH_GDMA_BATCH: return "internal_stage_8_then_ahb_gdma_burst32_cpu_tail";
    default: return "invalid";
    }
}

static size_t frame_length(unsigned frame_index)
{
    return frame_index < FULL_FRAME_COUNT ? FRAME_BYTES : FINAL_FRAME_BYTES;
}

static uint8_t fixture_payload_byte(uint32_t frame_index, uint32_t byte_index)
{
    uint32_t value = 0x9E3779B9u ^ (frame_index * 0x85EBCA6Bu) ^ (byte_index * 0xC2B2AE35u);
    value ^= value >> 16;
    value *= 0x7FEB352Du;
    value ^= value >> 15;
    value *= 0x846CA68Bu;
    value ^= value >> 16;
    return (uint8_t)value;
}

/* Synthetic IQS-frame-sized fixture. It is deterministic data, not RF samples. */
static void fill_fixture_frame(uint8_t *buffer, unsigned frame_index, size_t length)
{
    memset(buffer, 0, length);
    if (length >= 12u) {
        memcpy(buffer, "IQC1", 4u);
        buffer[4] = (uint8_t)frame_index;
        buffer[5] = (uint8_t)(frame_index >> 8);
        buffer[6] = (uint8_t)(frame_index >> 16);
        buffer[7] = (uint8_t)(frame_index >> 24);
        buffer[8] = (uint8_t)length;
        buffer[9] = (uint8_t)(length >> 8);
        buffer[10] = 0xA1u;
        buffer[11] = 0x5Eu;
        for (size_t i = 12u; i < length; ++i) {
            buffer[i] = fixture_payload_byte(frame_index, (uint32_t)i);
        }
    }
}

static uint32_t crc32_update(uint32_t crc, const uint8_t *bytes, size_t length)
{
    for (size_t i = 0; i < length; ++i) {
        crc = crc32_table[(crc ^ bytes[i]) & 0xFFu] ^ (crc >> 8);
    }
    return crc;
}

static void initialize_crc32_table(void)
{
    for (uint32_t i = 0; i < 256u; ++i) {
        uint32_t value = i;
        for (unsigned bit = 0; bit < 8u; ++bit) {
            const uint32_t mask = (uint32_t)-(int32_t)(value & 1u);
            value = (value >> 1) ^ (0xEDB88320u & mask);
        }
        crc32_table[i] = value;
    }
}

static uint32_t crc32_bytes(const uint8_t *bytes, size_t length)
{
    return crc32_update(0xFFFFFFFFu, bytes, length) ^ 0xFFFFFFFFu;
}

static uint32_t calculate_expected_stream_crc(void)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (unsigned frame = 0; frame < FRAME_COUNT; ++frame) {
        const size_t length = frame_length(frame);
        fill_fixture_frame(frame_buffer, frame, length);
        crc = crc32_update(crc, frame_buffer, length);
    }
    return crc ^ 0xFFFFFFFFu;
}

static int compare_u32(const void *left, const void *right)
{
    const uint32_t a = *(const uint32_t *)left;
    const uint32_t b = *(const uint32_t *)right;
    return (a > b) - (a < b);
}

static latency_summary_t summarize_cycles(const uint32_t *values, uint32_t count)
{
    latency_summary_t summary = {.count = count};
    if (count == 0u) return summary;
    static uint32_t ordered[FRAME_COUNT];
    if (count > FRAME_COUNT) return summary;
    memcpy(ordered, values, count * sizeof(uint32_t));
    qsort(ordered, count, sizeof(uint32_t), compare_u32);
    summary.median_cycles = ordered[(count - 1u) / 2u];
    const uint32_t p95_index = ((95u * count + 99u) / 100u) - 1u;
    summary.p95_cycles = ordered[p95_index];
    summary.max_cycles = ordered[count - 1u];
    return summary;
}

static bool IRAM_ATTR copy_done_callback(async_memcpy_handle_t handle,
                                        async_memcpy_event_t *event, void *arg)
{
    (void)handle;
    (void)event;
    transfer_context_t *context = (transfer_context_t *)arg;
    context->completion_ccount = esp_cpu_get_cycle_count();
    context->completion_us = esp_timer_get_time();
    BaseType_t higher_priority_task_woken = pdFALSE;
    xSemaphoreGiveFromISR(copy_done_semaphore, &higher_priority_task_woken);
    return higher_priority_task_woken == pdTRUE;
}

static bool do_dma_copy(void *destination, const void *source, size_t length,
                        uint32_t *latency_slot, path_metrics_t *metrics)
{
    while (xSemaphoreTake(copy_done_semaphore, 0) == pdTRUE) {}
    transfer_context_t context = {0};
    const uint32_t start_cycles = esp_cpu_get_cycle_count();
    const esp_err_t result = esp_async_memcpy(async_copy_driver, destination,
                                               (void *)source, length,
                                               copy_done_callback, &context);
    const uint32_t returned_cycles = esp_cpu_get_cycle_count();
    const int64_t returned_us = esp_timer_get_time();
    if (result != ESP_OK) {
        printf("COPYBENCH {\"type\":\"error\",\"where\":\"esp_async_memcpy\","
               "\"error\":%d,\"length\":%u,\"radio_initialized\":false}\n",
               (int)result, (unsigned)length);
        return false;
    }
    const int64_t wait_start_us = esp_timer_get_time();
    if (xSemaphoreTake(copy_done_semaphore, pdMS_TO_TICKS(DMA_WAIT_MS)) != pdTRUE) {
        printf("COPYBENCH {\"type\":\"error\",\"where\":\"dma_completion_timeout\","
               "\"length\":%u,\"timeout_ms\":%u,\"radio_initialized\":false}\n",
               (unsigned)length, DMA_WAIT_MS);
        fflush(stdout);
        // Do not return while the ISR may still reference this call's stack context.
        esp_restart();
    }
    const uint32_t completion_cycles = context.completion_ccount;
    const int64_t completion_us = context.completion_us;
    const uint32_t total_latency = completion_cycles - start_cycles;
    const int32_t after_return = (int32_t)(completion_cycles - returned_cycles);
    metrics->dma_submission_cycles += returned_cycles - start_cycles;
    metrics->dma_callback_latency_cycles += total_latency;
    if (after_return > 0) {
        metrics->dma_completion_after_return_cycles += (uint32_t)after_return;
        if (completion_us > returned_us) {
            metrics->dma_completion_after_return_us += (uint64_t)(completion_us - returned_us);
        }
    }
    const int64_t wait_return_us = esp_timer_get_time();
    if (wait_return_us > wait_start_us) metrics->dma_task_wait_us += (uint64_t)(wait_return_us - wait_start_us);
    if (latency_slot != NULL) *latency_slot = total_latency;
    metrics->dma_copy_count++;
    return true;
}

static void initialize_destination(void)
{
    memset(destination_allocation, GUARD_HEAD_BYTE, GUARD_BYTES);
    memset(destination_data, DESTINATION_FILL_BYTE, DATA_BYTES);
    memset(destination_data + DATA_BYTES, GUARD_TAIL_BYTE, GUARD_BYTES);
}

static bool check_guards(bool *leading_ok, bool *trailing_ok)
{
    *leading_ok = true;
    *trailing_ok = true;
    for (size_t i = 0; i < GUARD_BYTES; ++i) {
        if (destination_allocation[i] != GUARD_HEAD_BYTE) *leading_ok = false;
        if (destination_data[DATA_BYTES + i] != GUARD_TAIL_BYTE) *trailing_ok = false;
    }
    return *leading_ok && *trailing_ok;
}

static void verify_destination(path_metrics_t *metrics)
{
    bool leading_ok = false;
    bool trailing_ok = false;
    (void)check_guards(&leading_ok, &trailing_ok);
    metrics->leading_guard_ok = leading_ok;
    metrics->trailing_guard_ok = trailing_ok;
    uint32_t actual_crc = 0xFFFFFFFFu;
    size_t offset = 0;
    for (unsigned frame = 0; frame < FRAME_COUNT; ++frame) {
        const size_t length = frame_length(frame);
        fill_fixture_frame(frame_buffer, frame, length);
        const uint8_t *observed = destination_data + offset;
        actual_crc = crc32_update(actual_crc, observed, length);
        if (crc32_bytes(frame_buffer, length) != crc32_bytes(observed, length)) {
            metrics->frame_crc_mismatches++;
        }
        for (size_t i = 0; i < length; ++i) {
            if (observed[i] != frame_buffer[i]) metrics->content_mismatches++;
        }
        offset += length;
    }
    metrics->actual_crc32 = actual_crc ^ 0xFFFFFFFFu;
}

static void fill_source_frame_timed(path_metrics_t *metrics, unsigned frame, size_t length)
{
    const int64_t start = esp_timer_get_time();
    fill_fixture_frame(frame_buffer, frame, length);
    const int64_t end = esp_timer_get_time();
    if (end > start) metrics->fixture_generation_us += (uint64_t)(end - start);
}

static bool run_cpu_path(path_metrics_t *metrics)
{
    size_t offset = 0;
    const int64_t path_start = esp_timer_get_time();
    for (unsigned frame = 0; frame < FRAME_COUNT; ++frame) {
        const size_t length = frame_length(frame);
        fill_source_frame_timed(metrics, frame, length);
        const uint32_t start = esp_cpu_get_cycle_count();
        memcpy(destination_data + offset, frame_buffer, length);
        metrics->frame_latency[frame] = esp_cpu_get_cycle_count() - start;
        metrics->cpu_copy_cycles += metrics->frame_latency[frame];
        metrics->cpu_copy_count++;
        offset += length;
    }
    metrics->elapsed_us = esp_timer_get_time() - path_start;
    return offset == DATA_BYTES;
}

static bool install_dma_driver(path_metrics_t *metrics, uint32_t burst_bytes)
{
    async_memcpy_config_t config = {
        .backlog = 1,
        .dma_burst_size = burst_bytes,
        .flags = 0,
    };
    async_copy_driver = NULL;
    const int64_t start = esp_timer_get_time();
    const esp_err_t result = esp_async_memcpy_install_gdma_ahb(&config, &async_copy_driver);
    const int64_t end = esp_timer_get_time();
    metrics->driver_install_us = end > start ? (uint64_t)(end - start) : 0u;
    return result == ESP_OK && async_copy_driver != NULL;
}

static bool uninstall_dma_driver(path_metrics_t *metrics)
{
    if (async_copy_driver == NULL) return true;
    const int64_t start = esp_timer_get_time();
    const esp_err_t result = esp_async_memcpy_uninstall(async_copy_driver);
    const int64_t end = esp_timer_get_time();
    metrics->driver_uninstall_us = end > start ? (uint64_t)(end - start) : 0u;
    async_copy_driver = NULL;
    return result == ESP_OK;
}

static bool run_gdma_per_frame_path(path_metrics_t *metrics)
{
    if (!install_dma_driver(metrics, 0u)) return false;
    metrics->internal_free_after_install = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    metrics->internal_largest_after_install = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    size_t offset = 0;
    const int64_t path_start = esp_timer_get_time();
    bool ok = true;
    for (unsigned frame = 0; frame < FRAME_COUNT; ++frame) {
        const size_t length = frame_length(frame);
        fill_source_frame_timed(metrics, frame, length);
        if (!do_dma_copy(destination_data + offset, frame_buffer, length,
                         &metrics->frame_latency[frame], metrics)) {
            ok = false;
            break;
        }
        offset += length;
    }
    metrics->elapsed_us = esp_timer_get_time() - path_start;
    metrics->dma_burst_bytes = 0u;
    if (offset != DATA_BYTES) ok = false;
    if (!uninstall_dma_driver(metrics)) ok = false;
    metrics->internal_free_after_uninstall = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    return ok;
}

static bool run_gdma_batched_path(path_metrics_t *metrics)
{
    if (!install_dma_driver(metrics, 32u)) return false;
    metrics->internal_free_after_install = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    metrics->internal_largest_after_install = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    const int64_t path_start = esp_timer_get_time();
    bool ok = true;
    size_t destination_offset = 0;
    unsigned group_index = 0;
    for (unsigned first_frame = 0; first_frame < BATCH_FULL_FRAME_COUNT; first_frame += GROUP_FRAMES) {
        uint32_t group_stage_cycles = 0u;
        for (unsigned in_group = 0; in_group < GROUP_FRAMES; ++in_group) {
            const unsigned frame = first_frame + in_group;
            fill_source_frame_timed(metrics, frame, FRAME_BYTES);
            const uint32_t stage_start = esp_cpu_get_cycle_count();
            memcpy(stage_buffer + (size_t)in_group * FRAME_BYTES, frame_buffer, FRAME_BYTES);
            const uint32_t stage_delta = esp_cpu_get_cycle_count() - stage_start;
            metrics->stage_copy_cycles += stage_delta;
            group_stage_cycles += stage_delta;
            metrics->stage_copy_count++;
            metrics->stage_bytes += FRAME_BYTES;
        }
        metrics->stage_group_latency[group_index] = group_stage_cycles;
        if (!do_dma_copy(destination_data + destination_offset, stage_buffer, GROUP_BYTES,
                         &metrics->batch_dma_latency[group_index], metrics)) {
            ok = false;
            break;
        }
        destination_offset += GROUP_BYTES;
        group_index++;
    }

    if (ok && group_index == GROUP_COUNT) {
        size_t tail_offset = 0;
        for (unsigned frame = BATCH_FULL_FRAME_COUNT; frame < FRAME_COUNT; ++frame) {
            const size_t length = frame_length(frame);
            fill_source_frame_timed(metrics, frame, length);
            const uint32_t stage_start = esp_cpu_get_cycle_count();
            memcpy(tail_buffer + tail_offset, frame_buffer, length);
            const uint32_t stage_cycles = esp_cpu_get_cycle_count() - stage_start;
            const unsigned tail_index = frame - BATCH_FULL_FRAME_COUNT;
            metrics->tail_stage_latency[tail_index] = stage_cycles;
            metrics->tail_stage_cycles += stage_cycles;
            metrics->tail_stage_copy_count++;
            metrics->tail_stage_bytes += (uint32_t)length;
            tail_offset += length;
        }
        if (tail_offset != TAIL_BYTES) {
            ok = false;
        } else {
            const uint32_t start = esp_cpu_get_cycle_count();
            memcpy(destination_data + destination_offset, tail_buffer, TAIL_BYTES);
            metrics->tail_latency[0] = esp_cpu_get_cycle_count() - start;
            metrics->cpu_copy_cycles += metrics->tail_latency[0];
            metrics->cpu_copy_count++;
            destination_offset += TAIL_BYTES;
        }
    }
    metrics->elapsed_us = esp_timer_get_time() - path_start;
    metrics->dma_burst_bytes = 32u;
    if (destination_offset != DATA_BYTES || group_index != GROUP_COUNT) ok = false;
    if (!uninstall_dma_driver(metrics)) ok = false;
    metrics->internal_free_after_uninstall = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    return ok;
}

static bool run_path(path_metrics_t *metrics)
{
    initialize_destination();
    metrics->internal_free_before = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    metrics->internal_largest_before = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    metrics->psram_free_before = heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    metrics->psram_largest_before = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    metrics->internal_free_after_install = metrics->internal_free_before;
    metrics->internal_largest_after_install = metrics->internal_largest_before;
    metrics->internal_free_after_uninstall = metrics->internal_free_before;

    bool ok = false;
    if (metrics->path == PATH_CPU) {
        ok = run_cpu_path(metrics);
    } else if (metrics->path == PATH_GDMA_FRAME) {
        ok = run_gdma_per_frame_path(metrics);
    } else if (metrics->path == PATH_GDMA_BATCH) {
        ok = run_gdma_batched_path(metrics);
    }
    verify_destination(metrics);
    metrics->psram_free_after = heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    metrics->psram_largest_after = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    metrics->expected_crc32 = expected_stream_crc32;
    if (metrics->actual_crc32 != metrics->expected_crc32 || metrics->content_mismatches != 0u ||
        metrics->frame_crc_mismatches != 0u || !metrics->leading_guard_ok ||
        !metrics->trailing_guard_ok) {
        ok = false;
    }
    if ((metrics->path == PATH_CPU && metrics->cpu_copy_count != FRAME_COUNT) ||
        (metrics->path == PATH_GDMA_FRAME && metrics->dma_copy_count != FRAME_COUNT) ||
        (metrics->path == PATH_GDMA_BATCH && (metrics->dma_copy_count != GROUP_COUNT ||
            metrics->stage_copy_count != BATCH_FULL_FRAME_COUNT || metrics->stage_bytes != BATCH_FULL_FRAME_COUNT * FRAME_BYTES ||
            metrics->cpu_copy_count != 1u))) {
        ok = false;
    }
    metrics->callbacks_ok = (metrics->path == PATH_CPU) ||
        (metrics->dma_copy_count == (metrics->path == PATH_GDMA_FRAME ? FRAME_COUNT : GROUP_COUNT));
    return ok;
}

static void print_latency_summary(const char *name, latency_summary_t summary)
{
    printf("\"%s\":{\"count\":%" PRIu32 ",\"median_cycles\":%" PRIu32
           ",\"p95_cycles\":%" PRIu32 ",\"max_cycles\":%" PRIu32 "}",
           name, summary.count, summary.median_cycles, summary.p95_cycles, summary.max_cycles);
}

static void print_order(path_id_t order[PATH_COUNT])
{
    printf("[\"%s\",\"%s\",\"%s\"]", path_name(order[0]), path_name(order[1]), path_name(order[2]));
}

static void print_path_result(path_metrics_t *metrics, bool path_ok)
{
    if (metrics->path == PATH_CPU || metrics->path == PATH_GDMA_FRAME) {
        metrics->frame_summary = summarize_cycles(metrics->frame_latency, FRAME_COUNT);
    }
    if (metrics->path == PATH_GDMA_BATCH) {
        metrics->batch_dma_summary = summarize_cycles(metrics->batch_dma_latency, GROUP_COUNT);
        metrics->stage_summary = summarize_cycles(metrics->stage_group_latency, GROUP_COUNT);
        metrics->tail_stage_summary = summarize_cycles(metrics->tail_stage_latency, TAIL_FRAME_COUNT);
        metrics->tail_summary = summarize_cycles(metrics->tail_latency, 1u);
    }
    printf("COPYBENCH {\"type\":\"path_result\",\"profile\":\"%s\","
           "\"trial\":%u,\"path_order\":", PROFILE, metrics->trial);
    print_order(metrics->order);
    printf(",\"path_order_index\":%u,\"path\":\"%s\","
           "\"radio_initialized\":false,\"psram_initialized\":true,"
           "\"data_bytes\":%u,\"full_frames\":%u,\"final_frame_bytes\":%u,"
           "\"frame_count\":%u,\"cpu_mhz\":%" PRIu32 ",\"elapsed_us\":%" PRId64 ","
           "\"bytes_per_second\":%" PRIu64 ",\"fixture_generation_us\":%" PRIu64 ","
           "\"cpu_copy_count\":%" PRIu32 ",\"cpu_copy_cycles\":%" PRIu64 ","
           "\"stage_copy_count\":%" PRIu32 ",\"stage_bytes\":%" PRIu32 ",\"stage_copy_cycles\":%" PRIu64 ","
           "\"tail_stage_copy_count\":%" PRIu32 ",\"tail_stage_bytes\":%" PRIu32 ",\"tail_stage_cycles\":%" PRIu64 ","
           "\"dma_copy_count\":%" PRIu32 ",\"dma_burst_bytes\":%" PRIu32 ","
           "\"dma_submission_cycles\":%" PRIu64 ",\"dma_callback_latency_cycles\":%" PRIu64 ","
           "\"dma_completion_after_return_cycles\":%" PRIu64 ",\"dma_completion_after_return_us\":%" PRIu64 ","
           "\"dma_task_wait_us\":%" PRIu64 ","
           "\"driver_install_us\":%" PRIu64 ",\"driver_uninstall_us\":%" PRIu64 ","
           "\"internal_free_before\":%zu,\"internal_largest_before\":%zu,"
           "\"internal_free_after_install\":%zu,\"internal_largest_after_install\":%zu,"
           "\"internal_free_after_uninstall\":%zu,\"psram_free_before\":%zu,"
           "\"psram_largest_before\":%zu,\"psram_free_after\":%zu,\"psram_largest_after\":%zu,"
           "\"content_mismatches\":%" PRIu32 ",\"frame_crc_mismatches\":%" PRIu32 ","
           "\"expected_crc32\":\"%08" PRIX32 "\",\"actual_crc32\":\"%08" PRIX32 "\","
           "\"crc_match\":%s,\"leading_guard_ok\":%s,\"trailing_guard_ok\":%s,"
           "\"callbacks_ok\":%s,\"result\":\"%s\",\"latency_cycles\":{",
           metrics->order_index, path_name(metrics->path), (unsigned)DATA_BYTES,
           FULL_FRAME_COUNT, FINAL_FRAME_BYTES, FRAME_COUNT, cpu_frequency_hz / 1000000u,
           metrics->elapsed_us,
           metrics->elapsed_us > 0 ? ((uint64_t)DATA_BYTES * 1000000ull) / (uint64_t)metrics->elapsed_us : 0u,
           metrics->fixture_generation_us, metrics->cpu_copy_count, metrics->cpu_copy_cycles,
           metrics->stage_copy_count, metrics->stage_bytes, metrics->stage_copy_cycles,
           metrics->tail_stage_copy_count, metrics->tail_stage_bytes, metrics->tail_stage_cycles,
           metrics->dma_copy_count, metrics->dma_burst_bytes, metrics->dma_submission_cycles,
           metrics->dma_callback_latency_cycles, metrics->dma_completion_after_return_cycles,
           metrics->dma_completion_after_return_us, metrics->dma_task_wait_us,
           metrics->driver_install_us, metrics->driver_uninstall_us,
           metrics->internal_free_before, metrics->internal_largest_before,
           metrics->internal_free_after_install, metrics->internal_largest_after_install,
           metrics->internal_free_after_uninstall, metrics->psram_free_before,
           metrics->psram_largest_before, metrics->psram_free_after, metrics->psram_largest_after,
           metrics->content_mismatches, metrics->frame_crc_mismatches,
           metrics->expected_crc32, metrics->actual_crc32,
           metrics->actual_crc32 == metrics->expected_crc32 ? "true" : "false",
           metrics->leading_guard_ok ? "true" : "false",
           metrics->trailing_guard_ok ? "true" : "false",
           metrics->callbacks_ok ? "true" : "false", path_ok ? "PASS" : "FAIL");
    print_latency_summary("frame_copy", metrics->frame_summary);
    printf(",");
    print_latency_summary("batch_dma", metrics->batch_dma_summary);
    printf(",");
    print_latency_summary("stage_group", metrics->stage_summary);
    printf(",");
    print_latency_summary("tail_stage", metrics->tail_stage_summary);
    printf(",");
    print_latency_summary("tail_cpu", metrics->tail_summary);
    puts("}}");
    fflush(stdout);
}

static bool run_campaign(void)
{
    if (!esp_psram_is_initialized() || esp_psram_get_size() < (2u * 1024u * 1024u)) {
        puts("COPYBENCH {\"type\":\"error\",\"where\":\"psram_admission\",\"radio_initialized\":false}");
        return false;
    }
    if (!esp_ptr_internal(frame_buffer) || !esp_ptr_internal(stage_buffer) ||
        !esp_ptr_internal(tail_buffer) || (((uintptr_t)stage_buffer & 31u) != 0u) ||
        (((uintptr_t)frame_buffer & 31u) != 0u) || (((uintptr_t)tail_buffer & 31u) != 0u)) {
        puts("COPYBENCH {\"type\":\"error\",\"where\":\"internal_alignment_admission\",\"radio_initialized\":false}");
        return false;
    }

    const size_t destination_bytes = DATA_BYTES + (2u * GUARD_BYTES);
    const size_t allocation_rounded = (destination_bytes + 63u) & ~(size_t)63u;
    destination_allocation = heap_caps_aligned_alloc(64u, allocation_rounded,
        MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (destination_allocation == NULL || !esp_ptr_external_ram(destination_allocation)) {
        puts("COPYBENCH {\"type\":\"error\",\"where\":\"psram_allocation\",\"radio_initialized\":false}");
        return false;
    }
    destination_data = destination_allocation + GUARD_BYTES;
    if ((((uintptr_t)destination_data & 31u) != 0u) ||
        heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT) < (256u * 1024u)) {
        free(destination_allocation);
        destination_allocation = NULL;
        destination_data = NULL;
        puts("COPYBENCH {\"type\":\"error\",\"where\":\"psram_placement_or_margin\",\"radio_initialized\":false}");
        return false;
    }

    if (copy_done_semaphore == NULL) copy_done_semaphore = xSemaphoreCreateBinary();
    if (copy_done_semaphore == NULL) {
        free(destination_allocation);
        destination_allocation = NULL;
        destination_data = NULL;
        puts("COPYBENCH {\"type\":\"error\",\"where\":\"completion_semaphore\",\"radio_initialized\":false}");
        return false;
    }

    initialize_crc32_table();
    expected_stream_crc32 = calculate_expected_stream_crc();
    cpu_frequency_hz = esp_clk_cpu_freq();
    printf("COPYBENCH {\"type\":\"campaign_start\",\"profile\":\"%s\","
           "\"radio_initialized\":false,\"psram_initialized\":true,\"psram_bytes\":%u,"
           "\"cpu_frequency_hz\":%" PRIu32 ",\"data_bytes\":%u,\"full_frames\":%u,"
           "\"final_frame_bytes\":%u,\"frame_count\":%u,\"group_frames\":%u,"
           "\"group_bytes\":%u,\"group_count\":%u,\"tail_bytes\":%u,"
           "\"expected_crc32\":\"%08" PRIX32 "\",\"path_order_trials\":12,"
           "\"destination_mod32\":%u,\"stage_mod32\":%u}\n",
           PROFILE, (unsigned)esp_psram_get_size(), (uint32_t)cpu_frequency_hz, (unsigned)DATA_BYTES,
           FULL_FRAME_COUNT, FINAL_FRAME_BYTES, FRAME_COUNT, GROUP_FRAMES,
           GROUP_BYTES, GROUP_COUNT, TAIL_BYTES, expected_stream_crc32,
           (unsigned)((uintptr_t)destination_data & 31u), (unsigned)((uintptr_t)stage_buffer & 31u));
    fflush(stdout);

    bool all_ok = true;
    uint32_t completed_path_rows = 0;
    for (unsigned trial = 0; trial < TRIAL_COUNT; ++trial) {
        for (unsigned position = 0; position < PATH_COUNT; ++position) {
            path_metrics_t *metrics = &active_path_metrics;
            memset(metrics, 0, sizeof(*metrics));
            metrics->path = path_orders[trial][position];
            metrics->trial = trial + 1u;
            metrics->order_index = position;
            memcpy(metrics->order, path_orders[trial], sizeof(metrics->order));
            bool path_ok = run_path(metrics);
            if (metrics->elapsed_us <= 0) path_ok = false;
            print_path_result(metrics, path_ok);
            completed_path_rows++;
            if (!path_ok) all_ok = false;
        }
    }

    printf("COPYBENCH {\"type\":\"campaign_complete\",\"profile\":\"%s\","
           "\"radio_initialized\":false,\"trial_count\":%u,\"path_result_count\":%" PRIu32 ","
           "\"expected_crc32\":\"%08" PRIX32 "\",\"result\":\"%s\"}\n",
           PROFILE, TRIAL_COUNT, (uint32_t)completed_path_rows, expected_stream_crc32,
           all_ok && completed_path_rows == TRIAL_COUNT * PATH_COUNT ? "PASS" : "FAIL");
    fflush(stdout);

    vSemaphoreDelete(copy_done_semaphore);
    copy_done_semaphore = NULL;
    free(destination_allocation);
    destination_allocation = NULL;
    destination_data = NULL;
    return all_ok;
}

void app_main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    puts("SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx=not-applicable tx=not-present");
    printf("COPYBENCH {\"type\":\"ready\",\"profile\":\"%s\",\"radio_initialized\":false,"
           "\"psram_initialized\":%s,\"psram_bytes\":%u,\"cpu_frequency_hz\":%u,"
           "\"command\":\"RUN\"}\n",
           PROFILE, esp_psram_is_initialized() ? "true" : "false",
           esp_psram_is_initialized() ? (unsigned)esp_psram_get_size() : 0u,
           esp_clk_cpu_freq());
    puts("COPYBENCH waiting for explicit RUN; no benchmark starts at boot");
    char line[32];
    while (true) {
        if (fgets(line, sizeof(line), stdin) == NULL) {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (strncmp(line, "RUN", 3u) == 0) {
            const bool result = run_campaign();
            puts(result ? "COPYBENCH idle result=PASS" : "COPYBENCH idle result=FAIL");
        } else if (strncmp(line, "INFO?", 5u) == 0) {
            printf("COPYBENCH {\"type\":\"ready\",\"profile\":\"%s\","
                   "\"radio_initialized\":false,\"psram_initialized\":%s,"
                   "\"psram_bytes\":%u,\"cpu_frequency_hz\":%u,\"command\":\"RUN\"}\n",
                   PROFILE, esp_psram_is_initialized() ? "true" : "false",
                   esp_psram_is_initialized() ? (unsigned)esp_psram_get_size() : 0u,
                   esp_clk_cpu_freq());
        } else {
            puts("COPYBENCH command_error expected=RUN_or_INFO");
        }
    }
}
