/*
 * Radio-off, internal-SRAM ESP32-S3 GDMA long-chain descriptor EOF probe.
 *
 * This specimen uses only the AHB GDMA memory-to-memory trigger. It does not
 * initialize Wi-Fi/PHY, PSRAM, NVS, or any RF path. The receive chain consists
 * of sixteen known 3072-byte descriptors. NONFINAL marks descriptor 1 as EOF
 * and leaves fourteen later descriptors in the chain; FINAL marks descriptor
 * 15 as both EOF and terminal. Callback-time MMIO values are observations
 * taken after event dispatch begins, not atomic snapshots of the EOF edge.
 */
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "esp_attr.h"
#include "esp_cpu.h"
#include "esp_err.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_private/gdma.h"
#include "esp_private/gdma_link.h"
#include "hal/gdma_ll.h"
#include "soc/gdma_struct.h"

#define PROBE_PROFILE "s3-gdma-eof-cycle-cost-0.1.0"
#define RX_DESC_COUNT 16
#define RX_DESC_BYTES 3072
#define TRANSFER_BYTES (RX_DESC_COUNT * RX_DESC_BYTES)
#define FULL_RX_OWNER_MASK ((1u << RX_DESC_COUNT) - 1u)
#define RUN_TIMEOUT_MS 3000

typedef struct {
    volatile uint32_t ordinal;
    volatile uint32_t raw_status;
    volatile uint32_t masked_status;
    volatile uint32_t in_state;
    volatile uint32_t in_success_eof_desc;
    volatile uint32_t in_current_desc;
    volatile uint32_t in_previous_desc;
    volatile uint32_t in_second_previous_desc;
} rx_done_snapshot_t;

typedef struct {
    volatile uint32_t rx_done_count;
    volatile uint32_t rx_eof_count;
    volatile uint32_t rx_error_count;
    volatile uint32_t tx_eof_count;
    volatile uint32_t event_valid;
    volatile uint32_t event_desc;
    volatile uint32_t event_raw_status;
    volatile uint32_t event_masked_status;
    volatile uint32_t event_state;
    volatile uint32_t event_success_eof_desc;
    volatile uint32_t event_current_desc;
    volatile uint32_t event_previous_desc;
    volatile uint32_t event_second_previous_desc;
    volatile uint32_t event_normal_eof;
    volatile uint32_t event_abnormal_eof;
    volatile uint32_t observer_enabled;
    volatile uint32_t rx_done_snapshot_count;
    volatile uint32_t rx_done_snapshot_overflow;
    volatile uint32_t callback_cycle_count;
    volatile uint32_t callback_cycle_overflow;
    volatile uint32_t callback_cycles[RX_DESC_COUNT];
    rx_done_snapshot_t rx_done_snapshots[RX_DESC_COUNT];
    int group_id;
    int rx_channel_id;
} probe_state_t;

static DRAM_ATTR uint8_t source_data[TRANSFER_BYTES] __attribute__((aligned(64)));
static DRAM_ATTR uint8_t destination_data[RX_DESC_COUNT][RX_DESC_BYTES] __attribute__((aligned(64)));

static IRAM_ATTR bool rx_done_callback(gdma_channel_handle_t channel, gdma_event_data_t *event,
                                       void *user_data)
{
    (void)channel;
    probe_state_t *state = (probe_state_t *)user_data;
    const uint32_t ordinal = state->rx_done_count;
    const uint32_t callback_start_cycle = (uint32_t)esp_cpu_get_cycle_count();
    if (state->observer_enabled) {
        if (ordinal < RX_DESC_COUNT && event != NULL) {
            gdma_dev_t *dev = GDMA_LL_GET_HW(state->group_id);
            const int id = state->rx_channel_id;
            volatile rx_done_snapshot_t *snapshot = &state->rx_done_snapshots[ordinal];
            snapshot->ordinal = ordinal + 1u;
            snapshot->raw_status = event->raw_intr_status;
            snapshot->masked_status = event->masked_intr_status;
            snapshot->in_state = dev->channel[id].in.state.val;
            snapshot->in_success_eof_desc = dev->channel[id].in.suc_eof_des_addr;
            snapshot->in_current_desc = dev->channel[id].in.dscr;
            snapshot->in_previous_desc = dev->channel[id].in.dscr_bf0;
            snapshot->in_second_previous_desc = dev->channel[id].in.dscr_bf1;
            state->rx_done_snapshot_count = ordinal + 1u;
        } else {
            state->rx_done_snapshot_overflow++;
        }
    }
    const uint32_t callback_end_cycle = (uint32_t)esp_cpu_get_cycle_count();
    if (ordinal < RX_DESC_COUNT) {
        state->callback_cycles[ordinal] = callback_end_cycle - callback_start_cycle;
        state->callback_cycle_count = ordinal + 1u;
    } else {
        state->callback_cycle_overflow++;
    }
    state->rx_done_count = ordinal + 1u;
    return false;
}

static IRAM_ATTR bool rx_error_callback(gdma_channel_handle_t channel, gdma_event_data_t *event,
                                        void *user_data)
{
    (void)channel;
    (void)event;
    probe_state_t *state = (probe_state_t *)user_data;
    state->rx_error_count++;
    return false;
}

static IRAM_ATTR bool rx_eof_callback(gdma_channel_handle_t channel, gdma_event_data_t *event,
                                      void *user_data)
{
    (void)channel;
    probe_state_t *state = (probe_state_t *)user_data;
    gdma_dev_t *dev = GDMA_LL_GET_HW(state->group_id);
    const int id = state->rx_channel_id;

    state->event_desc = (uint32_t)event->rx_eof_desc_addr;
    state->event_raw_status = event->raw_intr_status;
    state->event_masked_status = event->masked_intr_status;
    state->event_normal_eof = event->flags.normal_eof;
    state->event_abnormal_eof = event->flags.abnormal_eof;
    state->event_state = dev->channel[id].in.state.val;
    state->event_success_eof_desc = dev->channel[id].in.suc_eof_des_addr;
    state->event_current_desc = dev->channel[id].in.dscr;
    state->event_previous_desc = dev->channel[id].in.dscr_bf0;
    state->event_second_previous_desc = dev->channel[id].in.dscr_bf1;
    state->event_valid = 1;
    state->rx_eof_count++;
    return false;
}

static IRAM_ATTR bool tx_eof_callback(gdma_channel_handle_t channel, gdma_event_data_t *event,
                                      void *user_data)
{
    (void)channel;
    (void)event;
    probe_state_t *state = (probe_state_t *)user_data;
    state->tx_eof_count++;
    return false;
}

static uint8_t pattern(size_t index)
{
    return (uint8_t)((index * 37u + 0x5Bu) ^ (index >> 2));
}

static void print_error(const char *where, esp_err_t error)
{
    printf("GDMAPROBE {\"type\":\"error\",\"where\":\"%s\",\"error\":%d,\"error_name\":\"%s\"}\n",
           where, (int)error, esp_err_to_name(error));
}

static void print_snapshot(const char *trial, const char *role, unsigned index,
                           const gdma_link_item_snapshot_t *item)
{
    printf("GDMAPROBE {\"type\":\"descriptor\",\"trial\":\"%s\",\"role\":\"%s\","
           "\"index\":%u,\"descriptor_address\":\"0x%" PRIXPTR "\","
           "\"control_word\":\"0x%08" PRIX32 "\",\"buffer_address\":\"0x%" PRIXPTR "\","
           "\"next_address\":\"0x%" PRIXPTR "\"}\n",
           trial, role, index, item->descriptor_address, item->control_word,
           item->buffer_address, item->next_address);
}

static void print_eof(const char *trial, const probe_state_t *state)
{
    printf("GDMAPROBE {\"type\":\"eof\",\"trial\":\"%s\",\"event_descriptor_address\":\"0x%08" PRIX32 "\","
           "\"raw_intr_status\":\"0x%08" PRIX32 "\",\"masked_intr_status\":\"0x%08" PRIX32 "\","
           "\"in_state\":\"0x%08" PRIX32 "\",\"in_suc_eof_des_addr\":\"0x%08" PRIX32 "\","
           "\"in_dscr\":\"0x%08" PRIX32 "\",\"in_dscr_bf0\":\"0x%08" PRIX32 "\","
           "\"in_dscr_bf1\":\"0x%08" PRIX32 "\",\"normal_eof\":%s,\"abnormal_eof\":%s}\n",
           trial, state->event_desc, state->event_raw_status, state->event_masked_status,
           state->event_state, state->event_success_eof_desc, state->event_current_desc,
           state->event_previous_desc, state->event_second_previous_desc,
           state->event_normal_eof ? "true" : "false",
           state->event_abnormal_eof ? "true" : "false");
}

static uint32_t data_match_count(void)
{
    uint32_t matched = 0;
    for (size_t i = 0; i < TRANSFER_BYTES; ++i) {
        if (destination_data[i / RX_DESC_BYTES][i % RX_DESC_BYTES] == pattern(i)) matched++;
    }
    return matched;
}

static uint32_t rx_owner_cpu_mask(gdma_link_list_handle_t rx_list)
{
    uint32_t mask = 0;
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        gdma_lli_owner_t owner = GDMA_LLI_OWNER_DMA;
        if (gdma_link_get_owner(rx_list, (int)i, &owner) == ESP_OK &&
            owner == GDMA_LLI_OWNER_CPU) {
            mask |= (1u << i);
        }
    }
    return mask;
}

static void print_measurement(const char *trial, const probe_state_t *state,
                              gdma_link_list_handle_t rx_list, bool await_timeout)
{
    const char *observer_mode = state->observer_enabled ? "observe" : "count";
    gdma_dev_t *dev = GDMA_LL_GET_HW(state->group_id);
    const bool rx_idle = gdma_ll_rx_is_desc_fsm_idle(dev, (uint32_t)state->rx_channel_id);
    const uint32_t matched = data_match_count();
    const uint32_t owners = rx_owner_cpu_mask(rx_list);
    const bool complete = matched == TRANSFER_BYTES && owners == FULL_RX_OWNER_MASK &&
                          state->rx_done_count >= 1u && state->rx_eof_count == 1u &&
                          state->rx_error_count == 0u && state->tx_eof_count == 1u && rx_idle;

    if (state->event_valid) print_eof(trial, state);
    for (uint32_t i = 0; i < state->rx_done_snapshot_count; ++i) {
        const volatile rx_done_snapshot_t *snapshot = &state->rx_done_snapshots[i];
        printf("GDMAPROBE {\"type\":\"rx_done\",\"trial\":\"%s\","
               "\"observer_mode\":\"%s\",\"ordinal\":%" PRIu32 ","
               "\"raw_intr_status\":\"0x%08" PRIX32 "\","
               "\"masked_intr_status\":\"0x%08" PRIX32 "\","
               "\"in_state\":\"0x%08" PRIX32 "\","
               "\"in_suc_eof_des_addr\":\"0x%08" PRIX32 "\","
               "\"in_dscr\":\"0x%08" PRIX32 "\","
               "\"in_dscr_bf0\":\"0x%08" PRIX32 "\","
               "\"in_dscr_bf1\":\"0x%08" PRIX32 "\"}\n",
               trial, observer_mode, snapshot->ordinal, snapshot->raw_status,
               snapshot->masked_status, snapshot->in_state, snapshot->in_success_eof_desc,
               snapshot->in_current_desc, snapshot->in_previous_desc,
               snapshot->in_second_previous_desc);
    }
    for (uint32_t i = 0; i < state->callback_cycle_count; ++i) {
        printf("GDMAPROBE {\"type\":\"callback_cycles\",\"trial\":\"%s\","
               "\"observer_mode\":\"%s\",\"ordinal\":%" PRIu32 ","
               "\"cycles\":%" PRIu32 ",\"counter\":\"esp_cpu_get_cycle_count\","
               "\"interval\":\"callback-entry-to-after-observer\"}\n",
               trial, observer_mode, i + 1u, state->callback_cycles[i]);
    }
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        gdma_link_item_snapshot_t snapshot = {0};
        if (gdma_link_get_item_snapshot(rx_list, i, &snapshot) == ESP_OK) {
            print_snapshot(trial, "rx_post", i, &snapshot);
        }
    }
    printf("GDMAPROBE {\"type\":\"result\",\"trial\":\"%s\","
           "\"observer_mode\":\"%s\",\"data_match\":%s,"
           "\"matching_bytes\":%" PRIu32 ",\"expected_bytes\":%u,"
           "\"rx_done_count\":%" PRIu32 ",\"rx_eof_count\":%" PRIu32 ","
           "\"rx_error_count\":%" PRIu32 ",\"tx_eof_count\":%" PRIu32 ","
           "\"rx_owner_cpu_mask\":%" PRIu32 ",\"rx_engine_idle\":%s,"
           "\"rx_done_snapshot_count\":%" PRIu32 ",\"rx_done_snapshot_overflow\":%" PRIu32 ","
           "\"callback_cycle_sample_count\":%" PRIu32 ",\"callback_cycle_overflow\":%" PRIu32 ","
           "\"event_valid\":%s,\"target_transfer_complete\":%s,\"await_timeout\":%s}\n",
           trial, observer_mode, matched == TRANSFER_BYTES ? "true" : "false", matched, TRANSFER_BYTES,
           state->rx_done_count, state->rx_eof_count, state->rx_error_count,
           state->tx_eof_count, owners, rx_idle ? "true" : "false",
           state->rx_done_snapshot_count, state->rx_done_snapshot_overflow,
           state->callback_cycle_count, state->callback_cycle_overflow,
           state->event_valid ? "true" : "false", complete ? "true" : "false",
           await_timeout ? "true" : "false");
}

static void run_case(bool final_eof, bool observer_enabled)
{
    const char *trial = final_eof ? "final" : "nonfinal";
    const char *observer_mode = observer_enabled ? "observe" : "count";
    const unsigned eof_index = final_eof ? (RX_DESC_COUNT - 1u) : 1u;
    probe_state_t state = {0};
    state.observer_enabled = observer_enabled ? 1u : 0u;
    gdma_channel_handle_t tx_channel = NULL;
    gdma_channel_handle_t rx_channel = NULL;
    gdma_link_list_handle_t tx_list = NULL;
    gdma_link_list_handle_t rx_list = NULL;
    bool started = false;
    esp_err_t error = ESP_OK;

    for (size_t i = 0; i < TRANSFER_BYTES; ++i) source_data[i] = pattern(i);
    memset(destination_data, 0xA5, sizeof(destination_data));

    gdma_channel_alloc_config_t channel_config = {
        .direction = GDMA_CHANNEL_DIRECTION_TX,
    };
    error = gdma_new_ahb_channel(&channel_config, &tx_channel);
    if (error != ESP_OK) goto failed;
    channel_config.direction = GDMA_CHANNEL_DIRECTION_RX;
    error = gdma_new_ahb_channel(&channel_config, &rx_channel);
    if (error != ESP_OK) goto failed;

    gdma_transfer_config_t transfer_config = {
        .max_data_burst_size = 0,
        .access_ext_mem = false,
    };
    error = gdma_config_transfer(tx_channel, &transfer_config);
    if (error != ESP_OK) goto failed;
    error = gdma_config_transfer(rx_channel, &transfer_config);
    if (error != ESP_OK) goto failed;

    gdma_strategy_config_t strategy = {
        .owner_check = true,
        .auto_update_desc = true,
    };
    error = gdma_apply_strategy(tx_channel, &strategy);
    if (error != ESP_OK) goto failed;
    error = gdma_apply_strategy(rx_channel, &strategy);
    if (error != ESP_OK) goto failed;

    uint32_t free_m2m_ids = 0;
    error = gdma_get_free_m2m_trig_id_mask(tx_channel, &free_m2m_ids);
    if (error != ESP_OK) goto failed;
    if (free_m2m_ids == 0) {
        error = ESP_ERR_NOT_FOUND;
        goto failed;
    }
    gdma_trigger_t trigger = GDMA_MAKE_TRIGGER(GDMA_TRIG_PERIPH_M2M, 0);
    trigger.instance_id = __builtin_ctz(free_m2m_ids);
    error = gdma_connect(tx_channel, trigger);
    if (error != ESP_OK) goto failed;
    error = gdma_connect(rx_channel, trigger);
    if (error != ESP_OK) goto failed;

    gdma_link_list_config_t tx_list_config = {
        .item_alignment = GDMA_LL_AHB_DESC_ALIGNMENT,
        .num_items = RX_DESC_COUNT,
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

    size_t tx_alignment = 0;
    size_t rx_alignment = 0;
    error = gdma_get_alignment_constraints(tx_channel, &tx_alignment, NULL);
    if (error != ESP_OK) goto failed;
    error = gdma_get_alignment_constraints(rx_channel, &rx_alignment, NULL);
    if (error != ESP_OK) goto failed;
    if (((uintptr_t)source_data % tx_alignment) != 0 ||
        ((uintptr_t)destination_data % rx_alignment) != 0) {
        error = ESP_ERR_INVALID_ARG;
        goto failed;
    }

    gdma_buffer_mount_config_t tx_buffer = {
        .buffer = source_data,
        .buffer_alignment = tx_alignment,
        .length = TRANSFER_BYTES,
        .flags = {.mark_eof = true, .mark_final = GDMA_FINAL_LINK_TO_NULL},
    };
    gdma_buffer_mount_config_t rx_buffers[RX_DESC_COUNT] = {0};
    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        rx_buffers[i].buffer = destination_data[i];
        rx_buffers[i].buffer_alignment = rx_alignment;
        rx_buffers[i].length = RX_DESC_BYTES;
        rx_buffers[i].flags.mark_eof = (i == eof_index);
        rx_buffers[i].flags.mark_final =
            (i == RX_DESC_COUNT - 1u) ? GDMA_FINAL_LINK_TO_NULL : GDMA_FINAL_LINK_TO_DEFAULT;
    }
    error = gdma_link_mount_buffers(tx_list, 0, &tx_buffer, 1, NULL);
    if (error != ESP_OK) goto failed;
    error = gdma_link_mount_buffers(rx_list, 0, rx_buffers, RX_DESC_COUNT, NULL);
    if (error != ESP_OK) goto failed;

    for (unsigned i = 0; i < RX_DESC_COUNT; ++i) {
        gdma_link_item_snapshot_t snapshot = {0};
        error = gdma_link_get_item_snapshot(rx_list, i, &snapshot);
        if (error != ESP_OK) goto failed;
        print_snapshot(trial, "rx", i, &snapshot);
    }
    gdma_link_item_snapshot_t tx_snapshot = {0};
    error = gdma_link_get_item_snapshot(tx_list, 0, &tx_snapshot);
    if (error != ESP_OK) goto failed;
    print_snapshot(trial, "tx", 0, &tx_snapshot);
    printf("GDMAPROBE {\"type\":\"case\",\"trial\":\"%s\","
           "\"observer_mode\":\"%s\",\"rx_descriptor_count\":%u,"
           "\"rx_descriptor_bytes\":%u,\"bytes\":%u,\"eof_index\":%u,"
           "\"final_index\":%u,\"trailing_descriptors_after_eof\":%u,"
           "\"radio_initialized\":false}\n",
           trial, observer_mode, RX_DESC_COUNT, RX_DESC_BYTES, TRANSFER_BYTES, eof_index,
           RX_DESC_COUNT - 1u, RX_DESC_COUNT - eof_index - 1u);

    error = gdma_get_group_channel_id(rx_channel, &state.group_id, &state.rx_channel_id);
    if (error != ESP_OK) goto failed;
    if (GDMA_LL_GET_HW(state.group_id) == NULL) {
        error = ESP_ERR_INVALID_ARG;
        goto failed;
    }
    gdma_rx_event_callbacks_t rx_callbacks = {
        .on_recv_eof = rx_eof_callback,
        .on_descr_err = rx_error_callback,
        .on_recv_done = rx_done_callback,
    };
    error = gdma_register_rx_event_callbacks(rx_channel, &rx_callbacks, &state);
    if (error != ESP_OK) goto failed;
    gdma_tx_event_callbacks_t tx_callbacks = {.on_trans_eof = tx_eof_callback};
    error = gdma_register_tx_event_callbacks(tx_channel, &tx_callbacks, &state);
    if (error != ESP_OK) goto failed;

    error = gdma_start(rx_channel, gdma_link_get_head_addr(rx_list));
    if (error != ESP_OK) goto failed;
    started = true;
    error = gdma_start(tx_channel, gdma_link_get_head_addr(tx_list));
    if (error != ESP_OK) goto failed;

    const TickType_t deadline = xTaskGetTickCount() + pdMS_TO_TICKS(RUN_TIMEOUT_MS);
    while (xTaskGetTickCount() < deadline &&
           (state.rx_done_count == 0 || state.rx_eof_count == 0 || state.tx_eof_count == 0)) {
        vTaskDelay(1);
    }
    if (state.rx_done_count == 0 || state.rx_eof_count == 0 || state.tx_eof_count == 0) {
        print_measurement(trial, &state, rx_list, true);
        printf("GDMAPROBE {\"type\":\"timeout\",\"trial\":\"%s\",\"rx_done_count\":%" PRIu32 ","
               "\"rx_eof_count\":%" PRIu32 ",\"tx_eof_count\":%" PRIu32 "}\n",
               trial, state.rx_done_count, state.rx_eof_count, state.tx_eof_count);
        fflush(stdout);
        esp_restart();
    }
    vTaskDelay(pdMS_TO_TICKS(10));
    print_measurement(trial, &state, rx_list, false);
    if (!gdma_ll_rx_is_desc_fsm_idle(GDMA_LL_GET_HW(state.group_id),
                                     (uint32_t)state.rx_channel_id)) {
        // Keep descriptor memory valid until the GDMA engine is reset with the MCU.
        fflush(stdout);
        esp_restart();
    }

cleanup:
    if (rx_list) (void)gdma_del_link_list(rx_list);
    if (tx_list) (void)gdma_del_link_list(tx_list);
    if (rx_channel) (void)gdma_del_channel(rx_channel);
    if (tx_channel) (void)gdma_del_channel(tx_channel);
    printf("GDMAPROBE {\"type\":\"complete\",\"trial\":\"%s\"}\n", trial);
    return;

failed:
    print_error("setup_or_transfer", error);
    if (started) {
        // Do not free memory a still-active GDMA engine might own.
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
    printf("PROBE {\"profile\":\"%s\",\"radio_initialized\":false,"
           "\"test_ready\":true,\"memory_domain\":\"internal_sram\",\"transport\":\"usb_serial_jtag\"}\n",
           PROBE_PROFILE);
}

void app_main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    vTaskDelay(pdMS_TO_TICKS(1200));
    puts("SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000");
    version();
    puts("CAPS SAFEINFO GDMA_EOF_CYCLE_COST_V1");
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
            puts("CAPS SAFEINFO GDMA_EOF_CYCLE_COST_V1");
        } else if (!strncmp(line, "PROBE?", 6)) {
            probe_info();
        } else if (!strncmp(line, "RUN NONFINAL OBSERVE", sizeof("RUN NONFINAL OBSERVE") - 1u)) {
            run_case(false, true);
        } else if (!strncmp(line, "RUN NONFINAL COUNT", sizeof("RUN NONFINAL COUNT") - 1u)) {
            run_case(false, false);
        } else if (!strncmp(line, "RUN FINAL OBSERVE", sizeof("RUN FINAL OBSERVE") - 1u)) {
            run_case(true, true);
        } else if (!strncmp(line, "RUN FINAL COUNT", sizeof("RUN FINAL COUNT") - 1u)) {
            run_case(true, false);
        } else {
            puts("ERR unsupported_command");
        }
    }
}
