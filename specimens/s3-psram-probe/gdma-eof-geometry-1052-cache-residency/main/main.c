/*
 * Radio-off ESP32-S3 GDMA cache-residency discriminator.
 *
 * One internal-SRAM source feeds a 1,052-byte terminal-EOF RX chain. Shared
 * PSRAM RX stays at cut 33/1019, destination offset 64, and TX extension 5.
 * Warm arms read the two cache lines spanning destination offsets 1052:1083
 * after the pre-DMA C2M+INVALIDATE, then capture that CPU view before the
 * post-DMA M2C invalidation and the full allocation after invalidation.
 * Descriptor lists remain in internal SRAM. No Wi-Fi/PHY or RF API is
 * initialized.
 */
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_cache.h"
#include "esp_cpu.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_memory_utils.h"
#include "esp_psram.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_private/esp_dma_utils.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_private/gdma.h"
#include "esp_private/gdma_link.h"
#include "hal/cache_hal.h"
#include "hal/cache_ll.h"
#include "hal/gdma_ll.h"
#include "soc/gdma_struct.h"

#define PROBE_PROFILE "s3-gdma-eof-geometry-1052-cache-residency-0.1.0"
#define MAX_RX_DESC_COUNT 3u
#define TRANSFER_BYTES 1052u
#define MAX_TX_EXTENSION_BYTES 31u
#define RUN_TIMEOUT_MS 500u
#define CACHE_SAFE_BYTES 4096u
#define CACHE_LINE_BYTES 64u
#define SHARED_GAP_BACKING_BYTES 1152u
#define CACHE_WINDOW_OFFSET_BYTES 1052u
#define CACHE_WINDOW_BYTES 31u
#define MAX_DESTINATION_PHASE_BYTES 48u
#define SENTINEL_BYTE 0xA5u
#define SOURCE_TAIL_TEST_BYTES 64u
#define SOURCE_TAIL_PATTERN_BASE 0xD0u

typedef struct {
    const char *id;
    unsigned count;
    size_t lengths[MAX_RX_DESC_COUNT];
    size_t shared_offset;
} geometry_t;

static const geometry_t geometries[] = {
    {"g1052", 1u, {1052u, 0u, 0u}, 0u},
    {"g33-1019", 2u, {33u, 1019u, 0u}, 0u},
    {"g33-1019-gap64", 2u, {33u, 1019u, 0u}, 64u},
};
#define GEOMETRY_COUNT (sizeof(geometries) / sizeof(geometries[0]))

typedef struct {
    volatile uint32_t rx_done_count;
    volatile uint32_t rx_eof_count;
    volatile uint32_t rx_error_count;
    volatile uint32_t tx_eof_count;
    volatile uint32_t tx_error_count;
    TaskHandle_t waiter;
} run_state_t;

typedef struct {
    uint32_t matching[MAX_RX_DESC_COUNT];
    uint32_t sentinel[MAX_RX_DESC_COUNT];
    uint32_t other[MAX_RX_DESC_COUNT];
} segment_accounting_t;

static DRAM_ATTR uint8_t source_data[CACHE_SAFE_BYTES] __attribute__((aligned(64)));
static uint8_t *active_source_data = source_data;
static DRAM_ATTR uint8_t sram_parts[MAX_RX_DESC_COUNT][CACHE_SAFE_BYTES]
    __attribute__((aligned(64)));
static DRAM_ATTR uint8_t sram_shared_gap[SHARED_GAP_BACKING_BYTES] __attribute__((aligned(64)));
static uint8_t *destination_parts[MAX_RX_DESC_COUNT];
static uint8_t *destination_allocation_bases[MAX_RX_DESC_COUNT];
static size_t destination_allocation_bytes[MAX_RX_DESC_COUNT];
static size_t destination_allocated_bytes[MAX_RX_DESC_COUNT];
static bool destination_part_is_psram[MAX_RX_DESC_COUNT];
static dma_buffer_split_array_t cache_split;
static uint8_t *cache_split_original;
static size_t cache_split_original_bytes;
static uint8_t *cache_split_stash;
static size_t cache_split_stash_bytes;
static uint8_t *shared_psram_candidate;
static size_t shared_psram_candidate_bytes;
static uint8_t *shared_gap_allocation;
static size_t shared_gap_allocation_bytes;
static size_t shared_gap_offset;
static size_t shared_gap_length;
static const geometry_t *active_geometry;
static unsigned active_burst_bytes = 32u;
static unsigned active_destination_phase_bytes;
static unsigned active_source_phase_bytes;
static size_t active_tx_descriptor_length_bytes = TRANSFER_BYTES;
static unsigned active_tx_extension_bytes;
static uint8_t active_prefill_byte = SENTINEL_BYTE;
static const char *active_operation = "DMA";
static bool active_cache_warm = false;
static bool destination_is_psram;
static uint8_t warm_cache_window_snapshot[CACHE_WINDOW_BYTES];

static uint8_t sample_byte(size_t index)
{
    return (uint8_t)(((index * 73u + (index >> 3) * 19u + 0x27u) ^ (index >> 5)) & 0x7Fu);
}

static uint8_t source_context_byte(size_t index)
{
    if (index >= TRANSFER_BYTES && index < TRANSFER_BYTES + SOURCE_TAIL_TEST_BYTES) {
        return (uint8_t)(SOURCE_TAIL_PATTERN_BASE + ((index - TRANSFER_BYTES) & 0x1Fu));
    }
    return (uint8_t)((index * 131u + (index >> 2) * 29u + 0x5Bu) & 0xFFu);
}

static void prepare_source_backing(void)
{
    for (size_t i = 0; i < sizeof(source_data); ++i) source_data[i] = source_context_byte(i);
    active_source_data = source_data + active_source_phase_bytes;
    for (size_t i = 0; i < TRANSFER_BYTES; ++i) active_source_data[i] = sample_byte(i);
}

static size_t round_up_64(size_t value)
{
    return (value + 63u) & ~(size_t)63u;
}

static bool is_shared_gap_geometry(void)
{
    return strstr(active_geometry->id, "-gap64") != NULL;
}

static esp_err_t ensure_shared_psram_candidate(void)
{
    const size_t required = round_up_64(TRANSFER_BYTES);
    if (shared_psram_candidate != NULL &&
        shared_psram_candidate_bytes == required &&
        esp_ptr_external_ram(shared_psram_candidate)) {
        return ESP_OK;
    }
    shared_psram_candidate = heap_caps_aligned_calloc(
        64u, 1u, required, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (shared_psram_candidate == NULL || !esp_ptr_external_ram(shared_psram_candidate)) {
        shared_psram_candidate = NULL;
        shared_psram_candidate_bytes = 0u;
        return ESP_ERR_NO_MEM;
    }
    shared_psram_candidate_bytes = required;
    return ESP_OK;
}

static uint32_t expected_owner_mask(void)
{
    return (1u << active_geometry->count) - 1u;
}

static void print_case_error(const char *where, esp_err_t error,
                             const char *memory_domain, uint32_t command_id)
{
    printf("DMPROBE {\"type\":\"error\",\"where\":\"%s\",\"error\":%d,"
           "\"error_name\":\"%s\",\"memory_domain\":\"%s\","
           "\"geometry_id\":\"%s\",\"command_id\":%" PRIu32 ","
           "\"tx_extension_bytes\":%u,"
           "\"burst_bytes\":%u,\"destination_phase_bytes\":%u,"
           "\"source_phase_bytes\":%u,"
           "\"radio_initialized\":false}\n",
           where, (int)error, esp_err_to_name(error), memory_domain,
           active_geometry->id, command_id, active_tx_extension_bytes, active_burst_bytes,
           active_destination_phase_bytes, active_source_phase_bytes);
}

static void print_case_complete(const char *memory_domain, uint32_t command_id)
{
    printf("DMPROBE {\"type\":\"complete\",\"memory_domain\":\"%s\","
           "\"geometry_id\":\"%s\",\"command_id\":%" PRIu32 ","
           "\"eof_mode\":\"terminal\",\"burst_bytes\":%u,"
           "\"destination_phase_bytes\":%u,\"source_phase_bytes\":%u,"
           "\"operation\":\"%s\",\"tx_descriptor_length_bytes\":%u,"
           "\"tx_extension_bytes\":%u,\"destination_prefill_byte\":%u}\n",
           memory_domain, active_geometry->id, command_id, active_burst_bytes,
           active_destination_phase_bytes, active_source_phase_bytes,
           active_operation,
           (unsigned)active_tx_descriptor_length_bytes, active_tx_extension_bytes, (unsigned)active_prefill_byte);
}

static void print_cleanup_stage(const char *stage, uint32_t command_id)
{
    printf("DMPROBE {\"type\":\"cleanup_stage\",\"stage\":\"%s\","
           "\"command_id\":%" PRIu32 ",\"geometry_id\":\"%s\"}\n",
           stage, command_id, active_geometry->id);
    fflush(stdout);
}

static IRAM_ATTR bool notify_waiter_from_isr(run_state_t *state)
{
    BaseType_t higher_priority_task_woken = pdFALSE;
    if (state->waiter != NULL) {
        vTaskNotifyGiveFromISR(state->waiter, &higher_priority_task_woken);
    }
    return higher_priority_task_woken == pdTRUE;
}

static IRAM_ATTR bool rx_done_callback(gdma_channel_handle_t channel,
                                      gdma_event_data_t *event, void *user_data)
{
    (void)channel;
    (void)event;
    run_state_t *state = (run_state_t *)user_data;
    state->rx_done_count++;
    return notify_waiter_from_isr(state);
}

static IRAM_ATTR bool rx_eof_callback(gdma_channel_handle_t channel,
                                      gdma_event_data_t *event, void *user_data)
{
    (void)channel;
    (void)event;
    run_state_t *state = (run_state_t *)user_data;
    state->rx_eof_count++;
    return notify_waiter_from_isr(state);
}

static IRAM_ATTR bool rx_error_callback(gdma_channel_handle_t channel,
                                        gdma_event_data_t *event, void *user_data)
{
    (void)channel;
    (void)event;
    run_state_t *state = (run_state_t *)user_data;
    state->rx_error_count++;
    return notify_waiter_from_isr(state);
}

static IRAM_ATTR bool tx_eof_callback(gdma_channel_handle_t channel,
                                      gdma_event_data_t *event, void *user_data)
{
    (void)channel;
    (void)event;
    run_state_t *state = (run_state_t *)user_data;
    state->tx_eof_count++;
    return notify_waiter_from_isr(state);
}

static IRAM_ATTR bool tx_error_callback(gdma_channel_handle_t channel,
                                        gdma_event_data_t *event, void *user_data)
{
    (void)channel;
    (void)event;
    run_state_t *state = (run_state_t *)user_data;
    state->tx_error_count++;
    return notify_waiter_from_isr(state);
}

static esp_err_t sync_memory(void *address, size_t bytes, bool external, bool before_dma)
{
    const size_t line_size = cache_hal_get_cache_line_size(
        external ? CACHE_LL_LEVEL_EXT_MEM : CACHE_LL_LEVEL_INT_MEM, CACHE_TYPE_DATA);
    if (line_size == 0u) return ESP_OK;
    const int flags = before_dma
        ? (ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_INVALIDATE)
        : ESP_CACHE_MSYNC_FLAG_DIR_M2C;
    return esp_cache_msync(address, bytes, flags);
}

static esp_err_t allocate_destination(bool use_psram)
{
    destination_is_psram = use_psram;
    memset(&cache_split, 0, sizeof(cache_split));
    cache_split_original = NULL;
    cache_split_original_bytes = 0u;
    cache_split_stash = NULL;
    cache_split_stash_bytes = 0u;
    memset(destination_parts, 0, sizeof(destination_parts));
    memset(destination_allocation_bases, 0, sizeof(destination_allocation_bases));
    memset(destination_allocation_bytes, 0, sizeof(destination_allocation_bytes));
    memset(destination_allocated_bytes, 0, sizeof(destination_allocated_bytes));
    memset(destination_part_is_psram, 0, sizeof(destination_part_is_psram));
    shared_gap_allocation = NULL;
    shared_gap_allocation_bytes = 0u;
    shared_gap_offset = 0u;
    shared_gap_length = 0u;

    if (strcmp(active_geometry->id, "idf-cache-split") == 0) {
        if (!use_psram) return ESP_ERR_INVALID_ARG;
        const size_t ext_line = cache_hal_get_cache_line_size(
            CACHE_LL_LEVEL_EXT_MEM, CACHE_TYPE_DATA);
        if (ext_line == 0u || (ext_line & (ext_line - 1u)) != 0u) return ESP_ERR_NOT_SUPPORTED;
        cache_split_original_bytes = round_up_64(TRANSFER_BYTES);
        cache_split_stash_bytes = 2u * ext_line;
        esp_err_t shared_error = ensure_shared_psram_candidate();
        if (shared_error != ESP_OK) return shared_error;
        cache_split_original = shared_psram_candidate;
        cache_split_stash = heap_caps_aligned_calloc(
            64u, 1u, cache_split_stash_bytes,
            MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
        if (cache_split_original == NULL || cache_split_stash == NULL ||
            !esp_ptr_external_ram(cache_split_original) || !esp_ptr_dma_capable(cache_split_stash)) {
            return ESP_ERR_NO_MEM;
        }
        uint8_t *offered_stash = cache_split_stash;
        esp_err_t split_error = esp_dma_split_rx_buffer_to_cache_aligned(
            cache_split_original, TRANSFER_BYTES, &cache_split, &offered_stash);
        if (split_error != ESP_OK) return split_error;
        if (offered_stash != cache_split_stash || cache_split.buf.head.length != 0u ||
            cache_split.buf.body.length != 1024u || cache_split.buf.tail.length != 28u ||
            cache_split.buf.body.aligned_buffer != cache_split_original ||
            cache_split.buf.tail.aligned_buffer != cache_split_stash) {
            return ESP_ERR_INVALID_SIZE;
        }
        destination_parts[0] = cache_split.buf.body.aligned_buffer;
        destination_parts[1] = cache_split.buf.tail.aligned_buffer;
        destination_allocation_bases[0] = cache_split_original;
        destination_allocation_bases[1] = cache_split_stash;
        destination_allocation_bytes[0] = cache_split_original_bytes;
        destination_allocation_bytes[1] = cache_split_stash_bytes;
        destination_allocated_bytes[0] = cache_split_original_bytes;
        destination_allocated_bytes[1] = cache_split_stash_bytes;
        destination_part_is_psram[0] = true;
        destination_part_is_psram[1] = false;
        return ESP_OK;
    }

    if (strcmp(active_geometry->id, "raw-psram-1024-28") == 0) {
        if (!use_psram) return ESP_ERR_INVALID_ARG;
        esp_err_t shared_error = ensure_shared_psram_candidate();
        if (shared_error != ESP_OK) return shared_error;
        destination_parts[0] = shared_psram_candidate;
        destination_parts[1] = shared_psram_candidate + 1024u;
        destination_allocation_bases[0] = shared_psram_candidate;
        destination_allocation_bases[1] = shared_psram_candidate + 1024u;
        destination_allocation_bytes[0] = 1024u;
        destination_allocation_bytes[1] = shared_psram_candidate_bytes - 1024u;
        destination_allocated_bytes[0] = destination_allocation_bytes[0];
        destination_allocated_bytes[1] = destination_allocation_bytes[1];
        destination_part_is_psram[0] = true;
        destination_part_is_psram[1] = true;
        return ESP_OK;
    }

    if (is_shared_gap_geometry()) {
        if (active_geometry->shared_offset != 64u ||
            active_geometry->lengths[0] >= active_geometry->shared_offset) {
            return ESP_ERR_INVALID_SIZE;
        }
        shared_gap_offset = active_geometry->shared_offset;
        shared_gap_length = shared_gap_offset - active_geometry->lengths[0];
        shared_gap_allocation_bytes = SHARED_GAP_BACKING_BYTES;
        if (use_psram) {
            shared_gap_allocation = heap_caps_aligned_calloc(
                64u, 1u, shared_gap_allocation_bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
            if (shared_gap_allocation == NULL || !esp_ptr_external_ram(shared_gap_allocation)) {
                shared_gap_allocation = NULL;
                shared_gap_allocation_bytes = 0u;
                return ESP_ERR_NO_MEM;
            }
        } else {
            shared_gap_allocation = sram_shared_gap;
            shared_gap_allocation_bytes = sizeof(sram_shared_gap);
        }
        destination_parts[0] = shared_gap_allocation;
        destination_parts[1] = shared_gap_allocation + shared_gap_offset;
        for (unsigned i = 0; i < 2u; ++i) {
            destination_allocation_bases[i] = shared_gap_allocation;
            destination_allocation_bytes[i] = shared_gap_allocation_bytes;
            destination_part_is_psram[i] = use_psram;
        }
        destination_allocated_bytes[0] = active_geometry->lengths[0];
        destination_allocated_bytes[1] = active_geometry->lengths[1];
        return ESP_OK;
    }

    for (unsigned i = 0; i < active_geometry->count; ++i) {
        if (!use_psram) {
            destination_allocation_bases[i] = sram_parts[i];
            destination_allocation_bytes[i] = CACHE_SAFE_BYTES;
            destination_parts[i] = destination_allocation_bases[i] + active_destination_phase_bytes;
            destination_allocated_bytes[i] = CACHE_SAFE_BYTES - active_destination_phase_bytes;
            destination_part_is_psram[i] = false;
            continue;
        }
        const size_t allocation_size = round_up_64(
            active_geometry->lengths[i] + active_destination_phase_bytes);
        destination_allocation_bases[i] = heap_caps_aligned_calloc(
            64u, 1u, allocation_size, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
        destination_allocation_bytes[i] = allocation_size;
        if (destination_allocation_bases[i] == NULL ||
            !esp_ptr_external_ram(destination_allocation_bases[i])) {
            return ESP_ERR_NO_MEM;
        }
        destination_parts[i] = destination_allocation_bases[i] + active_destination_phase_bytes;
        destination_allocated_bytes[i] = allocation_size - active_destination_phase_bytes;
        destination_part_is_psram[i] = true;
    }
    return ESP_OK;
}

static void free_destination(void)
{
    if (strcmp(active_geometry->id, "idf-cache-split") == 0) {
        free(cache_split_stash);
    } else if (strcmp(active_geometry->id, "raw-psram-1024-28") == 0) {
        /* This paired control reuses the persistent allocation used by the IDF helper arm. */
    } else if (is_shared_gap_geometry()) {
        if (destination_is_psram) free(shared_gap_allocation);
    } else if (destination_is_psram) {
        for (unsigned i = 0; i < active_geometry->count; ++i) {
            free(destination_allocation_bases[i]);
        }
    }
    memset(destination_parts, 0, sizeof(destination_parts));
    memset(destination_allocation_bases, 0, sizeof(destination_allocation_bases));
    memset(destination_allocation_bytes, 0, sizeof(destination_allocation_bytes));
    memset(destination_allocated_bytes, 0, sizeof(destination_allocated_bytes));
    memset(destination_part_is_psram, 0, sizeof(destination_part_is_psram));
    memset(&cache_split, 0, sizeof(cache_split));
    cache_split_original = NULL;
    cache_split_stash = NULL;
    shared_gap_allocation = NULL;
    shared_gap_allocation_bytes = 0u;
    shared_gap_offset = 0u;
    shared_gap_length = 0u;
}

static void account_destination(segment_accounting_t *total)
{
    size_t source_offset = 0;
    for (unsigned part = 0; part < active_geometry->count; ++part) {
        for (size_t byte = 0; byte < active_geometry->lengths[part]; ++byte) {
            const uint8_t observed = destination_parts[part][byte];
            if (observed == active_source_data[source_offset]) {
                total->matching[part]++;
            } else if (observed == active_prefill_byte) {
                total->sentinel[part]++;
            } else {
                total->other[part]++;
            }
            source_offset++;
        }
    }
}

static uint32_t rx_owner_cpu_mask(gdma_link_list_handle_t list)
{
    uint32_t mask = 0;
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        gdma_lli_owner_t owner = GDMA_LLI_OWNER_DMA;
        if (gdma_link_get_owner(list, (int)i, &owner) == ESP_OK && owner == GDMA_LLI_OWNER_CPU) {
            mask |= (1u << i);
        }
    }
    return mask;
}

static bool tx_owner_cpu(gdma_link_list_handle_t list)
{
    gdma_lli_owner_t owner = GDMA_LLI_OWNER_DMA;
    return gdma_link_get_owner(list, 0, &owner) == ESP_OK && owner == GDMA_LLI_OWNER_CPU;
}

static void print_lengths(const size_t *lengths)
{
    putchar('[');
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        if (i != 0u) putchar(',');
        printf("%u", (unsigned)lengths[i]);
    }
    putchar(']');
}

static void print_destination_addresses(void)
{
    putchar('[');
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        if (i != 0u) putchar(',');
        printf("\"0x%" PRIXPTR "\"", (uintptr_t)destination_parts[i]);
    }
    putchar(']');
}

static void print_destination_allocation_bases(void)
{
    putchar('[');
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        if (i != 0u) putchar(',');
        printf("\"0x%" PRIXPTR "\"", (uintptr_t)destination_allocation_bases[i]);
    }
    putchar(']');
}

static void print_destination_phases(void)
{
    putchar('[');
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        if (i != 0u) putchar(',');
        printf("%u", (unsigned)((uintptr_t)destination_parts[i] & (CACHE_LINE_BYTES - 1u)));
    }
    putchar(']');
}

static void print_destination_classes(void)
{
    putchar('[');
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        if (i != 0u) putchar(',');
        fputs(esp_ptr_external_ram(destination_parts[i]) ? "true" : "false", stdout);
    }
    putchar(']');
}

static void print_case_layout(const char *memory_domain, uint32_t command_id,
                              gdma_link_list_handle_t tx_list,
                              gdma_link_list_handle_t rx_list,
                              size_t tx_alignment, size_t rx_alignment,
                              int rx_channel_id)
{
    const uintptr_t tx_head = gdma_link_get_head_addr(tx_list);
    const uintptr_t rx_head = gdma_link_get_head_addr(rx_list);
    printf("DMPROBE {\"type\":\"case\",\"command_id\":%" PRIu32 ","
           "\"geometry_id\":\"%s\",\"memory_domain\":\"%s\","
           "\"eof_mode\":\"terminal\",\"source_backing_address\":\"0x%" PRIXPTR "\","
           "\"source_address\":\"0x%" PRIXPTR "\",\"source_phase_bytes\":%u,"
           "\"source_backing_bytes\":%u,\"source_internal\":%s,"
           "\"tx_descriptor_length_bytes\":%u,\"tx_extension_bytes\":%u,"
           "\"tx_descriptor_head\":\"0x%" PRIXPTR "\","
           "\"rx_descriptor_head\":\"0x%" PRIXPTR "\",\"descriptor_lists_internal\":%s,"
           "\"destination_addresses\":",
           command_id, active_geometry->id, memory_domain, (uintptr_t)source_data,
           (uintptr_t)active_source_data, active_source_phase_bytes,
           (unsigned)sizeof(source_data),
           esp_ptr_internal(active_source_data) ? "true" : "false",
           (unsigned)active_tx_descriptor_length_bytes, active_tx_extension_bytes, tx_head, rx_head,
           esp_ptr_internal((void *)tx_head) && esp_ptr_internal((void *)rx_head) ? "true" : "false");
    print_destination_addresses();
    fputs(",\"destination_allocation_bases\":", stdout);
    print_destination_allocation_bases();
    fputs(",\"destination_allocation_bytes\":", stdout);
    print_lengths(destination_allocation_bytes);
    fputs(",\"destination_allocated_bytes\":", stdout);
    print_lengths(destination_allocated_bytes);
    printf(",\"destination_phase_bytes\":%u,\"destination_phase_bytes_by_segment\":",
           active_destination_phase_bytes);
    print_destination_phases();
    printf(",\"shared_allocation_used\":%s,\"shared_allocation_base\":\"0x%" PRIXPTR "\","
           "\"shared_allocation_bytes\":%u,\"shared_second_segment_offset\":%u,"
           "\"shared_gap_bytes\":%u",
           is_shared_gap_geometry() ? "true" : "false",
           is_shared_gap_geometry() ? (uintptr_t)shared_gap_allocation : (uintptr_t)0u,
           is_shared_gap_geometry() ? (unsigned)shared_gap_allocation_bytes : 0u,
           is_shared_gap_geometry() ? (unsigned)shared_gap_offset : 0u,
           is_shared_gap_geometry() ? (unsigned)shared_gap_length : 0u);
    fputs(",\"destination_is_external_ram_by_descriptor\":", stdout);
    print_destination_classes();
    fputs(",\"source_backing_hex\":\"", stdout);
    for (size_t i = 0; i < sizeof(source_data); ++i) printf("%02X", source_data[i]);
    putchar('"');
    fputs(",\"rx_descriptor_lengths\":", stdout);
    print_lengths(active_geometry->lengths);
    printf(",\"eof_index\":%u,\"rx_channel_id\":%d,\"burst_bytes\":%u,"
           "\"tx_buffer_alignment\":%u,\"rx_buffer_alignment\":%u,"
           "\"source_phase_mod64\":%u,"
           "\"access_ext_mem\":%s,\"psram_bytes\":%u,"
           "\"cache_split_helper_used\":%s,\"external_cache_line_bytes\":%u,"
           "\"split_head_length\":%u,\"split_body_length\":%u,\"split_tail_length\":%u,"
           "\"split_original_address\":\"0x%" PRIXPTR "\","
           "\"split_stash_address\":\"0x%" PRIXPTR "\","
           "\"split_stash_bytes\":%u,"
           "\"cache_warm_read\":%s,\"radio_initialized\":false}\n",
           active_geometry->count - 1u, rx_channel_id, active_burst_bytes,
           (unsigned)tx_alignment, (unsigned)rx_alignment,
           (unsigned)((uintptr_t)active_source_data & (CACHE_LINE_BYTES - 1u)),
           destination_is_psram ? "true" : "false",
           esp_psram_is_initialized() ? (unsigned)esp_psram_get_size() : 0u,
           strcmp(active_geometry->id, "idf-cache-split") == 0 ? "true" : "false",
           (unsigned)cache_hal_get_cache_line_size(CACHE_LL_LEVEL_EXT_MEM, CACHE_TYPE_DATA),
           (unsigned)cache_split.buf.head.length, (unsigned)cache_split.buf.body.length,
           (unsigned)cache_split.buf.tail.length, (uintptr_t)cache_split_original,
           (uintptr_t)cache_split_stash, (unsigned)cache_split_stash_bytes,
           active_cache_warm ? "true" : "false");
}

static bool prepare_buffers_for_dma(void)
{
    if (sync_memory(source_data, CACHE_SAFE_BYTES, false, true) != ESP_OK) return false;
    if (is_shared_gap_geometry()) {
        memset(shared_gap_allocation, active_prefill_byte, shared_gap_allocation_bytes);
        return sync_memory(shared_gap_allocation, shared_gap_allocation_bytes,
                           destination_is_psram, true) == ESP_OK;
    }
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        memset(destination_allocation_bases[i], active_prefill_byte, destination_allocation_bytes[i]);
        if (sync_memory(destination_allocation_bases[i], destination_allocation_bytes[i],
                        destination_part_is_psram[i], true) != ESP_OK) return false;
    }
    return true;
}

static bool make_buffers_cpu_visible(void)
{
    if (is_shared_gap_geometry()) {
        return sync_memory(shared_gap_allocation, shared_gap_allocation_bytes,
                           destination_is_psram, false) == ESP_OK;
    }
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        if (sync_memory(destination_allocation_bases[i], destination_allocation_bytes[i],
                        destination_part_is_psram[i], false) != ESP_OK) return false;
    }
    return true;
}

static void print_u32_segments(const uint32_t *values)
{
    putchar('[');
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        if (i != 0u) putchar(',');
        printf("%" PRIu32, values[i]);
    }
    putchar(']');
}

static void print_raw_segments(const char *memory_domain, uint32_t command_id)
{
    for (unsigned segment = 0; segment < active_geometry->count; ++segment) {
        printf("DMPROBE {\"type\":\"data\",\"command_id\":%" PRIu32 ","
               "\"geometry_id\":\"%s\",\"memory_domain\":\"%s\","
               "\"segment_index\":%u,"
               "\"segment_length\":%u,\"burst_bytes\":%u,\"tx_extension_bytes\":%u,"
               "\"destination_phase_bytes\":%u,\"source_phase_bytes\":%u,"
               "\"data_hex\":\"",
               command_id, active_geometry->id, memory_domain, segment,
               (unsigned)active_geometry->lengths[segment], active_burst_bytes,
               active_tx_extension_bytes,
               (unsigned)((uintptr_t)destination_parts[segment] & (CACHE_LINE_BYTES - 1u)),
               active_source_phase_bytes);
        for (size_t byte = 0; byte < active_geometry->lengths[segment]; ++byte) {
            printf("%02X", destination_parts[segment][byte]);
        }
        puts("\"}");
    }
}

static void print_shared_gap(const char *memory_domain, uint32_t command_id)
{
    if (!is_shared_gap_geometry()) return;
    printf("DMPROBE {\"type\":\"gap\",\"command_id\":%" PRIu32 ","
           "\"geometry_id\":\"%s\",\"memory_domain\":\"%s\","
           "\"operation\":\"%s\",\"burst_bytes\":%u,\"tx_extension_bytes\":%u,\"destination_phase_bytes\":%u,"
           "\"source_phase_bytes\":%u,\"bytes\":%u,\"data_hex\":\"",
           command_id, active_geometry->id, memory_domain, active_operation, active_burst_bytes, active_tx_extension_bytes,
           active_destination_phase_bytes, active_source_phase_bytes,
           (unsigned)shared_gap_length);
    for (size_t i = 0; i < shared_gap_length; ++i) {
        printf("%02X", shared_gap_allocation[active_geometry->lengths[0] + i]);
    }
    puts("\"}");
}

static void print_shared_allocation(const char *memory_domain, uint32_t command_id)
{
    if (!is_shared_gap_geometry()) return;
    printf("DMPROBE {\"type\":\"allocation\",\"command_id\":%" PRIu32 ","
           "\"geometry_id\":\"%s\",\"memory_domain\":\"%s\","
           "\"operation\":\"%s\",\"bytes\":%u,\"tx_extension_bytes\":%u,"
           "\"destination_prefill_byte\":%u,\"data_hex\":\"",
           command_id, active_geometry->id, memory_domain, active_operation,
           (unsigned)shared_gap_allocation_bytes, active_tx_extension_bytes, (unsigned)active_prefill_byte);
    for (size_t i = 0; i < shared_gap_allocation_bytes; ++i) {
        printf("%02X", shared_gap_allocation[i]);
    }
    puts("\"}");
}

static void read_cache_window(uint8_t output[CACHE_WINDOW_BYTES])
{
    if (!is_shared_gap_geometry() || shared_gap_allocation == NULL) return;
    volatile const uint8_t *window =
        (volatile const uint8_t *)(shared_gap_allocation + CACHE_WINDOW_OFFSET_BYTES);
    for (size_t i = 0; i < CACHE_WINDOW_BYTES; ++i) output[i] = window[i];
}

static void print_cache_window(const char *record_type, uint32_t command_id,
                               const uint8_t data[CACHE_WINDOW_BYTES])
{
    if (!is_shared_gap_geometry() || shared_gap_allocation == NULL) return;
    printf("DMPROBE {\"type\":\"%s\",\"command_id\":%" PRIu32 ","
           "\"geometry_id\":\"%s\",\"memory_domain\":\"psram\","
           "\"operation\":\"%s\",\"cache_warm_read\":%s,"
           "\"cache_line_bytes\":%u,\"offset_bytes\":%u,\"bytes\":%u,\"data_hex\":\"",
           record_type, command_id, active_geometry->id, active_operation,
           active_cache_warm ? "true" : "false",
           (unsigned)cache_hal_get_cache_line_size(CACHE_LL_LEVEL_EXT_MEM, CACHE_TYPE_DATA),
           CACHE_WINDOW_OFFSET_BYTES, CACHE_WINDOW_BYTES);
    for (size_t i = 0; i < CACHE_WINDOW_BYTES; ++i) printf("%02X", data[i]);
    puts("\"}");
}

static void print_control_complete(uint32_t command_id, const char *status,
                                   const char *detail)
{
    printf("DMPROBE {\"type\":\"control_complete\",\"command_id\":%" PRIu32 ","
           "\"operation\":\"%s\",\"geometry_id\":\"%s\","
           "\"tx_extension_bytes\":%u,\"tx_descriptor_length_bytes\":%u,"
           "\"destination_prefill_byte\":%u,\"status\":\"%s\","
           "\"detail\":\"%s\",\"radio_initialized\":false}\n",
           command_id, active_operation, active_geometry->id, active_tx_extension_bytes,
           (unsigned)active_tx_descriptor_length_bytes, (unsigned)active_prefill_byte,
           status, detail);
}

static void run_prefill_control(const char *operation, uint8_t prefill_byte,
                                uint32_t command_id)
{
    const char *memory_domain = "internal_to_psram";
    active_geometry = &geometries[2];
    active_burst_bytes = 32u;
    active_destination_phase_bytes = 0u;
    active_source_phase_bytes = 0u;
    active_tx_extension_bytes = 5u;
    active_tx_descriptor_length_bytes = TRANSFER_BYTES + 5u;
    active_prefill_byte = prefill_byte;
    active_operation = operation;

    esp_err_t error = allocate_destination(true);
    if (error != ESP_OK) {
        print_control_complete(command_id, "FAIL", "destination_allocation");
        free_destination();
        return;
    }
    if (!prepare_buffers_for_dma()) {
        print_control_complete(command_id, "FAIL", "prefill_or_cache_sync");
        free_destination();
        return;
    }
    if (active_cache_warm) read_cache_window(warm_cache_window_snapshot);

    if (strcmp(operation, "CPU_ZERO") == 0) {
        memset(shared_gap_allocation + 1057u, 0, 26u);
        if (sync_memory(shared_gap_allocation, shared_gap_allocation_bytes,
                        true, true) != ESP_OK) {
            print_control_complete(command_id, "FAIL", "cpu_zero_writeback");
            free_destination();
            return;
        }
    }
    uint8_t pre_m2c_snapshot[CACHE_WINDOW_BYTES];
    read_cache_window(pre_m2c_snapshot);
    if (active_cache_warm) {
        print_cache_window("warm_read", command_id, warm_cache_window_snapshot);
    }
    print_cache_window("pre_m2c_snapshot", command_id, pre_m2c_snapshot);
    if (!make_buffers_cpu_visible()) {
        print_control_complete(command_id, "FAIL", "post_control_cache_sync");
        free_destination();
        return;
    }
    uint8_t post_m2c_snapshot[CACHE_WINDOW_BYTES];
    read_cache_window(post_m2c_snapshot);
    print_cache_window("post_m2c_snapshot", command_id, post_m2c_snapshot);

    printf("DMPROBE {\"type\":\"control\",\"command_id\":%" PRIu32 ","
           "\"operation\":\"%s\",\"geometry_id\":\"%s\","
           "\"memory_domain\":\"%s\",\"tx_extension_bytes\":5,"
           "\"tx_descriptor_length_bytes\":1057,\"destination_prefill_byte\":%u,"
           "\"cache_line_bytes\":%u,\"shared_allocation_base\":\"0x%" PRIXPTR "\","
           "\"zero_write_offset\":%u,\"zero_write_bytes\":%u,"
           "\"radio_initialized\":false}\n",
           command_id, active_operation, active_geometry->id, memory_domain,
           (unsigned)active_prefill_byte,
           (unsigned)cache_hal_get_cache_line_size(CACHE_LL_LEVEL_EXT_MEM, CACHE_TYPE_DATA),
           (uintptr_t)shared_gap_allocation,
           strcmp(operation, "CPU_ZERO") == 0 ? 1057u : 0u,
           strcmp(operation, "CPU_ZERO") == 0 ? 26u : 0u);
    print_shared_gap(memory_domain, command_id);
    print_shared_allocation(memory_domain, command_id);
    print_control_complete(command_id, "PASS", "no_dma_control_complete");
    free_destination();
}

static esp_err_t merge_and_print_idf_split(uint32_t command_id)
{
    if (strcmp(active_geometry->id, "idf-cache-split") != 0) return ESP_OK;
    esp_err_t error = esp_dma_merge_aligned_rx_buffers(&cache_split);
    if (error != ESP_OK) return error;
    printf("DMPROBE {\"type\":\"merged_data\",\"command_id\":%" PRIu32 ","
           "\"geometry_id\":\"%s\",\"memory_domain\":\"internal_to_psram\","
           "\"burst_bytes\":%u,\"bytes\":%u,\"data_hex\":\"",
           command_id, active_geometry->id, active_burst_bytes, TRANSFER_BYTES);
    for (size_t byte = 0; byte < TRANSFER_BYTES; ++byte) {
        printf("%02X", cache_split_original[byte]);
    }
    puts("\"}");
    return ESP_OK;
}

static void print_result(const char *memory_domain, uint32_t command_id,
                         uint32_t elapsed_us, uint32_t completed,
                         const segment_accounting_t *accounting,
                         uint32_t rx_done_total, uint32_t rx_eof_total,
                         uint32_t rx_error_total, uint32_t tx_eof_total,
                         uint32_t tx_error_total, uint32_t owner_mask_first,
                         uint32_t owner_mask_last, bool owner_mask_stable,
                         bool tx_owned_by_cpu, bool rx_idle, bool tx_idle,
                         bool timed_out)
{
    uint32_t matched_total = 0;
    uint32_t sentinel_total = 0;
    uint32_t other_total = 0;
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        matched_total += accounting->matching[i];
        sentinel_total += accounting->sentinel[i];
        other_total += accounting->other[i];
    }
    size_t segment_total = 0;
    for (unsigned i = 0; i < active_geometry->count; ++i) segment_total += active_geometry->lengths[i];
    const uint32_t mask = expected_owner_mask();
    const uint32_t expected_accounted = completed * (uint32_t)segment_total;
    const uint32_t accounted = matched_total + sentinel_total + other_total;
    const bool pass = !timed_out && completed == 1u && segment_total == TRANSFER_BYTES &&
        accounted == expected_accounted && matched_total == expected_accounted &&
        sentinel_total == 0u && other_total == 0u && rx_eof_total == completed &&
        rx_error_total == 0u && tx_eof_total == completed && tx_error_total == 0u &&
        owner_mask_first == mask && owner_mask_last == mask && owner_mask_stable &&
        tx_owned_by_cpu && rx_idle && tx_idle;
    printf("DMPROBE {\"type\":\"result\",\"command_id\":%" PRIu32 ","
           "\"geometry_id\":\"%s\",\"memory_domain\":\"%s\","
           "\"eof_mode\":\"terminal\",\"destination_phase_bytes\":%u,"
           "\"source_phase_bytes\":%u,"
           "\"result\":\"%s\","
           "\"repetitions_requested\":1,\"repetitions_completed\":%" PRIu32 ","
           "\"bytes_per_transfer\":%u,\"tx_descriptor_length_bytes\":%u,\"tx_extension_bytes\":%u,"
           "\"burst_bytes\":%u,"
           "\"bytes_accounted_total\":%" PRIu32 ",\"expected_bytes_total\":%" PRIu32 ","
           "\"bytes_matched_total\":%" PRIu32 ",\"bytes_sentinel_total\":%" PRIu32 ","
           "\"bytes_other_total\":%" PRIu32 ",\"segment_bytes_matched\":",
           command_id, active_geometry->id, memory_domain,
           (unsigned)((uintptr_t)destination_parts[0] & (CACHE_LINE_BYTES - 1u)),
           active_source_phase_bytes,
           pass ? "PASS" : (timed_out ? "TIMEOUT" : "FAIL"), completed,
           TRANSFER_BYTES, (unsigned)active_tx_descriptor_length_bytes, active_tx_extension_bytes,
           active_burst_bytes, accounted, expected_accounted,
           matched_total, sentinel_total, other_total);
    print_u32_segments(accounting->matching);
    fputs(",\"segment_bytes_sentinel\":", stdout);
    print_u32_segments(accounting->sentinel);
    fputs(",\"segment_bytes_other\":", stdout);
    print_u32_segments(accounting->other);
    fputs(",\"rx_descriptor_lengths\":", stdout);
    print_lengths(active_geometry->lengths);
    printf(",\"rx_done_callback_total\":%" PRIu32 ",\"rx_eof_total\":%" PRIu32 ","
           "\"tx_eof_total\":%" PRIu32 ",\"rx_error_total\":%" PRIu32 ","
           "\"tx_error_total\":%" PRIu32 ",\"rx_owner_cpu_mask_first\":%" PRIu32 ","
           "\"rx_owner_cpu_mask_last\":%" PRIu32 ",\"expected_rx_owner_cpu_mask\":%" PRIu32 ","
           "\"rx_owner_cpu_mask_stable\":%s,\"owner_mask_confirmation_delay_ticks\":1,"
           "\"tx_owner_cpu\":%s,"
           "\"rx_engine_idle\":%s,\"tx_engine_idle\":%s,\"timeout\":%s,"
           "\"task_elapsed_us\":%" PRIu32 ","
           "\"timing_contract\":\"esp_timer_get_time task context before RX start through task observation of RX/TX EOF and idle engines\","
           "\"radio_initialized\":false}\n",
           rx_done_total, rx_eof_total, tx_eof_total, rx_error_total, tx_error_total,
           owner_mask_first, owner_mask_last, mask, owner_mask_stable ? "true" : "false",
           tx_owned_by_cpu ? "true" : "false", rx_idle ? "true" : "false",
           tx_idle ? "true" : "false", timed_out ? "true" : "false", elapsed_us);
}

static void run_case(bool use_psram, uint32_t command_id)
{
    const char *memory_domain = use_psram ? "internal_to_psram" : "internal_to_internal";
    const char *failure_stage = "destination_allocation";
    esp_err_t error = allocate_destination(use_psram);
    if (error != ESP_OK) {
        print_case_error(failure_stage, error, memory_domain, command_id);
        free_destination();
        print_case_complete(memory_domain, command_id);
        return;
    }

    run_state_t state = {.waiter = xTaskGetCurrentTaskHandle()};
    gdma_channel_handle_t tx_channel = NULL;
    gdma_channel_handle_t rx_channel = NULL;
    gdma_link_list_handle_t tx_list = NULL;
    gdma_link_list_handle_t rx_list = NULL;
    bool rx_started = false;
    bool rx_idle = false;
    int group_id = -1;
    int rx_channel_id = -1;
    int tx_group_id = -1;
    int tx_channel_id = -1;
    uint32_t elapsed_us = 0;
    uint32_t completed = 0;
    segment_accounting_t accounting = {0};
    uint32_t rx_done_total = 0;
    uint32_t rx_eof_total = 0;
    uint32_t rx_error_total = 0;
    uint32_t tx_eof_total = 0;
    uint32_t tx_error_total = 0;
    uint32_t owner_mask_first = 0;
    uint32_t owner_mask_last = 0;
    bool owner_mask_seen = false;
    bool owner_mask_stable = true;
    bool timed_out = false;
    bool tx_owned_by_cpu_at_end = false;
    bool tx_idle = false;
    bool buffers_cpu_visible = false;

    prepare_source_backing();

    gdma_channel_alloc_config_t tx_alloc = {
        .direction = GDMA_CHANNEL_DIRECTION_TX,
        .flags.reserve_sibling = true,
    };
    failure_stage = "allocate_tx_channel";
    error = gdma_new_ahb_channel(&tx_alloc, &tx_channel);
    if (error != ESP_OK) goto failed;
    gdma_channel_alloc_config_t rx_alloc = {
        .direction = GDMA_CHANNEL_DIRECTION_RX,
        .sibling_chan = tx_channel,
    };
    failure_stage = "allocate_rx_channel";
    error = gdma_new_ahb_channel(&rx_alloc, &rx_channel);
    if (error != ESP_OK) goto failed;

    gdma_transfer_config_t transfer_config = {
        .max_data_burst_size = active_burst_bytes,
        .access_ext_mem = use_psram,
    };
    failure_stage = "configure_tx_transfer";
    error = gdma_config_transfer(tx_channel, &transfer_config);
    if (error != ESP_OK) goto failed;
    failure_stage = "configure_rx_transfer";
    error = gdma_config_transfer(rx_channel, &transfer_config);
    if (error != ESP_OK) goto failed;
    gdma_strategy_config_t strategy = {.owner_check = true, .auto_update_desc = true};
    failure_stage = "apply_tx_strategy";
    error = gdma_apply_strategy(tx_channel, &strategy);
    if (error != ESP_OK) goto failed;
    failure_stage = "apply_rx_strategy";
    error = gdma_apply_strategy(rx_channel, &strategy);
    if (error != ESP_OK) goto failed;

    uint32_t trigger_mask = 0;
    failure_stage = "find_m2m_trigger";
    error = gdma_get_free_m2m_trig_id_mask(tx_channel, &trigger_mask);
    if (error != ESP_OK) goto failed;
    if (trigger_mask == 0u) {
        error = ESP_ERR_NOT_FOUND;
        goto failed;
    }
    gdma_trigger_t trigger = GDMA_MAKE_TRIGGER(GDMA_TRIG_PERIPH_M2M, 0);
    trigger.instance_id = __builtin_ctz(trigger_mask);
    failure_stage = "connect_tx_trigger";
    error = gdma_connect(tx_channel, trigger);
    if (error != ESP_OK) goto failed;
    failure_stage = "connect_rx_trigger";
    error = gdma_connect(rx_channel, trigger);
    if (error != ESP_OK) goto failed;

    gdma_link_list_config_t tx_list_config = {
        .item_alignment = GDMA_LL_AHB_DESC_ALIGNMENT,
        .num_items = 1u,
        .flags = {.check_owner = true},
    };
    gdma_link_list_config_t rx_list_config = {
        .item_alignment = GDMA_LL_AHB_DESC_ALIGNMENT,
        .num_items = active_geometry->count,
        .flags = {.check_owner = true},
    };
    failure_stage = "allocate_tx_descriptor_list";
    error = gdma_new_link_list(&tx_list_config, &tx_list);
    if (error != ESP_OK) goto failed;
    failure_stage = "allocate_rx_descriptor_list";
    error = gdma_new_link_list(&rx_list_config, &rx_list);
    if (error != ESP_OK) goto failed;

    size_t tx_internal_alignment = 0;
    size_t rx_internal_alignment = 0;
    size_t rx_external_alignment = 0;
    failure_stage = "tx_alignment_constraints";
    error = gdma_get_alignment_constraints(tx_channel, &tx_internal_alignment, NULL);
    if (error != ESP_OK) goto failed;
    failure_stage = "rx_alignment_constraints";
    error = gdma_get_alignment_constraints(rx_channel, &rx_internal_alignment,
                                           &rx_external_alignment);
    if (error != ESP_OK) goto failed;
    const size_t rx_buffer_alignment = use_psram ? rx_external_alignment : rx_internal_alignment;
    if (tx_internal_alignment == 0u || rx_internal_alignment == 0u ||
        rx_external_alignment == 0u ||
        (((uintptr_t)active_source_data) & (tx_internal_alignment - 1u)) != 0u) {
        failure_stage = "buffer_alignment_constraints";
        error = ESP_ERR_INVALID_ARG;
        goto failed;
    }
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        const bool part_is_psram = destination_part_is_psram[i];
        const size_t part_alignment = part_is_psram ? rx_external_alignment : rx_internal_alignment;
        if (part_alignment == 0u ||
            (((uintptr_t)destination_parts[i]) & (part_alignment - 1u)) != 0u) {
            failure_stage = "destination_part_alignment";
            error = ESP_ERR_INVALID_ARG;
            goto failed;
        }
        if (part_is_psram ? !esp_ptr_external_ram(destination_parts[i])
                          : !esp_ptr_internal(destination_parts[i])) {
            failure_stage = "destination_memory_domain";
            error = ESP_ERR_INVALID_ARG;
            goto failed;
        }
    }

    gdma_buffer_mount_config_t tx_buffer = {
        .buffer = active_source_data,
        .buffer_alignment = tx_internal_alignment,
        .length = active_tx_descriptor_length_bytes,
        .flags = {.mark_eof = true, .mark_final = GDMA_FINAL_LINK_TO_NULL},
    };
    gdma_buffer_mount_config_t rx_buffers[MAX_RX_DESC_COUNT] = {0};
    for (unsigned i = 0; i < active_geometry->count; ++i) {
        rx_buffers[i].buffer = destination_parts[i];
        rx_buffers[i].buffer_alignment = destination_part_is_psram[i]
            ? rx_external_alignment : rx_internal_alignment;
        rx_buffers[i].length = active_geometry->lengths[i];
        rx_buffers[i].flags.mark_eof = (i == active_geometry->count - 1u);
        rx_buffers[i].flags.mark_final = i == active_geometry->count - 1u
            ? GDMA_FINAL_LINK_TO_NULL : GDMA_FINAL_LINK_TO_DEFAULT;
    }

    gdma_rx_event_callbacks_t rx_callbacks = {
        .on_recv_eof = rx_eof_callback,
        .on_descr_err = rx_error_callback,
        .on_recv_done = rx_done_callback,
    };
    failure_stage = "register_rx_callbacks";
    error = gdma_register_rx_event_callbacks(rx_channel, &rx_callbacks, &state);
    if (error != ESP_OK) goto failed;
    gdma_tx_event_callbacks_t tx_callbacks = {
        .on_trans_eof = tx_eof_callback,
        .on_descr_err = tx_error_callback,
    };
    failure_stage = "register_tx_callbacks";
    error = gdma_register_tx_event_callbacks(tx_channel, &tx_callbacks, &state);
    if (error != ESP_OK) goto failed;
    failure_stage = "rx_channel_identity";
    error = gdma_get_group_channel_id(rx_channel, &group_id, &rx_channel_id);
    if (error != ESP_OK) goto failed;
    failure_stage = "tx_channel_identity";
    error = gdma_get_group_channel_id(tx_channel, &tx_group_id, &tx_channel_id);
    if (error != ESP_OK) goto failed;
    if (tx_group_id != group_id) {
        failure_stage = "channel_group_match";
        error = ESP_ERR_INVALID_ARG;
        goto failed;
    }
    if (GDMA_LL_GET_HW(group_id) == NULL) {
        failure_stage = "channel_group_registers";
        error = ESP_ERR_INVALID_ARG;
        goto failed;
    }

    state.rx_done_count = 0;
    state.rx_eof_count = 0;
    state.rx_error_count = 0;
    state.tx_eof_count = 0;
    state.tx_error_count = 0;
    while (ulTaskNotifyTake(pdTRUE, 0) != 0) {}
    failure_stage = "mount_tx_buffer";
    error = gdma_link_mount_buffers(tx_list, 0, &tx_buffer, 1u, NULL);
    if (error != ESP_OK) goto failed;
    failure_stage = "mount_rx_buffer";
    error = gdma_link_mount_buffers(rx_list, 0, rx_buffers, active_geometry->count, NULL);
    if (error != ESP_OK) goto failed;
    print_case_layout(memory_domain, command_id, tx_list, rx_list,
                      tx_internal_alignment, rx_buffer_alignment, rx_channel_id);
    failure_stage = "prepare_buffers_for_dma";
    if (!prepare_buffers_for_dma()) {
        error = ESP_FAIL;
        goto failed;
    }
    if (active_cache_warm) read_cache_window(warm_cache_window_snapshot);

    const int64_t started_us = esp_timer_get_time();
    failure_stage = "start_rx_channel";
    error = gdma_start(rx_channel, gdma_link_get_head_addr(rx_list));
    if (error != ESP_OK) goto failed;
    rx_started = true;
    failure_stage = "start_tx_channel";
    error = gdma_start(tx_channel, gdma_link_get_head_addr(tx_list));
    if (error != ESP_OK) goto failed;

    const TickType_t deadline = xTaskGetTickCount() + pdMS_TO_TICKS(RUN_TIMEOUT_MS);
    while (xTaskGetTickCount() < deadline &&
           (state.rx_eof_count == 0u || state.tx_eof_count == 0u) &&
           state.rx_error_count == 0u && state.tx_error_count == 0u) {
        (void)ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(5));
    }

    rx_idle = gdma_ll_rx_is_desc_fsm_idle(GDMA_LL_GET_HW(group_id),
                                          (uint32_t)rx_channel_id);
    tx_idle = gdma_ll_tx_is_desc_fsm_idle(GDMA_LL_GET_HW(group_id),
                                          (uint32_t)tx_channel_id);
    const TickType_t idle_deadline = xTaskGetTickCount() + pdMS_TO_TICKS(10);
    while ((!rx_idle || !tx_idle) && xTaskGetTickCount() < idle_deadline) {
        vTaskDelay(1);
        rx_idle = gdma_ll_rx_is_desc_fsm_idle(GDMA_LL_GET_HW(group_id),
                                               (uint32_t)rx_channel_id);
        tx_idle = gdma_ll_tx_is_desc_fsm_idle(GDMA_LL_GET_HW(group_id),
                                               (uint32_t)tx_channel_id);
    }
    const int64_t completed_us = esp_timer_get_time();
    if (rx_idle && tx_idle) rx_started = false;

    rx_done_total = state.rx_done_count;
    rx_eof_total = state.rx_eof_count;
    rx_error_total = state.rx_error_count;
    tx_eof_total = state.tx_eof_count;
    tx_error_total = state.tx_error_count;
    uint8_t pre_m2c_snapshot[CACHE_WINDOW_BYTES] = {0};
    const bool pre_m2c_captured = rx_idle && tx_idle;
    if (pre_m2c_captured) read_cache_window(pre_m2c_snapshot);
    if (rx_idle && tx_idle) {
        owner_mask_first = rx_owner_cpu_mask(rx_list);
        owner_mask_seen = true;
        vTaskDelay(1);
        rx_idle = gdma_ll_rx_is_desc_fsm_idle(GDMA_LL_GET_HW(group_id),
                                              (uint32_t)rx_channel_id);
        tx_idle = gdma_ll_tx_is_desc_fsm_idle(GDMA_LL_GET_HW(group_id),
                                              (uint32_t)tx_channel_id);
        owner_mask_last = rx_owner_cpu_mask(rx_list);
        tx_owned_by_cpu_at_end = tx_owner_cpu(tx_list);
        owner_mask_stable = owner_mask_seen && rx_idle && tx_idle &&
            owner_mask_first == owner_mask_last;
    }
    if (rx_idle && tx_idle) {
        if (!pre_m2c_captured) {
            error = ESP_FAIL;
            failure_stage = "pre_m2c_snapshot_missing";
            goto failed;
        }
        if (active_cache_warm) {
            print_cache_window("warm_read", command_id, warm_cache_window_snapshot);
        }
        print_cache_window("pre_m2c_snapshot", command_id, pre_m2c_snapshot);
        if (!make_buffers_cpu_visible()) {
            error = ESP_FAIL;
            failure_stage = "make_buffers_cpu_visible";
            goto failed;
        }
        buffers_cpu_visible = true;
        uint8_t post_m2c_snapshot[CACHE_WINDOW_BYTES];
        read_cache_window(post_m2c_snapshot);
        print_cache_window("post_m2c_snapshot", command_id, post_m2c_snapshot);
        account_destination(&accounting);
    }

    if (state.rx_eof_count == 0u || state.tx_eof_count == 0u || !rx_idle || !tx_idle ||
        state.rx_error_count != 0u || state.tx_error_count != 0u) {
        timed_out = (state.rx_error_count == 0u && state.tx_error_count == 0u &&
                     (state.rx_eof_count == 0u || state.tx_eof_count == 0u || !rx_idle || !tx_idle));
    } else {
        elapsed_us = (uint32_t)(completed_us - started_us);
        completed = 1u;
    }
    print_result(memory_domain, command_id, elapsed_us, completed, &accounting,
                 rx_done_total, rx_eof_total, rx_error_total, tx_eof_total, tx_error_total,
                 owner_mask_first, owner_mask_last, owner_mask_stable,
                 tx_owned_by_cpu_at_end, rx_idle, tx_idle, timed_out);
    if (buffers_cpu_visible) {
        print_raw_segments(memory_domain, command_id);
        print_shared_gap(memory_domain, command_id);
        print_shared_allocation(memory_domain, command_id);
        error = merge_and_print_idf_split(command_id);
        if (error != ESP_OK) print_case_error("merge_aligned_rx_buffers", error, memory_domain, command_id);
    }
    if (rx_started && (!rx_idle || !tx_idle)) {
        fflush(stdout);
        esp_restart();
    }
    goto cleanup;

failed:
    print_case_error(failure_stage, error, memory_domain, command_id);
    if (rx_started) {
        fflush(stdout);
        esp_restart();
    }

cleanup:
    print_cleanup_stage("before_delete_rx_list", command_id);
    if (rx_list != NULL) (void)gdma_del_link_list(rx_list);
    print_cleanup_stage("after_delete_rx_list", command_id);
    if (tx_list != NULL) (void)gdma_del_link_list(tx_list);
    print_cleanup_stage("after_delete_tx_list", command_id);
    if (rx_channel != NULL) (void)gdma_del_channel(rx_channel);
    print_cleanup_stage("after_delete_rx_channel", command_id);
    if (tx_channel != NULL) (void)gdma_del_channel(tx_channel);
    print_cleanup_stage("after_delete_tx_channel", command_id);
    print_cleanup_stage("before_free_destination", command_id);
    free_destination();
    print_cleanup_stage("after_free_destination", command_id);
    print_cleanup_stage("before_print_case_complete", command_id);
    print_case_complete(memory_domain, command_id);
    print_cleanup_stage("after_print_case_complete", command_id);
}

static void version(void)
{
    printf("VERSION {\"revision\":\"%s\",\"profile\":\"esp32s3\"}\n", PROBE_PROFILE);
}

static void probe_info(void)
{
    const bool psram_ready = esp_psram_is_initialized();
    printf("PROBE {\"profile\":\"%s\",\"radio_initialized\":false,"
           "\"capability\":\"GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_V1\","
           "\"test_ready\":true,\"memory_domain\":\"internal_sram_and_psram_destination\","
           "\"psram_initialized\":%s,\"psram_bytes\":%u,\"transport\":\"usb_serial_jtag\"}\n",
           PROBE_PROFILE, psram_ready ? "true" : "false",
           psram_ready ? (unsigned)esp_psram_get_size() : 0u);
}

void app_main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    vTaskDelay(pdMS_TO_TICKS(1200));
    puts("SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000");
    version();
    puts("CAPS SAFEINFO GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_V1");
    char line[96];
    while (true) {
        if (!fgets(line, sizeof(line), stdin)) {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (!strncmp(line, "SAFEINFO?", 9)) {
            puts("SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000");
        } else if (!strncmp(line, "VERSION?", 8)) {
            version();
        } else if (!strncmp(line, "CAPS", 4)) {
            puts("CAPS SAFEINFO GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_V1");
        } else if (!strncmp(line, "PROBE?", 6)) {
            probe_info();
        } else if (!strncmp(line, "CACHE_CONTROL ", 14)) {
            char operation[16] = {0};
            char cache_mode[8] = {0};
            char trailing = '\0';
            unsigned fill = 0;
            uint32_t command_id = 0;
            const int fields = sscanf(line, "CACHE_CONTROL %15s %7s %x %" SCNu32 " %c",
                                      operation, cache_mode, &fill, &command_id, &trailing);
            if (fields != 4 || command_id == 0u ||
                (strcmp(operation, "NO_DMA") != 0 && strcmp(operation, "CPU_ZERO") != 0) ||
                strcmp(cache_mode, "WARM") != 0 ||
                (fill != 0xA5u && fill != 0x5Au)) {
                puts("ERR unsupported_control");
                continue;
            }
            active_operation = operation;
            active_geometry = &geometries[2];
            active_tx_extension_bytes = 5u;
            active_tx_descriptor_length_bytes = TRANSFER_BYTES + 5u;
            active_prefill_byte = (uint8_t)fill;
            active_cache_warm = true;
            if (!esp_psram_is_initialized()) {
                print_control_complete(command_id, "FAIL", "psram_not_initialized");
                continue;
            }
            run_prefill_control(operation, (uint8_t)fill, command_id);
        } else if (!strncmp(line, "CACHE_RUN ", 10)) {
            char cache_mode[8] = {0};
            char trailing = '\0';
            uint32_t command_id = 0;
            unsigned prefill_byte = 0;
            const int fields = sscanf(line, "CACHE_RUN %7s %x %" SCNu32 " %c",
                                      cache_mode, &prefill_byte, &command_id, &trailing);
            if (fields != 3 || command_id == 0u ||
                (strcmp(cache_mode, "COLD") != 0 && strcmp(cache_mode, "WARM") != 0) ||
                (prefill_byte != 0xA5u && prefill_byte != 0x5Au)) {
                puts("ERR unsupported_command");
                continue;
            }
            active_geometry = &geometries[2];
            active_burst_bytes = 32u;
            active_destination_phase_bytes = 0u;
            active_source_phase_bytes = 0u;
            active_tx_extension_bytes = 5u;
            active_prefill_byte = (uint8_t)prefill_byte;
            active_operation = "DMA";
            active_tx_descriptor_length_bytes = TRANSFER_BYTES + 5u;
            active_cache_warm = strcmp(cache_mode, "WARM") == 0;
            if (!esp_psram_is_initialized()) {
                print_case_error("psram_not_initialized", ESP_ERR_NOT_SUPPORTED,
                                 "internal_to_psram", command_id);
                print_case_complete("internal_to_psram", command_id);
                continue;
            }
            run_case(true, command_id);
        } else {
            puts("ERR unsupported_command");
        }
    }
}
