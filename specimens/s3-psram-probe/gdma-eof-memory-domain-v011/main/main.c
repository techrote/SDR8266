/*
 * Radio-off ESP32-S3 AHB-GDMA memory-domain probe.
 *
 * One internal-SRAM source sends 1,052 bytes to three RX descriptors with
 * lengths 4, 1,024, and 24 bytes. The destination is either internal SRAM or
 * PSRAM. The descriptor lists remain internal. The experiment compares early
 * (middle descriptor) and terminal EOF placement. No Wi-Fi/PHY or RF API is
 * initialized. Callback code only counts events and wakes the task; timing,
 * cache maintenance, and data validation happen in task context.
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
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_private/gdma.h"
#include "esp_private/gdma_link.h"
#include "hal/cache_hal.h"
#include "hal/cache_ll.h"
#include "hal/gdma_ll.h"
#include "soc/gdma_struct.h"

#define PROBE_PROFILE "s3-gdma-eof-memory-domain-0.1.1"
#define RX_DESC_COUNT 3u
#define TRANSFER_BYTES 1052u
#define RUN_REPETITIONS 32u
#define RUN_TIMEOUT_MS 500u
#define FULL_RX_OWNER_MASK ((1u << RX_DESC_COUNT) - 1u)
#define CACHE_SAFE_BYTES 4096u
#define SENTINEL_BYTE 0xA5u

static const size_t rx_lengths[RX_DESC_COUNT] = {4u, 1024u, 24u};

typedef struct {
    volatile uint32_t rx_done_count;
    volatile uint32_t rx_eof_count;
    volatile uint32_t rx_error_count;
    volatile uint32_t tx_eof_count;
    volatile uint32_t tx_error_count;
    TaskHandle_t waiter;
} run_state_t;

typedef struct {
    uint32_t matching[RX_DESC_COUNT];
    uint32_t sentinel[RX_DESC_COUNT];
    uint32_t other[RX_DESC_COUNT];
} segment_accounting_t;

static DRAM_ATTR uint8_t source_data[CACHE_SAFE_BYTES] __attribute__((aligned(64)));
static DRAM_ATTR uint8_t sram_head[CACHE_SAFE_BYTES] __attribute__((aligned(64)));
static DRAM_ATTR uint8_t sram_body[CACHE_SAFE_BYTES] __attribute__((aligned(64)));
static DRAM_ATTR uint8_t sram_tail[CACHE_SAFE_BYTES] __attribute__((aligned(64)));

static uint8_t *destination_parts[RX_DESC_COUNT];
static size_t destination_allocated_bytes[RX_DESC_COUNT];
static bool destination_is_psram;

static uint8_t sample_byte(size_t index)
{
    return (uint8_t)(((index * 73u + (index >> 3) * 19u + 0x27u) ^ (index >> 5)) & 0x7Fu);
}

static void print_error(const char *where, esp_err_t error)
{
    printf("DMPROBE {\"type\":\"error\",\"where\":\"%s\",\"error\":%d,\"error_name\":\"%s\",\"radio_initialized\":false}\n",
           where, (int)error, esp_err_to_name(error));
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
    if (!use_psram) {
        destination_parts[0] = sram_head;
        destination_parts[1] = sram_body;
        destination_parts[2] = sram_tail;
        destination_allocated_bytes[0] = CACHE_SAFE_BYTES;
        destination_allocated_bytes[1] = CACHE_SAFE_BYTES;
        destination_allocated_bytes[2] = CACHE_SAFE_BYTES;
        return ESP_OK;
    }

    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        const size_t allocation_size = (rx_lengths[i] + 63u) & ~(size_t)63u;
        destination_parts[i] = heap_caps_aligned_calloc(
            64u, 1u, allocation_size, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
        destination_allocated_bytes[i] = allocation_size;
        if (destination_parts[i] == NULL || !esp_ptr_external_ram(destination_parts[i])) {
            return ESP_ERR_NO_MEM;
        }
    }
    return ESP_OK;
}

static void free_destination(void)
{
    if (destination_is_psram) {
        for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
            free(destination_parts[i]);
        }
    }
    memset(destination_parts, 0, sizeof(destination_parts));
    memset(destination_allocated_bytes, 0, sizeof(destination_allocated_bytes));
}

static void account_destination(segment_accounting_t *total)
{
    size_t source_offset = 0;
    for (unsigned part = 0; part < RX_DESC_COUNT; ++part) {
        for (size_t byte = 0; byte < rx_lengths[part]; ++byte) {
            const uint8_t observed = destination_parts[part][byte];
            if (observed == source_data[source_offset]) {
                total->matching[part]++;
            } else if (observed == SENTINEL_BYTE) {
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
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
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

static void print_case_layout(const char *memory_domain, const char *eof_mode,
                              gdma_link_list_handle_t tx_list,
                              gdma_link_list_handle_t rx_list,
                              size_t tx_alignment, size_t rx_alignment,
                              int rx_channel_id)
{
    const uintptr_t tx_head = gdma_link_get_head_addr(tx_list);
    const uintptr_t rx_head = gdma_link_get_head_addr(rx_list);
    printf("DMPROBE {\"type\":\"case\",\"memory_domain\":\"%s\","
           "\"eof_mode\":\"%s\",\"source_address\":\"0x%" PRIXPTR "\","
           "\"source_internal\":%s,\"tx_descriptor_head\":\"0x%" PRIXPTR "\","
           "\"rx_descriptor_head\":\"0x%" PRIXPTR "\",\"descriptor_lists_internal\":%s,"
           "\"destination_addresses\":[\"0x%" PRIXPTR "\",\"0x%" PRIXPTR "\",\"0x%" PRIXPTR "\"],"
           "\"destination_is_external_ram\":[%s,%s,%s],\"rx_descriptor_lengths\":[4,1024,24],"
           "\"eof_index\":%u,\"rx_channel_id\":%d,\"tx_buffer_alignment\":%u,"
           "\"rx_buffer_alignment\":%u,\"access_ext_mem\":%s,\"psram_bytes\":%u,"
           "\"radio_initialized\":false}\n",
           memory_domain, eof_mode, (uintptr_t)source_data,
           esp_ptr_internal(source_data) ? "true" : "false", tx_head, rx_head,
           esp_ptr_internal((void *)tx_head) && esp_ptr_internal((void *)rx_head) ? "true" : "false",
           (uintptr_t)destination_parts[0], (uintptr_t)destination_parts[1],
           (uintptr_t)destination_parts[2],
           esp_ptr_external_ram(destination_parts[0]) ? "true" : "false",
           esp_ptr_external_ram(destination_parts[1]) ? "true" : "false",
           esp_ptr_external_ram(destination_parts[2]) ? "true" : "false",
           eof_mode[0] == 'f' ? RX_DESC_COUNT - 1u : 1u, rx_channel_id,
           (unsigned)tx_alignment, (unsigned)rx_alignment,
           destination_is_psram ? "true" : "false",
           esp_psram_is_initialized() ? (unsigned)esp_psram_get_size() : 0u);
}

static bool prepare_buffers_for_dma(void)
{
    if (sync_memory(source_data, CACHE_SAFE_BYTES, false, true) != ESP_OK) return false;
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        memset(destination_parts[i], SENTINEL_BYTE, destination_allocated_bytes[i]);
        if (sync_memory(destination_parts[i], destination_allocated_bytes[i],
                        destination_is_psram, true) != ESP_OK) return false;
    }
    return true;
}

static bool make_buffers_cpu_visible(void)
{
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        if (sync_memory(destination_parts[i], destination_allocated_bytes[i],
                        destination_is_psram, false) != ESP_OK) return false;
    }
    return true;
}

static void sort_u32(uint32_t *values, size_t count)
{
    for (size_t i = 1; i < count; ++i) {
        const uint32_t value = values[i];
        size_t j = i;
        while (j > 0 && values[j - 1] > value) {
            values[j] = values[j - 1];
            --j;
        }
        values[j] = value;
    }
}

static void print_result(const char *memory_domain, const char *eof_mode,
                         const uint32_t *elapsed_us, uint32_t completed,
                         const segment_accounting_t *accounting,
                         uint32_t rx_done_total,
                         uint32_t rx_eof_total, uint32_t rx_error_total,
                         uint32_t tx_eof_total, uint32_t tx_error_total,
                         uint32_t owner_mask_first, uint32_t owner_mask_last,
                         bool owner_mask_stable, bool tx_owned_by_cpu,
                         bool rx_idle, bool tx_idle, bool timed_out)
{
    uint32_t matched_total = 0;
    uint32_t sentinel_total = 0;
    uint32_t other_total = 0;
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        matched_total += accounting->matching[i];
        sentinel_total += accounting->sentinel[i];
        other_total += accounting->other[i];
    }
    uint32_t ordered[RUN_REPETITIONS];
    memcpy(ordered, elapsed_us, sizeof(ordered));
    sort_u32(ordered, completed);
    const uint32_t minimum = completed ? ordered[0] : 0u;
    const uint32_t median = completed ? ordered[(completed - 1u) / 2u] : 0u;
    const uint32_t p95 = completed ? ordered[((completed * 95u + 99u) / 100u) - 1u] : 0u;
    const uint32_t maximum = completed ? ordered[completed - 1u] : 0u;
    const uint32_t expected_accounted_bytes = completed * TRANSFER_BYTES;
    const uint32_t accounted_bytes = matched_total + sentinel_total + other_total;
    const bool pass = !timed_out && completed == RUN_REPETITIONS &&
        accounted_bytes == expected_accounted_bytes && other_total == 0u &&
        rx_eof_total == completed && rx_error_total == 0u &&
        tx_eof_total == completed && tx_error_total == 0u &&
        tx_owned_by_cpu && rx_idle && tx_idle;
    printf("DMPROBE {\"type\":\"result\",\"memory_domain\":\"%s\",\"eof_mode\":\"%s\","
           "\"result\":\"%s\",\"repetitions_requested\":%u,\"repetitions_completed\":%u,"
           "\"bytes_per_transfer\":%u,\"bytes_accounted_total\":%u,\"expected_bytes_total\":%u,"
           "\"bytes_matched_total\":%u,\"bytes_sentinel_total\":%u,\"bytes_other_total\":%u,"
           "\"segment_bytes_matched\":[%u,%u,%u],\"segment_bytes_sentinel\":[%u,%u,%u],"
           "\"segment_bytes_other\":[%u,%u,%u],\"rx_descriptor_lengths\":[4,1024,24],"
           "\"rx_done_callback_total\":%u,\"rx_eof_total\":%u,\"tx_eof_total\":%u,"
           "\"rx_error_total\":%u,\"tx_error_total\":%u,"
           "\"rx_owner_cpu_mask_first\":%u,\"rx_owner_cpu_mask_last\":%u,"
           "\"rx_owner_cpu_mask_stable\":%s,\"tx_owner_cpu\":%s,\"rx_engine_idle\":%s,"
           "\"tx_engine_idle\":%s,\"timeout\":%s,"
           "\"task_elapsed_us_per_transfer\":{\"count\":%u,\"min\":%u,\"median_lower\":%u,\"p95_nearest_rank\":%u,\"max\":%u},"
           "\"rx_done_callback_contract\":\"observed only; transfer completion is based on RX/TX EOF and both engines idle\","
           "\"timing_contract\":\"esp_timer_get_time task context before RX start through task observation of RX/TX EOF and idle engines\","
           "\"radio_initialized\":false}\n",
           memory_domain, eof_mode, pass ? "PASS" : (timed_out ? "TIMEOUT" : "FAIL"),
           (unsigned)RUN_REPETITIONS, (unsigned)completed, (unsigned)TRANSFER_BYTES,
           (unsigned)accounted_bytes, (unsigned)expected_accounted_bytes,
           (unsigned)matched_total, (unsigned)sentinel_total, (unsigned)other_total,
           (unsigned)accounting->matching[0], (unsigned)accounting->matching[1],
           (unsigned)accounting->matching[2], (unsigned)accounting->sentinel[0],
           (unsigned)accounting->sentinel[1], (unsigned)accounting->sentinel[2],
           (unsigned)accounting->other[0], (unsigned)accounting->other[1],
           (unsigned)accounting->other[2], (unsigned)rx_done_total, (unsigned)rx_eof_total,
           (unsigned)tx_eof_total, (unsigned)rx_error_total, (unsigned)tx_error_total,
           (unsigned)owner_mask_first, (unsigned)owner_mask_last,
           owner_mask_stable ? "true" : "false", tx_owned_by_cpu ? "true" : "false",
           rx_idle ? "true" : "false", tx_idle ? "true" : "false",
           timed_out ? "true" : "false",
           (unsigned)completed, (unsigned)minimum, (unsigned)median,
           (unsigned)p95, (unsigned)maximum);
}

static void run_case(bool use_psram, bool terminal_eof)
{
    const char *memory_domain = use_psram ? "internal_to_psram" : "internal_to_internal";
    const char *eof_mode = terminal_eof ? "final" : "nonfinal";
    const unsigned eof_index = terminal_eof ? RX_DESC_COUNT - 1u : 1u;
    esp_err_t error = allocate_destination(use_psram);
    if (error != ESP_OK) {
        print_error("destination_allocation", error);
        free_destination();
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
    uint32_t elapsed_us[RUN_REPETITIONS] = {0};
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

    for (size_t i = 0; i < TRANSFER_BYTES; ++i) source_data[i] = sample_byte(i);

    gdma_channel_alloc_config_t tx_alloc = {
        .direction = GDMA_CHANNEL_DIRECTION_TX,
        .flags.reserve_sibling = true,
    };
    error = gdma_new_ahb_channel(&tx_alloc, &tx_channel);
    if (error != ESP_OK) goto failed;
    gdma_channel_alloc_config_t rx_alloc = {
        .direction = GDMA_CHANNEL_DIRECTION_RX,
        .sibling_chan = tx_channel,
    };
    error = gdma_new_ahb_channel(&rx_alloc, &rx_channel);
    if (error != ESP_OK) goto failed;

    gdma_transfer_config_t transfer_config = {
        .max_data_burst_size = 32u,
        .access_ext_mem = use_psram,
    };
    error = gdma_config_transfer(tx_channel, &transfer_config);
    if (error != ESP_OK) goto failed;
    error = gdma_config_transfer(rx_channel, &transfer_config);
    if (error != ESP_OK) goto failed;
    gdma_strategy_config_t strategy = {.owner_check = true, .auto_update_desc = true};
    error = gdma_apply_strategy(tx_channel, &strategy);
    if (error != ESP_OK) goto failed;
    error = gdma_apply_strategy(rx_channel, &strategy);
    if (error != ESP_OK) goto failed;

    uint32_t trigger_mask = 0;
    error = gdma_get_free_m2m_trig_id_mask(tx_channel, &trigger_mask);
    if (error != ESP_OK) goto failed;
    if (trigger_mask == 0u) {
        error = ESP_ERR_NOT_FOUND;
        goto failed;
    }
    gdma_trigger_t trigger = GDMA_MAKE_TRIGGER(GDMA_TRIG_PERIPH_M2M, 0);
    trigger.instance_id = __builtin_ctz(trigger_mask);
    error = gdma_connect(tx_channel, trigger);
    if (error != ESP_OK) goto failed;
    error = gdma_connect(rx_channel, trigger);
    if (error != ESP_OK) goto failed;

    gdma_link_list_config_t tx_list_config = {
        .item_alignment = GDMA_LL_AHB_DESC_ALIGNMENT,
        .num_items = 1u,
        .flags = {.check_owner = true},
    };
    gdma_link_list_config_t rx_list_config = {
        .item_alignment = GDMA_LL_AHB_DESC_ALIGNMENT,
        .num_items = RX_DESC_COUNT,
        .flags = {.check_owner = true},
    };
    error = gdma_new_link_list(&tx_list_config, &tx_list);
    if (error != ESP_OK) goto failed;
    error = gdma_new_link_list(&rx_list_config, &rx_list);
    if (error != ESP_OK) goto failed;

    size_t tx_internal_alignment = 0;
    size_t rx_internal_alignment = 0;
    size_t rx_external_alignment = 0;
    error = gdma_get_alignment_constraints(tx_channel, &tx_internal_alignment, NULL);
    if (error != ESP_OK) goto failed;
    error = gdma_get_alignment_constraints(rx_channel, &rx_internal_alignment,
                                           &rx_external_alignment);
    if (error != ESP_OK) goto failed;
    const size_t rx_buffer_alignment = use_psram ? rx_external_alignment : rx_internal_alignment;
    if (tx_internal_alignment == 0u || rx_buffer_alignment == 0u ||
        (((uintptr_t)source_data) & (tx_internal_alignment - 1u)) != 0u) {
        error = ESP_ERR_INVALID_ARG;
        goto failed;
    }
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        if ((((uintptr_t)destination_parts[i]) & (rx_buffer_alignment - 1u)) != 0u) {
            error = ESP_ERR_INVALID_ARG;
            goto failed;
        }
        if (use_psram ? !esp_ptr_external_ram(destination_parts[i])
                      : !esp_ptr_internal(destination_parts[i])) {
            error = ESP_ERR_INVALID_ARG;
            goto failed;
        }
    }

    gdma_buffer_mount_config_t tx_buffer = {
        .buffer = source_data,
        .buffer_alignment = tx_internal_alignment,
        .length = TRANSFER_BYTES,
        .flags = {.mark_eof = true, .mark_final = GDMA_FINAL_LINK_TO_NULL},
    };
    gdma_buffer_mount_config_t rx_buffers[RX_DESC_COUNT] = {0};
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        rx_buffers[i].buffer = destination_parts[i];
        rx_buffers[i].buffer_alignment = rx_buffer_alignment;
        rx_buffers[i].length = rx_lengths[i];
        rx_buffers[i].flags.mark_eof = (i == eof_index);
        rx_buffers[i].flags.mark_final = i == RX_DESC_COUNT - 1u
            ? GDMA_FINAL_LINK_TO_NULL : GDMA_FINAL_LINK_TO_DEFAULT;
    }

    gdma_rx_event_callbacks_t rx_callbacks = {
        .on_recv_eof = rx_eof_callback,
        .on_descr_err = rx_error_callback,
        .on_recv_done = rx_done_callback,
    };
    error = gdma_register_rx_event_callbacks(rx_channel, &rx_callbacks, &state);
    if (error != ESP_OK) goto failed;
    gdma_tx_event_callbacks_t tx_callbacks = {
        .on_trans_eof = tx_eof_callback,
        .on_descr_err = tx_error_callback,
    };
    error = gdma_register_tx_event_callbacks(tx_channel, &tx_callbacks, &state);
    if (error != ESP_OK) goto failed;
    error = gdma_get_group_channel_id(rx_channel, &group_id, &rx_channel_id);
    if (error != ESP_OK) goto failed;
    error = gdma_get_group_channel_id(tx_channel, &tx_group_id, &tx_channel_id);
    if (error != ESP_OK) goto failed;
    if (tx_group_id != group_id) {
        error = ESP_ERR_INVALID_ARG;
        goto failed;
    }
    if (GDMA_LL_GET_HW(group_id) == NULL) {
        error = ESP_ERR_INVALID_ARG;
        goto failed;
    }

    for (uint32_t iteration = 0; iteration < RUN_REPETITIONS; ++iteration) {
        state.rx_done_count = 0;
        state.rx_eof_count = 0;
        state.rx_error_count = 0;
        state.tx_eof_count = 0;
        state.tx_error_count = 0;
        while (ulTaskNotifyTake(pdTRUE, 0) != 0) {}
        error = gdma_link_mount_buffers(tx_list, 0, &tx_buffer, 1u, NULL);
        if (error != ESP_OK) goto failed;
        error = gdma_link_mount_buffers(rx_list, 0, rx_buffers, RX_DESC_COUNT, NULL);
        if (error != ESP_OK) goto failed;
        if (iteration == 0u) {
            print_case_layout(memory_domain, eof_mode, tx_list, rx_list,
                              tx_internal_alignment, rx_buffer_alignment, rx_channel_id);
        }
        if (!prepare_buffers_for_dma()) {
            error = ESP_FAIL;
            goto failed;
        }

        const int64_t started_us = esp_timer_get_time();
        error = gdma_start(rx_channel, gdma_link_get_head_addr(rx_list));
        if (error != ESP_OK) goto failed;
        rx_started = true;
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

        rx_done_total += state.rx_done_count;
        rx_eof_total += state.rx_eof_count;
        rx_error_total += state.rx_error_count;
        tx_eof_total += state.tx_eof_count;
        tx_error_total += state.tx_error_count;
        if (rx_idle && tx_idle) {
            owner_mask_last = rx_owner_cpu_mask(rx_list);
            tx_owned_by_cpu_at_end = tx_owner_cpu(tx_list);
            if (!owner_mask_seen) {
                owner_mask_first = owner_mask_last;
                owner_mask_seen = true;
            } else if (owner_mask_last != owner_mask_first) {
                owner_mask_stable = false;
            }
            if (!make_buffers_cpu_visible()) {
                error = ESP_FAIL;
                goto failed;
            }
            account_destination(&accounting);
        }

        if (state.rx_eof_count == 0u || state.tx_eof_count == 0u) {
            timed_out = state.rx_error_count == 0u && state.tx_error_count == 0u;
            break;
        }
        if (!rx_idle || !tx_idle) {
            timed_out = true;
            break;
        }
        if (state.rx_error_count != 0u || state.tx_error_count != 0u) break;

        elapsed_us[completed] = (uint32_t)(completed_us - started_us);
        ++completed;

        /*
         * AHB-GDMA may leave an unused tail descriptor DMA-owned after EOF.
         * Engines are idle before this explicit software reclaim, and the
         * pre-reclaim owner mask above remains the measured observation.
         */
        for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
            gdma_lli_owner_t owner = GDMA_LLI_OWNER_DMA;
            error = gdma_link_get_owner(rx_list, (int)i, &owner);
            if (error != ESP_OK) goto failed;
            if (owner != GDMA_LLI_OWNER_CPU) {
                error = gdma_link_set_owner(rx_list, (int)i, GDMA_LLI_OWNER_CPU);
                if (error != ESP_OK) goto failed;
            }
        }
        if (!tx_owned_by_cpu_at_end) break;
    }

    if (completed != RUN_REPETITIONS && !timed_out && rx_error_total == 0u &&
        tx_error_total == 0u) {
        timed_out = true;
    }
    if (completed == RUN_REPETITIONS && !timed_out && rx_idle && tx_idle) {
        print_result(memory_domain, eof_mode, elapsed_us, completed, &accounting,
                     rx_done_total, rx_eof_total, rx_error_total, tx_eof_total,
                     tx_error_total, owner_mask_first, owner_mask_last, owner_mask_stable,
                     tx_owned_by_cpu_at_end, rx_idle, tx_idle, timed_out);
        rx_started = false;
    } else {
        gdma_dev_t *device = GDMA_LL_GET_HW(group_id);
        rx_idle = device != NULL &&
            gdma_ll_rx_is_desc_fsm_idle(device, (uint32_t)rx_channel_id);
        tx_idle = device != NULL &&
            gdma_ll_tx_is_desc_fsm_idle(device, (uint32_t)tx_channel_id);
        if (rx_idle && tx_idle && rx_list != NULL) {
            owner_mask_last = rx_owner_cpu_mask(rx_list);
            tx_owned_by_cpu_at_end = tx_owner_cpu(tx_list);
        }
        print_result(memory_domain, eof_mode, elapsed_us, completed, &accounting,
                     rx_done_total, rx_eof_total, rx_error_total, tx_eof_total,
                     tx_error_total, owner_mask_first, owner_mask_last, owner_mask_stable,
                     tx_owned_by_cpu_at_end, rx_idle, tx_idle, timed_out);
        if (rx_started && (!rx_idle || !tx_idle)) {
            fflush(stdout);
            esp_restart();
        }
    }

cleanup:
    if (rx_list != NULL) (void)gdma_del_link_list(rx_list);
    if (tx_list != NULL) (void)gdma_del_link_list(tx_list);
    if (rx_channel != NULL) (void)gdma_del_channel(rx_channel);
    if (tx_channel != NULL) (void)gdma_del_channel(tx_channel);
    free_destination();
    printf("DMPROBE {\"type\":\"complete\",\"memory_domain\":\"%s\",\"eof_mode\":\"%s\"}\n",
           memory_domain, eof_mode);
    return;

failed:
    print_error("setup_or_transfer", error);
    if (rx_started) {
        fflush(stdout);
        esp_restart();
    }
    goto cleanup;
}

static void version(void)
{
    printf("VERSION {\"revision\":\"%s\",\"profile\":\"esp32s3\"}\n", PROBE_PROFILE);
}

static void probe_info(void)
{
    const bool psram_ready = esp_psram_is_initialized();
    printf("PROBE {\"profile\":\"%s\",\"radio_initialized\":false,"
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
    puts("CAPS SAFEINFO GDMA_EOF_MEMORY_DOMAIN_V1");
    char line[64];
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
            puts("CAPS SAFEINFO GDMA_EOF_MEMORY_DOMAIN_V1");
        } else if (!strncmp(line, "PROBE?", 6)) {
            probe_info();
        } else if (!strncmp(line, "RUN SRAM NONFINAL", sizeof("RUN SRAM NONFINAL") - 1u)) {
            run_case(false, false);
        } else if (!strncmp(line, "RUN SRAM FINAL", sizeof("RUN SRAM FINAL") - 1u)) {
            run_case(false, true);
        } else if (!strncmp(line, "RUN PSRAM NONFINAL", sizeof("RUN PSRAM NONFINAL") - 1u)) {
            if (esp_psram_is_initialized()) run_case(true, false);
            else print_error("psram_not_initialized", ESP_ERR_NOT_SUPPORTED);
        } else if (!strncmp(line, "RUN PSRAM FINAL", sizeof("RUN PSRAM FINAL") - 1u)) {
            if (esp_psram_is_initialized()) run_case(true, true);
            else print_error("psram_not_initialized", ESP_ERR_NOT_SUPPORTED);
        } else {
            puts("ERR unsupported_command");
        }
    }
}
