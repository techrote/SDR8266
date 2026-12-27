/*
 * Radio-off ESP32-S3 experiment: can repeated AHB-GDMA M2M transfers be
 * completed by raw-status polling while the calling CPU masks interrupts?
 *
 * The data are deterministic synthetic bytes, not IQ or RF samples. This is
 * deliberately separate from the receiver and does not initialize Wi-Fi/PHY.
 */
#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_cache.h"
#include "esp_attr.h"
#include "esp_cpu.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_memory_utils.h"
#include "esp_psram.h"
#include "esp_private/esp_clk.h"
#include "esp_private/gdma.h"
#include "esp_private/gdma_link.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "hal/cache_hal.h"
#include "hal/cache_ll.h"
#include "hal/gdma_ll.h"
#include "soc/gdma_struct.h"
#include "xtensa/config/core.h"
#include "xtensa/xtruntime.h"

#define PROFILE "s3-spool-gdma-rawll-0.1.1"
#define FRAME_BYTES 1052u
#define FULL_FRAME_COUNT 1098u
#define FINAL_FRAME_BYTES 908u
#define FRAME_COUNT (FULL_FRAME_COUNT + 1u)
#define GROUP_FRAMES 8u
#define GROUP_BYTES (GROUP_FRAMES * FRAME_BYTES)
#define GROUP_COUNT (1096u / GROUP_FRAMES)
#define BATCH_FULL_FRAME_COUNT (GROUP_COUNT * GROUP_FRAMES)
#define TAIL_BYTES ((FULL_FRAME_COUNT - BATCH_FULL_FRAME_COUNT) * FRAME_BYTES + FINAL_FRAME_BYTES)
#define BATCH_BYTES ((size_t)BATCH_FULL_FRAME_COUNT * FRAME_BYTES)
#define DATA_BYTES ((size_t)FULL_FRAME_COUNT * FRAME_BYTES + FINAL_FRAME_BYTES)
#define GUARD_BYTES 32u
#define ALLOCATION_BYTES (((DATA_BYTES + 2u * GUARD_BYTES + 63u) / 64u) * 64u)
#define DESC_COUNT 3u
#define BURST_BYTES 32u
#define DESC_0_BYTES 4064u
#define DESC_1_BYTES 4064u
#define DESC_2_BYTES (GROUP_BYTES - DESC_0_BYTES - DESC_1_BYTES)
#define TRIAL_COUNT 12u
#define PATH_COUNT 2u
#define POLL_TIMEOUT_CYCLES 120000000u
#define STOP_TIMEOUT_CYCLES 2400000u
#define HEAD_GUARD 0xC3u
#define TAIL_GUARD 0x3Cu
#define FILL_BYTE 0xA5u

_Static_assert(GROUP_BYTES == 8416u && GROUP_COUNT == 137u, "unexpected group plan");
_Static_assert(BATCH_BYTES == 1152992u, "unexpected batched data extent");
_Static_assert(TAIL_BYTES == 3012u, "unexpected CPU tail");
_Static_assert(DATA_BYTES == 1156004u, "unexpected spool extent");
_Static_assert(DESC_0_BYTES <= 4095u && DESC_1_BYTES <= 4095u,
               "DMA descriptors must fit the AHB length field");
_Static_assert((DESC_0_BYTES % BURST_BYTES) == 0u &&
               (DESC_1_BYTES % BURST_BYTES) == 0u &&
               (DESC_2_BYTES % BURST_BYTES) == 0u,
               "descriptor boundaries must preserve 32-byte burst alignment");

typedef enum { PATH_CPU = 0, PATH_GDMA_POLL = 1 } path_t;

/* Byte-for-byte field layout mirror of ESP-IDF 5.5.5's file-local
 * gdma_link_list_item_t in components/esp_hw_support/dma/gdma_link.c.
 * dw0 mirrors its 12/12/4/1/1/1/1 bit fields on little-endian Xtensa. */
typedef struct {
    uint32_t dw0;
    void *buffer;
    void *next;
} raw_gdma_desc_t;
_Static_assert(sizeof(raw_gdma_desc_t) == 12u, "pinned AHB descriptor size");
_Static_assert(offsetof(raw_gdma_desc_t, dw0) == 0u, "pinned AHB control word offset");
_Static_assert(offsetof(raw_gdma_desc_t, buffer) == 4u, "pinned AHB buffer offset");
_Static_assert(offsetof(raw_gdma_desc_t, next) == 8u, "pinned AHB next offset");

#define RAW_DESC_SIZE_MASK 0x00000fffu
#define RAW_DESC_LENGTH_SHIFT 12u
#define RAW_DESC_SUC_EOF (1u << 30)
#define RAW_DESC_OWNER_DMA (1u << 31)
#define RAW_DESC_OWNER_MASK RAW_DESC_OWNER_DMA

typedef struct {
    uint32_t elapsed_cycles;
    uint32_t copy_elapsed_cycles;
    uint32_t cache_sync_before_cycles;
    uint32_t cache_sync_after_cycles;
    uint32_t max_transfer_cycles;
    uint32_t min_transfer_cycles;
    uint32_t transfer_count;
    uint32_t poll_iterations;
    uint32_t rx_eof_count;
    uint32_t rx_done_count;
    uint32_t rx_desc_empty_count;
    uint32_t tx_eof_count;
    uint32_t tx_done_count;
    uint32_t rx_error_count;
    uint32_t tx_error_count;
    uint32_t max_masked_cycles;
    uint32_t rx_status_first;
    uint32_t rx_status_last;
    uint32_t tx_status_first;
    uint32_t tx_status_last;
    uint32_t rx_owner_cpu_mask;
    uint32_t tx_owner_cpu_mask;
    uint32_t rx_eof_desc_address;
    uint32_t tx_eof_desc_address;
    uint32_t rx_eof_desc_expected;
    uint32_t tx_eof_desc_expected;
    uint32_t interrupt_level_max;
    bool rx_idle;
    bool tx_idle;
    bool integrity_ok;
    bool leading_guard_ok;
    bool trailing_guard_ok;
    uint32_t expected_crc32;
    uint32_t actual_crc32;
} result_t;

static DRAM_ATTR uint8_t fixture[FRAME_BYTES] __attribute__((aligned(64)));
static DRAM_ATTR uint8_t stage[GROUP_BYTES] __attribute__((aligned(64)));
static uint8_t *allocation;
static uint8_t *destination;
static uint32_t crc_table[256];
static uint32_t cpu_hz;

static const path_t path_orders[TRIAL_COUNT][PATH_COUNT] = {
    {PATH_CPU, PATH_GDMA_POLL}, {PATH_GDMA_POLL, PATH_CPU},
    {PATH_GDMA_POLL, PATH_CPU}, {PATH_CPU, PATH_GDMA_POLL},
    {PATH_CPU, PATH_GDMA_POLL}, {PATH_GDMA_POLL, PATH_CPU},
    {PATH_GDMA_POLL, PATH_CPU}, {PATH_CPU, PATH_GDMA_POLL},
    {PATH_CPU, PATH_GDMA_POLL}, {PATH_GDMA_POLL, PATH_CPU},
    {PATH_GDMA_POLL, PATH_CPU}, {PATH_CPU, PATH_GDMA_POLL},
};

static const char *path_name(path_t path)
{
    return path == PATH_CPU ? "cpu_memcpy_per_frame" : "ahb_gdma_burst32_rawll_manual_rearm";
}

static uint8_t fixture_byte(unsigned index)
{
    uint32_t value = 0x9E3779B9u ^ (index * 0x85EBCA6Bu);
    value ^= value >> 16;
    value *= 0x7FEB352Du;
    value ^= value >> 15;
    value *= 0x846CA68Bu;
    value ^= value >> 16;
    return (uint8_t)value;
}

static void init_fixture(void)
{
    for (unsigned i = 0; i < FRAME_BYTES; ++i) fixture[i] = fixture_byte(i);
    for (uint32_t i = 0; i < 256u; ++i) {
        uint32_t value = i;
        for (unsigned bit = 0; bit < 8u; ++bit) {
            const uint32_t mask = (uint32_t)-(int32_t)(value & 1u);
            value = (value >> 1) ^ (0xEDB88320u & mask);
        }
        crc_table[i] = value;
    }
}

static uint32_t crc32(const uint8_t *bytes, size_t length)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < length; ++i) {
        crc = crc_table[(crc ^ bytes[i]) & 0xFFu] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFFu;
}

static uint32_t expected_crc32(void)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < DATA_BYTES; ++i) {
        crc = crc_table[(crc ^ fixture[i % FRAME_BYTES]) & 0xFFu] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFFu;
}

static esp_err_t sync_external(void *address, size_t bytes, bool before_dma)
{
    const size_t line_size = cache_hal_get_cache_line_size(
        CACHE_LL_LEVEL_EXT_MEM, CACHE_TYPE_DATA);
    if (line_size == 0u) return ESP_OK;
    const int flags = before_dma
        ? (ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_INVALIDATE)
        : ESP_CACHE_MSYNC_FLAG_DIR_M2C;
    return esp_cache_msync(address, bytes, flags);
}

static void reset_destination(void)
{
    memset(allocation, FILL_BYTE, ALLOCATION_BYTES);
    memset(allocation, HEAD_GUARD, GUARD_BYTES);
    memset(destination + DATA_BYTES, TAIL_GUARD, GUARD_BYTES);
}

static bool make_segments(uint8_t *base, size_t length,
                          gdma_buffer_mount_config_t segments[DESC_COUNT],
                          size_t alignment)
{
    const size_t lengths[DESC_COUNT] = {DESC_0_BYTES, DESC_1_BYTES, DESC_2_BYTES};
    size_t offset = 0u;
    for (unsigned i = 0; i < DESC_COUNT; ++i) {
        if ((offset + lengths[i]) > length) return false;
        segments[i] = (gdma_buffer_mount_config_t){
            .buffer = base + offset,
            .buffer_alignment = alignment,
            .length = lengths[i],
            .flags = {
                .mark_eof = (i == DESC_COUNT - 1u),
                .mark_final = (i == DESC_COUNT - 1u)
                    ? GDMA_FINAL_LINK_TO_NULL : GDMA_FINAL_LINK_TO_DEFAULT,
            },
        };
        offset += lengths[i];
    }
    return offset == GROUP_BYTES;
}

IRAM_ATTR static bool raw_rearm_descriptors(uintptr_t tx_head,
                                           uintptr_t rx_head,
                                           uint8_t *source,
                                           uint8_t *destination_base,
                                           size_t source_alignment,
                                           size_t destination_alignment)
{
    if (!source_alignment || !destination_alignment) return false;
    if ((source_alignment & (source_alignment - 1u)) != 0u ||
        (destination_alignment & (destination_alignment - 1u)) != 0u) return false;
    size_t offset = 0u;
    volatile raw_gdma_desc_t *tx_desc = (volatile raw_gdma_desc_t *)tx_head;
    volatile raw_gdma_desc_t *rx_desc = (volatile raw_gdma_desc_t *)rx_head;
    for (unsigned i = 0; i < DESC_COUNT; ++i) {
        const size_t length = i == 0u ? DESC_0_BYTES : i == 1u ? DESC_1_BYTES : DESC_2_BYTES;
        uint8_t *tx_buffer = source + offset;
        uint8_t *rx_buffer = destination_base + offset;
        if (length > RAW_DESC_SIZE_MASK || (length & (BURST_BYTES - 1u)) != 0u ||
            ((uintptr_t)tx_buffer & (source_alignment - 1u)) != 0u ||
            ((uintptr_t)rx_buffer & (destination_alignment - 1u)) != 0u) {
            return false;
        }
        const uint32_t eof = i == DESC_COUNT - 1u ? RAW_DESC_SUC_EOF : 0u;
        const uint32_t dw0 = (uint32_t)length |
            ((uint32_t)length << RAW_DESC_LENGTH_SHIFT) | eof | RAW_DESC_OWNER_DMA;
        tx_desc[i].buffer = tx_buffer;
        tx_desc[i].dw0 = dw0;
        rx_desc[i].buffer = rx_buffer;
        rx_desc[i].dw0 = dw0;
        offset += length;
    }
    if (offset != GROUP_BYTES) return false;
    __asm__ __volatile__("memw" ::: "memory");
    return true;
}

IRAM_ATTR static uint32_t raw_owner_cpu_mask(uintptr_t head)
{
    uint32_t result = 0u;
    const volatile raw_gdma_desc_t *descriptors = (const volatile raw_gdma_desc_t *)head;
    for (unsigned i = 0; i < DESC_COUNT; ++i) {
        if ((descriptors[i].dw0 & RAW_DESC_OWNER_MASK) == 0u) result |= 1u << i;
    }
    return result;
}

IRAM_ATTR static bool wait_rawll_transfer(gdma_dev_t *dev,
                                         int tx_id,
                                         int rx_id,
                                         uintptr_t tx_head,
                                         uintptr_t rx_head,
                                         result_t *result)
{
    const uint32_t rx_errors = GDMA_LL_EVENT_RX_ERR_EOF | GDMA_LL_EVENT_RX_DESC_ERROR |
        GDMA_LL_EVENT_RX_L1_FIFO_UDF | GDMA_LL_EVENT_RX_L1_FIFO_OVF | GDMA_LL_EVENT_RX_L3_FIFO_UDF |
        GDMA_LL_EVENT_RX_L3_FIFO_OVF;
    const uint32_t tx_errors = GDMA_LL_EVENT_TX_DESC_ERROR | GDMA_LL_EVENT_TX_L1_FIFO_UDF |
        GDMA_LL_EVENT_TX_L1_FIFO_OVF | GDMA_LL_EVENT_TX_L3_FIFO_UDF |
        GDMA_LL_EVENT_TX_L3_FIFO_OVF;

    gdma_ll_rx_clear_interrupt_status(dev, (uint32_t)rx_id, GDMA_LL_RX_EVENT_MASK);
    gdma_ll_tx_clear_interrupt_status(dev, (uint32_t)tx_id, GDMA_LL_TX_EVENT_MASK);
    const uint32_t started = esp_cpu_get_cycle_count();
    gdma_ll_rx_set_desc_addr(dev, (uint32_t)rx_id, (uint32_t)rx_head);
    gdma_ll_tx_set_desc_addr(dev, (uint32_t)tx_id, (uint32_t)tx_head);
    __asm__ __volatile__("memw" ::: "memory");
    gdma_ll_rx_start(dev, (uint32_t)rx_id);
    gdma_ll_tx_start(dev, (uint32_t)tx_id);

    uint32_t rx_status = 0u;
    uint32_t tx_status = 0u;
    uint32_t polls = 0u;
    bool completed = false;
    while ((uint32_t)(esp_cpu_get_cycle_count() - started) < POLL_TIMEOUT_CYCLES) {
        rx_status = gdma_ll_rx_get_interrupt_status(dev, (uint32_t)rx_id, true);
        tx_status = gdma_ll_tx_get_interrupt_status(dev, (uint32_t)tx_id, true);
        ++polls;
        if ((rx_status & rx_errors) != 0u || (tx_status & tx_errors) != 0u) break;
        const bool rx_done = (rx_status & GDMA_LL_EVENT_RX_DONE) != 0u;
        const bool rx_eof = (rx_status & GDMA_LL_EVENT_RX_SUC_EOF) != 0u;
        const bool tx_done = (tx_status & GDMA_LL_EVENT_TX_DONE) != 0u;
        const bool tx_eof = (tx_status & GDMA_LL_EVENT_TX_EOF) != 0u;
        if (rx_done && rx_eof && tx_done && tx_eof &&
            gdma_ll_rx_is_desc_fsm_idle(dev, (uint32_t)rx_id) &&
            gdma_ll_tx_is_desc_fsm_idle(dev, (uint32_t)tx_id)) {
            completed = true;
            break;
        }
    }
    if (!completed) {
        gdma_ll_rx_stop(dev, (uint32_t)rx_id);
        gdma_ll_tx_stop(dev, (uint32_t)tx_id);
        __asm__ __volatile__("memw" ::: "memory");
        const uint32_t stop_started = esp_cpu_get_cycle_count();
        while ((uint32_t)(esp_cpu_get_cycle_count() - stop_started) < STOP_TIMEOUT_CYCLES) {
            if (gdma_ll_rx_is_desc_fsm_idle(dev, (uint32_t)rx_id) &&
                gdma_ll_tx_is_desc_fsm_idle(dev, (uint32_t)tx_id)) break;
        }
    }
    const uint32_t elapsed = esp_cpu_get_cycle_count() - started;
    result->copy_elapsed_cycles += elapsed;
    result->poll_iterations += polls;
    result->rx_status_last = rx_status;
    result->tx_status_last = tx_status;
    if (result->transfer_count == 0u) {
        result->rx_status_first = rx_status;
        result->tx_status_first = tx_status;
        result->min_transfer_cycles = elapsed;
    } else if (elapsed < result->min_transfer_cycles) {
        result->min_transfer_cycles = elapsed;
    }
    if (elapsed > result->max_transfer_cycles) result->max_transfer_cycles = elapsed;
    if ((rx_status & GDMA_LL_EVENT_RX_DONE) != 0u) ++result->rx_done_count;
    if ((rx_status & GDMA_LL_EVENT_RX_SUC_EOF) != 0u) ++result->rx_eof_count;
    if ((rx_status & GDMA_LL_EVENT_RX_DESC_EMPTY) != 0u) ++result->rx_desc_empty_count;
    if ((tx_status & GDMA_LL_EVENT_TX_DONE) != 0u) ++result->tx_done_count;
    if ((tx_status & GDMA_LL_EVENT_TX_EOF) != 0u) ++result->tx_eof_count;
    if ((rx_status & rx_errors) != 0u) ++result->rx_error_count;
    if ((tx_status & tx_errors) != 0u) ++result->tx_error_count;
    ++result->transfer_count;
    result->rx_idle = gdma_ll_rx_is_desc_fsm_idle(dev, (uint32_t)rx_id);
    result->tx_idle = gdma_ll_tx_is_desc_fsm_idle(dev, (uint32_t)tx_id);
    result->rx_owner_cpu_mask = raw_owner_cpu_mask(rx_head);
    result->tx_owner_cpu_mask = raw_owner_cpu_mask(tx_head);
    result->rx_eof_desc_address = gdma_ll_rx_get_success_eof_desc_addr(dev, (uint32_t)rx_id);
    result->tx_eof_desc_address = gdma_ll_tx_get_eof_desc_addr(dev, (uint32_t)tx_id);
    result->rx_eof_desc_expected = (uint32_t)(rx_head + (DESC_COUNT - 1u) * sizeof(raw_gdma_desc_t));
    result->tx_eof_desc_expected = (uint32_t)(tx_head + (DESC_COUNT - 1u) * sizeof(raw_gdma_desc_t));
    return completed && result->rx_idle && result->tx_idle &&
           result->rx_owner_cpu_mask == ((1u << DESC_COUNT) - 1u) &&
           result->tx_owner_cpu_mask == ((1u << DESC_COUNT) - 1u) &&
           result->rx_eof_desc_address == result->rx_eof_desc_expected &&
           result->tx_eof_desc_address == result->tx_eof_desc_expected;
}

static bool run_gdma_polled(gdma_channel_handle_t tx,
                            gdma_channel_handle_t rx,
                            gdma_link_list_handle_t tx_list,
                            gdma_link_list_handle_t rx_list,
                            gdma_dev_t *dev,
                            int tx_id,
                            int rx_id,
                            size_t tx_alignment,
                            size_t rx_alignment,
                            result_t *result)
{
    const uint32_t whole_start = esp_cpu_get_cycle_count();
    bool ok = true;
    gdma_buffer_mount_config_t tx_segments[DESC_COUNT];
    gdma_buffer_mount_config_t rx_segments[DESC_COUNT];

    /* Establish the pinned descriptor chain and buffer lengths before the
     * test. Later transfers rewrite only the fixed ABI fields in IRAM. */
    if (!make_segments(stage, GROUP_BYTES, tx_segments, tx_alignment) ||
        !make_segments(destination, GROUP_BYTES, rx_segments, rx_alignment) ||
        gdma_link_mount_buffers(tx_list, 0, tx_segments, DESC_COUNT, NULL) != ESP_OK ||
        gdma_link_mount_buffers(rx_list, 0, rx_segments, DESC_COUNT, NULL) != ESP_OK) {
        return false;
    }
    for (unsigned i = 0; i < DESC_COUNT; ++i) {
        if (gdma_link_set_owner(tx_list, (int)i, GDMA_LLI_OWNER_CPU) != ESP_OK ||
            gdma_link_set_owner(rx_list, (int)i, GDMA_LLI_OWNER_CPU) != ESP_OK) {
            return false;
        }
    }
    const uintptr_t tx_head = gdma_link_get_head_addr(tx_list);
    const uintptr_t rx_head = gdma_link_get_head_addr(rx_list);
    if (!tx_head || !rx_head ||
        !esp_ptr_internal((const void *)tx_head) || !esp_ptr_internal((const void *)rx_head)) {
        return false;
    }
    (void)tx;
    (void)rx;

    /* Bound each capture-like critical interval independently. */
    result->interrupt_level_max = XCHAL_EXCM_LEVEL;
    for (unsigned group = 0; group < GROUP_COUNT && ok; ++group) {
        for (unsigned frame = 0; frame < GROUP_FRAMES; ++frame) {
            memcpy(stage + ((size_t)frame * FRAME_BYTES), fixture, FRAME_BYTES);
        }
        const unsigned old_level = XTOS_SET_INTLEVEL(XCHAL_EXCM_LEVEL);
        const uint32_t masked_start = esp_cpu_get_cycle_count();
        const size_t destination_offset = (size_t)group * GROUP_BYTES;
        ok = raw_rearm_descriptors(tx_head, rx_head, stage,
                                   destination + destination_offset,
                                   tx_alignment, rx_alignment) &&
             wait_rawll_transfer(dev, tx_id, rx_id, tx_head, rx_head, result);
        const uint32_t masked_cycles = esp_cpu_get_cycle_count() - masked_start;
        if (masked_cycles > result->max_masked_cycles) result->max_masked_cycles = masked_cycles;
        XTOS_RESTORE_INTLEVEL(old_level);
        if (!ok) break;
        if (result->rx_owner_cpu_mask != ((1u << DESC_COUNT) - 1u) ||
            result->tx_owner_cpu_mask != ((1u << DESC_COUNT) - 1u)) {
            ok = false;
            break;
        }
    }
    result->elapsed_cycles = esp_cpu_get_cycle_count() - whole_start;
    if (!ok) {
        puts("GDRAWLL {\"type\":\"fatal\",\"where\":\"masked_rawll_transfer\",\"recovery\":\"reset_required\"}");
        fflush(stdout);
        esp_restart();
    }
    return ok;
}

static bool verify_result(result_t *result)
{
    result->expected_crc32 = expected_crc32();
    result->actual_crc32 = crc32(destination, DATA_BYTES);
    result->leading_guard_ok = true;
    result->trailing_guard_ok = true;
    for (unsigned i = 0; i < GUARD_BYTES; ++i) {
        if (allocation[i] != HEAD_GUARD) result->leading_guard_ok = false;
        if (destination[DATA_BYTES + i] != TAIL_GUARD) result->trailing_guard_ok = false;
    }
    bool bytes_ok = true;
    for (size_t i = 0; i < DATA_BYTES; ++i) {
        if (destination[i] != fixture[i % FRAME_BYTES]) {
            bytes_ok = false;
            break;
        }
    }
    result->integrity_ok = bytes_ok && result->actual_crc32 == result->expected_crc32 &&
        result->leading_guard_ok && result->trailing_guard_ok;
    return result->integrity_ok;
}

static bool configure_dma(gdma_channel_handle_t *tx,
                          gdma_channel_handle_t *rx,
                          gdma_link_list_handle_t *tx_list,
                          gdma_link_list_handle_t *rx_list,
                          int *tx_group,
                          int *tx_id,
                          int *rx_group,
                          int *rx_id,
                          size_t *tx_alignment,
                          size_t *rx_alignment)
{
    esp_err_t err;
    gdma_channel_alloc_config_t tx_alloc = {
        .direction = GDMA_CHANNEL_DIRECTION_TX,
        .flags.reserve_sibling = true,
    };
    gdma_channel_alloc_config_t rx_alloc = {
        .direction = GDMA_CHANNEL_DIRECTION_RX,
        .sibling_chan = *tx,
    };
    if ((err = gdma_new_ahb_channel(&tx_alloc, tx)) != ESP_OK) goto failed;
    rx_alloc.sibling_chan = *tx;
    if ((err = gdma_new_ahb_channel(&rx_alloc, rx)) != ESP_OK) goto failed;

    const gdma_transfer_config_t transfer = {
        .max_data_burst_size = BURST_BYTES,
        .access_ext_mem = true,
    };
    if ((err = gdma_config_transfer(*tx, &transfer)) != ESP_OK ||
        (err = gdma_config_transfer(*rx, &transfer)) != ESP_OK) goto failed;
    const gdma_strategy_config_t strategy = {
        .owner_check = true,
        .auto_update_desc = true,
        .eof_till_data_popped = true,
    };
    if ((err = gdma_apply_strategy(*tx, &strategy)) != ESP_OK ||
        (err = gdma_apply_strategy(*rx, &strategy)) != ESP_OK) goto failed;

    uint32_t trigger_mask = 0u;
    if ((err = gdma_get_free_m2m_trig_id_mask(*tx, &trigger_mask)) != ESP_OK ||
        trigger_mask == 0u) goto failed;
    gdma_trigger_t trigger = GDMA_MAKE_TRIGGER(GDMA_TRIG_PERIPH_M2M, 0);
    trigger.instance_id = (uint32_t)__builtin_ctz(trigger_mask);
    if ((err = gdma_connect(*tx, trigger)) != ESP_OK ||
        (err = gdma_connect(*rx, trigger)) != ESP_OK) goto failed;

    const gdma_link_list_config_t list_cfg = {
        .item_alignment = GDMA_LL_AHB_DESC_ALIGNMENT,
        .num_items = DESC_COUNT,
        .flags = {.check_owner = true},
    };
    if ((err = gdma_new_link_list(&list_cfg, tx_list)) != ESP_OK ||
        (err = gdma_new_link_list(&list_cfg, rx_list)) != ESP_OK) goto failed;
    size_t tx_internal_alignment = 0u;
    size_t rx_internal_alignment = 0u;
    size_t rx_external_alignment = 0u;
    if ((err = gdma_get_alignment_constraints(*tx, &tx_internal_alignment, NULL)) != ESP_OK ||
        (err = gdma_get_alignment_constraints(*rx, &rx_internal_alignment,
                                              &rx_external_alignment)) != ESP_OK) goto failed;
    (void)rx_internal_alignment;
    if (tx_internal_alignment == 0u || rx_external_alignment == 0u ||
        (((uintptr_t)stage & (tx_internal_alignment - 1u)) != 0u) ||
        (((uintptr_t)destination & (rx_external_alignment - 1u)) != 0u)) {
        err = ESP_ERR_INVALID_ARG;
        goto failed;
    }
    if ((err = gdma_get_group_channel_id(*tx, tx_group, tx_id)) != ESP_OK ||
        (err = gdma_get_group_channel_id(*rx, rx_group, rx_id)) != ESP_OK) goto failed;
    if (*tx_group != *rx_group || GDMA_LL_GET_HW(*rx_group) == NULL) {
        err = ESP_ERR_INVALID_ARG;
        goto failed;
    }

    gdma_dev_t *dev = GDMA_LL_GET_HW(*rx_group);
    gdma_ll_rx_enable_interrupt(dev, (uint32_t)*rx_id, GDMA_LL_RX_EVENT_MASK, false);
    gdma_ll_tx_enable_interrupt(dev, (uint32_t)*tx_id, GDMA_LL_TX_EVENT_MASK, false);
    gdma_ll_rx_clear_interrupt_status(dev, (uint32_t)*rx_id, GDMA_LL_RX_EVENT_MASK);
    gdma_ll_tx_clear_interrupt_status(dev, (uint32_t)*tx_id, GDMA_LL_TX_EVENT_MASK);
    *tx_alignment = tx_internal_alignment;
    *rx_alignment = rx_external_alignment;
    return true;

failed:
    printf("GDRAWLL {\"type\":\"error\",\"where\":\"configure_dma\",\"error\":%d,\"name\":\"%s\"}\n",
           (int)err, esp_err_to_name(err));
    return false;
}

static void release_dma(gdma_channel_handle_t tx,
                        gdma_channel_handle_t rx,
                        gdma_link_list_handle_t tx_list,
                        gdma_link_list_handle_t rx_list)
{
    if (rx_list != NULL) (void)gdma_del_link_list(rx_list);
    if (tx_list != NULL) (void)gdma_del_link_list(tx_list);
    if (rx != NULL) (void)gdma_del_channel(rx);
    if (tx != NULL) (void)gdma_del_channel(tx);
}

static void print_result(unsigned trial, unsigned order, path_t path,
                         const result_t *r, bool ok, int64_t elapsed_us)
{
    const uint64_t goodput = elapsed_us > 0
        ? ((uint64_t)DATA_BYTES * 1000000ull) / (uint64_t)elapsed_us : 0u;
    const uint64_t copy_goodput = r->copy_elapsed_cycles > 0u
        ? ((uint64_t)DATA_BYTES * cpu_hz) / r->copy_elapsed_cycles : 0u;
    printf("GDRAWLL {\"type\":\"path_result\",\"profile\":\"%s\",\"trial\":%u,\"order\":%u,"
           "\"path\":\"%s\",\"bytes\":%u,\"elapsed_us\":%" PRId64 ",\"goodput_bytes_s\":%" PRIu64 ","
           "\"copy_goodput_bytes_s\":%" PRIu64 ","
           "\"elapsed_cycles\":%" PRIu32 ",\"copy_elapsed_cycles\":%" PRIu32 ","
           "\"cache_sync_before_cycles\":%" PRIu32 ",\"cache_sync_after_cycles\":%" PRIu32 ","
           "\"max_masked_cycles\":%" PRIu32 ",\"cpu_hz\":%" PRIu32 ",\"interrupts_masked\":true,"
           "\"interrupt_level\":%" PRIu32 ",\"transfers\":%" PRIu32 ",\"poll_iterations\":%" PRIu32 ","
           "\"transfer_cycles_min\":%" PRIu32 ",\"transfer_cycles_max\":%" PRIu32 ","
           "\"rx_eof\":%" PRIu32 ",\"rx_done\":%" PRIu32 ",\"rx_desc_empty\":%" PRIu32 ",\"tx_eof\":%" PRIu32 ",\"tx_done\":%" PRIu32 ","
           "\"rx_errors\":%" PRIu32 ",\"tx_errors\":%" PRIu32 ","
           "\"rx_status_first\":\"%08" PRIX32 "\",\"rx_status_last\":\"%08" PRIX32 "\","
           "\"tx_status_first\":\"%08" PRIX32 "\",\"tx_status_last\":\"%08" PRIX32 "\","
            "\"rx_idle\":%s,\"tx_idle\":%s,\"rx_owner_cpu_mask\":%" PRIu32 ",\"tx_owner_cpu_mask\":%" PRIu32 ","
            "\"rx_eof_desc_address\":\"%08" PRIX32 "\",\"rx_eof_desc_expected\":\"%08" PRIX32 "\","
            "\"tx_eof_desc_address\":\"%08" PRIX32 "\",\"tx_eof_desc_expected\":\"%08" PRIX32 "\","
           "\"expected_crc32\":\"%08" PRIX32 "\",\"actual_crc32\":\"%08" PRIX32 "\","
           "\"leading_guard_ok\":%s,\"trailing_guard_ok\":%s,\"integrity_ok\":%s,\"result\":\"%s\","
           "\"radio_initialized\":false}\n",
           PROFILE, trial, order, path_name(path), (unsigned)DATA_BYTES, elapsed_us, goodput, copy_goodput,
           r->elapsed_cycles, r->copy_elapsed_cycles, r->cache_sync_before_cycles,
           r->cache_sync_after_cycles, r->max_masked_cycles, cpu_hz, r->interrupt_level_max, r->transfer_count,
           r->poll_iterations, r->min_transfer_cycles, r->max_transfer_cycles,
           r->rx_eof_count, r->rx_done_count, r->rx_desc_empty_count, r->tx_eof_count, r->tx_done_count,
           r->rx_error_count, r->tx_error_count, r->rx_status_first, r->rx_status_last,
           r->tx_status_first, r->tx_status_last,
           r->rx_idle ? "true" : "false", r->tx_idle ? "true" : "false",
            r->rx_owner_cpu_mask, r->tx_owner_cpu_mask,
            r->rx_eof_desc_address, r->rx_eof_desc_expected,
            r->tx_eof_desc_address, r->tx_eof_desc_expected,
            r->expected_crc32, r->actual_crc32,
           r->leading_guard_ok ? "true" : "false", r->trailing_guard_ok ? "true" : "false",
           r->integrity_ok ? "true" : "false", ok ? "PASS" : "FAIL");
}

static bool run_one_path(unsigned trial, unsigned order, path_t path,
                         gdma_channel_handle_t tx,
                         gdma_channel_handle_t rx,
                         gdma_link_list_handle_t tx_list,
                         gdma_link_list_handle_t rx_list,
                         gdma_dev_t *dev,
                         int tx_id,
                         int rx_id,
                         size_t tx_alignment,
                         size_t rx_alignment)
{
    reset_destination();
    result_t result = {0};
    if (path == PATH_CPU) {
        const unsigned old_level = XTOS_SET_INTLEVEL(XCHAL_EXCM_LEVEL);
        result.interrupt_level_max = XCHAL_EXCM_LEVEL;
        const uint32_t start = esp_cpu_get_cycle_count();
        for (unsigned frame = 0; frame < FULL_FRAME_COUNT; ++frame) {
            memcpy(destination + ((size_t)frame * FRAME_BYTES), fixture, FRAME_BYTES);
        }
        memcpy(destination + ((size_t)FULL_FRAME_COUNT * FRAME_BYTES), fixture, FINAL_FRAME_BYTES);
        result.elapsed_cycles = esp_cpu_get_cycle_count() - start;
        result.copy_elapsed_cycles = result.elapsed_cycles;
        result.max_masked_cycles = result.elapsed_cycles;
        XTOS_RESTORE_INTLEVEL(old_level);
    } else {
        const uint32_t sync_before_start = esp_cpu_get_cycle_count();
        if (sync_external(allocation, ALLOCATION_BYTES, true) != ESP_OK) {
            puts("GDRAWLL {\"type\":\"error\",\"where\":\"pre_dma_cache_sync\"}");
            return false;
        }
        result.cache_sync_before_cycles = esp_cpu_get_cycle_count() - sync_before_start;
        if (!run_gdma_polled(tx, rx, tx_list, rx_list, dev, tx_id, rx_id,
                             tx_alignment, rx_alignment, &result)) return false;
        result.copy_elapsed_cycles = result.elapsed_cycles;
        const uint32_t sync_after_start = esp_cpu_get_cycle_count();
        if (sync_external(allocation, ALLOCATION_BYTES, false) != ESP_OK) {
            puts("GDRAWLL {\"type\":\"error\",\"where\":\"post_dma_cache_sync\"}");
            return false;
        }
        result.cache_sync_after_cycles = esp_cpu_get_cycle_count() - sync_after_start;
        const unsigned old_level = XTOS_SET_INTLEVEL(XCHAL_EXCM_LEVEL);
        result.interrupt_level_max = XCHAL_EXCM_LEVEL;
        const uint32_t tail_start = esp_cpu_get_cycle_count();
        memcpy(destination + BATCH_BYTES, fixture, FRAME_BYTES);
        memcpy(destination + BATCH_BYTES + FRAME_BYTES, fixture, FRAME_BYTES);
        memcpy(destination + BATCH_BYTES + (2u * FRAME_BYTES), fixture, FINAL_FRAME_BYTES);
        const uint32_t tail_cycles = esp_cpu_get_cycle_count() - tail_start;
        result.copy_elapsed_cycles += tail_cycles;
        if (tail_cycles > result.max_masked_cycles) result.max_masked_cycles = tail_cycles;
        XTOS_RESTORE_INTLEVEL(old_level);
        result.elapsed_cycles = result.copy_elapsed_cycles + result.cache_sync_before_cycles +
            result.cache_sync_after_cycles;
    }
    result.rx_idle = path == PATH_GDMA_POLL ? result.rx_idle : true;
    result.tx_idle = path == PATH_GDMA_POLL ? result.tx_idle : true;
    const bool integrity = verify_result(&result);
    result.integrity_ok = integrity;
    const int64_t elapsed_us = result.elapsed_cycles > 0u
        ? ((int64_t)result.elapsed_cycles * 1000000ll) / (int64_t)cpu_hz : 0;
    print_result(trial, order, path, &result, integrity, elapsed_us);
    return integrity;
}

static bool run_campaign(void)
{
    if (!esp_psram_is_initialized() || esp_psram_get_size() < (2u * 1024u * 1024u)) {
        puts("GDRAWLL {\"type\":\"error\",\"where\":\"psram_admission\",\"radio_initialized\":false}");
        return false;
    }
    if (!esp_ptr_internal(fixture) || !esp_ptr_internal(stage) ||
        (((uintptr_t)fixture & 63u) != 0u) || (((uintptr_t)stage & 63u) != 0u)) {
        puts("GDRAWLL {\"type\":\"error\",\"where\":\"internal_alignment\",\"radio_initialized\":false}");
        return false;
    }
    allocation = heap_caps_aligned_alloc(64u, ALLOCATION_BYTES,
                                         MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (allocation == NULL || !esp_ptr_external_ram(allocation)) {
        puts("GDRAWLL {\"type\":\"error\",\"where\":\"psram_allocation\",\"radio_initialized\":false}");
        return false;
    }
    destination = allocation + GUARD_BYTES;
    if ((((uintptr_t)destination & (BURST_BYTES - 1u)) != 0u) ||
        heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT) < (256u * 1024u)) {
        free(allocation);
        allocation = NULL;
        destination = NULL;
        puts("GDRAWLL {\"type\":\"error\",\"where\":\"psram_alignment_or_margin\",\"radio_initialized\":false}");
        return false;
    }

    gdma_channel_handle_t tx = NULL;
    gdma_channel_handle_t rx = NULL;
    gdma_link_list_handle_t tx_list = NULL;
    gdma_link_list_handle_t rx_list = NULL;
    int tx_group = -1, tx_id = -1, rx_group = -1, rx_id = -1;
    size_t tx_alignment = 0u, rx_alignment = 0u;
    const bool configured = configure_dma(&tx, &rx, &tx_list, &rx_list,
        &tx_group, &tx_id, &rx_group, &rx_id, &tx_alignment, &rx_alignment);
    if (!configured) {
        release_dma(tx, rx, tx_list, rx_list);
        free(allocation);
        allocation = NULL;
        destination = NULL;
        return false;
    }
    gdma_dev_t *dev = GDMA_LL_GET_HW(rx_group);
    const uint32_t rx_interrupt_enable_mask = dev->channel[rx_id].in.int_ena.val;
    const uint32_t tx_interrupt_enable_mask = dev->channel[tx_id].out.int_ena.val;
    if (rx_interrupt_enable_mask != 0u || tx_interrupt_enable_mask != 0u) {
        puts("GDRAWLL {\"type\":\"error\",\"where\":\"gdma_interrupt_mask_check\",\"radio_initialized\":false}");
        release_dma(tx, rx, tx_list, rx_list);
        free(allocation);
        allocation = NULL;
        destination = NULL;
        return false;
    }
    cpu_hz = esp_clk_cpu_freq();
    const uint32_t expected = expected_crc32();
    printf("GDRAWLL {\"type\":\"campaign_start\",\"profile\":\"%s\",\"radio_initialized\":false,"
           "\"psram_bytes\":%u,\"cpu_hz\":%" PRIu32 ",\"data_bytes\":%u,\"frame_bytes\":%u,"
           "\"groups\":%u,\"group_bytes\":%u,\"tail_bytes\":%u,\"trials\":%u,"
           "\"rx_channel\":%d,\"tx_channel\":%d,\"interrupt_handlers_installed\":false,"
           "\"gdma_interrupt_masks_zero\":true,\"rx_interrupt_enable_mask\":\"%08" PRIX32 "\","
           "\"tx_interrupt_enable_mask\":\"%08" PRIX32 "\",\"poll_timeout_cycles\":%u,"
           "\"rx_desc_empty_terminal_expected\":true,\"expected_crc32\":\"%08" PRIX32 "\","
           "\"allocation_aligned64\":true,\"destination_aligned32\":true}\n",
           PROFILE, (unsigned)esp_psram_get_size(), cpu_hz, (unsigned)DATA_BYTES,
           FRAME_BYTES, GROUP_COUNT, GROUP_BYTES, TAIL_BYTES, TRIAL_COUNT,
           rx_id, tx_id, rx_interrupt_enable_mask, tx_interrupt_enable_mask,
           POLL_TIMEOUT_CYCLES, expected);
    fflush(stdout);

    bool all_ok = true;
    uint32_t rows = 0u;
    for (unsigned trial = 0; trial < TRIAL_COUNT && all_ok; ++trial) {
        for (unsigned order = 0; order < PATH_COUNT && all_ok; ++order) {
            const path_t path = path_orders[trial][order];
            all_ok = run_one_path(trial + 1u, order, path, tx, rx, tx_list, rx_list,
                                  dev, tx_id, rx_id, tx_alignment, rx_alignment);
            ++rows;
            /* The benchmark rows are intentionally long. Let IDLE0 run once
             * between rows so the task watchdog is serviced; this is outside
             * every measured and interrupt-masked interval. */
            if (all_ok) vTaskDelay(1);
        }
    }
    printf("GDRAWLL {\"type\":\"campaign_complete\",\"profile\":\"%s\",\"radio_initialized\":false,"
           "\"trials\":%u,\"path_rows\":%" PRIu32 ",\"result\":\"%s\"}\n",
           PROFILE, TRIAL_COUNT, rows, all_ok && rows == (TRIAL_COUNT * PATH_COUNT) ? "PASS" : "FAIL");
    fflush(stdout);
    release_dma(tx, rx, tx_list, rx_list);
    free(allocation);
    allocation = NULL;
    destination = NULL;
    return all_ok && rows == (TRIAL_COUNT * PATH_COUNT);
}

static void print_ready(void)
{
    printf("GDRAWLL {\"type\":\"ready\",\"profile\":\"%s\",\"radio_initialized\":false,"
           "\"psram_initialized\":%s,\"psram_bytes\":%u,\"cpu_hz\":%u,\"command\":\"RUN\"}\n",
           PROFILE, esp_psram_is_initialized() ? "true" : "false",
           esp_psram_is_initialized() ? (unsigned)esp_psram_get_size() : 0u,
           esp_clk_cpu_freq());
}

static void print_safeinfo(void)
{
    puts("SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx=not-applicable tx=not-present");
}

void app_main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    init_fixture();
    print_safeinfo();
    print_ready();
    puts("GDRAWLL waiting for explicit RUN; no benchmark starts at boot");
    char line[32];
    while (true) {
        if (fgets(line, sizeof(line), stdin) == NULL) {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (strncmp(line, "RUN", 3u) == 0) {
            const bool result = run_campaign();
            printf("GDRAWLL {\"type\":\"idle\",\"result\":\"%s\"}\n",
                   result ? "PASS" : "FAIL");
            print_ready();
        } else if (strncmp(line, "INFO?", 5u) == 0) {
            print_safeinfo();
            print_ready();
        } else {
            puts("GDRAWLL command_error expected=RUN_or_INFO");
        }
    }
}
