// BYTEBANG-TV-001: independently buildable ESP32-S3 digital output candidates.
// No Wi-Fi/Bluetooth/PHY initialization or private RF calls exist in this image.
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <cstdlib>
#include <atomic>
#include <algorithm>
#include <inttypes.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/usb_serial_jtag.h"
#include "driver/i2s_std.h"
#include "driver/spi_master.h"
#include "esp_timer.h"
#include "esp_heap_caps.h"
#include "esp_chip_info.h"
#include "esp_system.h"
#include "esp_idf_version.h"
#include "bytebang_core.h"
#include "protocol_limits.h"

#ifndef BB_FIRMWARE_VERSION
#define BB_FIRMWARE_VERSION "0.1.0"
#endif
#ifndef BB_PIN_DATA
#define BB_PIN_DATA 4
#define BB_PIN_CLOCK 5
#define BB_PIN_WS 6
#endif
#if (defined(BB_BACKEND_I2S) + defined(BB_BACKEND_SPI) + defined(BB_BACKEND_RADIO_DISABLED)) != 1
#error Exactly one backend must be selected.
#endif

namespace {
constexpr uint32_t MAX_DURATION_MS = 30000;
constexpr uint32_t ARM_TTL_MS = 5000;
constexpr size_t CHUNK_BYTES = 1024;
constexpr unsigned DMA_DESCRIPTORS = 8;
constexpr size_t MAX_FRAME_BYTES = 100000;
constexpr int DATA_PIN = BB_PIN_DATA;
constexpr int CLOCK_PIN = BB_PIN_CLOCK;
constexpr int WS_PIN = BB_PIN_WS;
static_assert(DATA_PIN != 19 && DATA_PIN != 20 && CLOCK_PIN != 19 && CLOCK_PIN != 20 && WS_PIN != 19 && WS_PIN != 20,
              "Native USB pins are reserved");
static_assert(DATA_PIN != CLOCK_PIN && DATA_PIN != WS_PIN && CLOCK_PIN != WS_PIN, "Pins must be distinct");
#if defined(BB_BACKEND_I2S)
constexpr const char *BACKEND = "I2S-DMA";
#elif defined(BB_BACKEND_SPI)
constexpr const char *BACKEND = "SPI-DMA";
#else
constexpr const char *BACKEND = "NATIVE-RADIO-DISABLED";
#endif

bytebang::Config config = bytebang::make_config(bytebang::Profile::TAL, 16000000, 160, 120);
bytebang::Scene scene = bytebang::Scene::PLASMA;
bytebang::Encoding encoding = bytebang::Encoding::PDM;
std::atomic<bool> running(false), stop_requested(false), renderer_active(false), render_ready(false);
std::atomic<bool> worker_done(true), worker_failed(false);
std::atomic<uint32_t> queue_overflows(0), dma_blocks(0), render_microseconds(0);
std::atomic<uint32_t> frames_rendered(0), frames_submitted(0), frames_repeated(0);
std::atomic<uint32_t> blocks_submitted(0), bytes_submitted(0);
std::atomic<uint32_t> actual_spi_clock_khz(0);
std::atomic<int> last_error(0);
std::atomic<uint32_t> front_index(0);
uint8_t *frames[2] = {nullptr, nullptr};
size_t frame_bytes = 0;
uint32_t arm_duration_ms = 0;
int64_t arm_deadline_us = 0;
std::atomic<uint32_t> run_elapsed_us(0);
i2s_chan_handle_t i2s_tx = nullptr;
spi_device_handle_t spi_device = nullptr;
bool spi_bus_ready = false;

void emit(const char *json) {
    // USB output is finite and never waits for an absent host indefinitely.
    usb_serial_jtag_write_bytes(json, std::strlen(json), pdMS_TO_TICKS(20));
    usb_serial_jtag_write_bytes("\n", 1, pdMS_TO_TICKS(20));
}
void ack(const char *command, bool ok, const char *message) {
    char buffer[384];
    std::snprintf(buffer, sizeof(buffer),
        "{\"protocol\":\"BYTEBANG/1\",\"ok\":%s,\"command\":\"%s\",\"message\":\"%s\",\"backend\":\"%s\"}",
        ok ? "true" : "false", command, message, BACKEND);
    emit(buffer);
}
void idle_pins() {
    gpio_reset_pin(static_cast<gpio_num_t>(DATA_PIN));
    gpio_reset_pin(static_cast<gpio_num_t>(CLOCK_PIN));
    gpio_reset_pin(static_cast<gpio_num_t>(WS_PIN));
    gpio_pullup_dis(static_cast<gpio_num_t>(DATA_PIN));
    gpio_pulldown_dis(static_cast<gpio_num_t>(DATA_PIN));
    gpio_pullup_dis(static_cast<gpio_num_t>(CLOCK_PIN));
    gpio_pulldown_dis(static_cast<gpio_num_t>(CLOCK_PIN));
    gpio_pullup_dis(static_cast<gpio_num_t>(WS_PIN));
    gpio_pulldown_dis(static_cast<gpio_num_t>(WS_PIN));
    // High impedance after reset/stop; no externally connected circuitry required.
}

bool valid_rate(uint32_t rate) {
    // Narrow admitted clock set for this specimen; these are requests, not observations.
    return rate == 2000000 || rate == 4000000 || rate == 8000000 || rate == 16000000;
}

bool render_frame(uint8_t *target, uint32_t frame_number) {
    bytebang::EncoderState state;
    state.reset();
    const int64_t start = esp_timer_get_time();
    const size_t line_bytes = config.line_bits / 8;
    for (uint16_t line = 0; line < config.total_lines; ++line) {
        if (stop_requested.load()) return false;
        if (bytebang::render_line(config, scene, frame_number, line, encoding,
                                  state, target + line * line_bytes, line_bytes) != line_bytes)
            return false;
        if ((line & 31U) == 31U) vTaskDelay(1);
    }
#if defined(BB_BACKEND_I2S)
    // ESP is little endian; serial MSB-first slot requires BE32 source words.
    // Convert each 4-byte group into the native integer value sent MSB first.
    for (size_t offset = 0; offset < frame_bytes; offset += 4) {
        const uint32_t value = bytebang::load_be32(target + offset);
        std::memcpy(target + offset, &value, sizeof(value));
    }
#endif
    render_microseconds.store(static_cast<uint32_t>(esp_timer_get_time() - start));
    frames_rendered.fetch_add(1);
    return true;
}

void render_task(void *) {
    uint32_t number = 1;
    while (!stop_requested.load()) {
        if (render_ready.load()) { vTaskDelay(1); continue; }
        const uint32_t back = 1U - front_index.load();
        if (!render_frame(frames[back], number++)) break;
        render_ready.store(true, std::memory_order_release);
        // Stream worker swaps only at a complete frame boundary.
    }
    renderer_active.store(false);
    vTaskDelete(nullptr);
}

#if defined(BB_BACKEND_I2S)
bool IRAM_ATTR sent_callback(i2s_chan_handle_t, i2s_event_data_t *, void *) {
    dma_blocks.fetch_add(1, std::memory_order_relaxed);
    return false;
}
bool IRAM_ATTR overflow_callback(i2s_chan_handle_t, i2s_event_data_t *, void *) {
    queue_overflows.fetch_add(1, std::memory_order_relaxed);
    stop_requested.store(true, std::memory_order_relaxed);
    return false;
}
#endif

esp_err_t initialize_backend() {
#if defined(BB_BACKEND_I2S)
    i2s_chan_config_t channel = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    channel.dma_desc_num = DMA_DESCRIPTORS;
    channel.dma_frame_num = CHUNK_BYTES / 8; // two 32-bit slots per stereo sample
    channel.auto_clear = true; // missed writes become zeros rather than stale wave replay
    esp_err_t err = i2s_new_channel(&channel, &i2s_tx, nullptr);
    if (err != ESP_OK) return err;
    i2s_std_config_t standard = {};
    standard.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(config.bit_rate / 64);
    standard.clk_cfg.clk_src = I2S_CLK_SRC_PLL_160M;
    standard.clk_cfg.mclk_multiple = I2S_MCLK_MULTIPLE_256;
    standard.slot_cfg = I2S_STD_MSB_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO);
    standard.gpio_cfg.mclk = I2S_GPIO_UNUSED;
    standard.gpio_cfg.bclk = static_cast<gpio_num_t>(CLOCK_PIN);
    standard.gpio_cfg.ws = static_cast<gpio_num_t>(WS_PIN);
    standard.gpio_cfg.dout = static_cast<gpio_num_t>(DATA_PIN);
    standard.gpio_cfg.din = I2S_GPIO_UNUSED;
    err = i2s_channel_init_std_mode(i2s_tx, &standard);
    if (err != ESP_OK) return err;
    i2s_event_callbacks_t callbacks = {};
    callbacks.on_sent = sent_callback;
    callbacks.on_send_q_ovf = overflow_callback;
    return i2s_channel_register_event_callback(i2s_tx, &callbacks, nullptr);
#elif defined(BB_BACKEND_SPI)
    spi_bus_config_t bus = {};
    bus.mosi_io_num = DATA_PIN;
    bus.miso_io_num = -1;
    bus.sclk_io_num = CLOCK_PIN;
    bus.quadwp_io_num = -1;
    bus.quadhd_io_num = -1;
    bus.data4_io_num = -1;
    bus.data5_io_num = -1;
    bus.data6_io_num = -1;
    bus.data7_io_num = -1;
    bus.max_transfer_sz = CHUNK_BYTES;
    esp_err_t err = spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO);
    if (err != ESP_OK) return err;
    spi_bus_ready = true;
    spi_device_interface_config_t device = {};
    device.mode = 0;
    device.clock_speed_hz = config.bit_rate;
    device.spics_io_num = -1;
    device.queue_size = 1;
    device.flags = SPI_DEVICE_HALFDUPLEX;
    err = spi_bus_add_device(SPI2_HOST, &device, &spi_device);
    if (err != ESP_OK) return err;
    int frequency = 0;
    err = spi_device_get_actual_freq(spi_device, &frequency);
    if (err == ESP_OK) actual_spi_clock_khz.store(static_cast<uint32_t>(frequency));
    return err;
#else
    return ESP_ERR_NOT_SUPPORTED;
#endif
}

void destroy_backend(bool enabled) {
    (void)enabled;
#if defined(BB_BACKEND_I2S)
    if (i2s_tx) {
        if (enabled) i2s_channel_disable(i2s_tx);
        i2s_del_channel(i2s_tx);
        i2s_tx = nullptr;
    }
#elif defined(BB_BACKEND_SPI)
    if (spi_device) { spi_bus_remove_device(spi_device); spi_device = nullptr; }
    if (spi_bus_ready) { spi_bus_free(SPI2_HOST); spi_bus_ready = false; }
#else
    (void)enabled;
#endif
    idle_pins();
}

void stream_task(void *) {
    bool enabled = false;
    esp_err_t err = initialize_backend();
    size_t offset = 0;
    int64_t started_us = esp_timer_get_time();
    int64_t deadline_us = started_us + static_cast<int64_t>(arm_duration_ms) * 1000;
#if defined(BB_BACKEND_I2S)
    if (err == ESP_OK) {
        // Preload every descriptor even when a frame is smaller than the ring.
        size_t prefilled = 0;
        while (err == ESP_OK && prefilled < CHUNK_BYTES * DMA_DESCRIPTORS) {
            const size_t count = std::min(CHUNK_BYTES * DMA_DESCRIPTORS - prefilled, frame_bytes - offset);
            size_t loaded = 0;
            err = i2s_channel_preload_data(i2s_tx, frames[0] + offset, count, &loaded);
            if (err == ESP_OK && loaded != count) err = ESP_ERR_INVALID_SIZE;
            offset += loaded; prefilled += loaded;
            bytes_submitted.fetch_add(static_cast<uint32_t>(loaded));
            if (offset == frame_bytes) { offset = 0; frames_submitted.fetch_add(1); frames_repeated.fetch_add(1); }
        }
        started_us = esp_timer_get_time();
        deadline_us = started_us + static_cast<int64_t>(arm_duration_ms) * 1000;
        if (err == ESP_OK) { err = i2s_channel_enable(i2s_tx); enabled = err == ESP_OK; }
    }
#endif
    while (err == ESP_OK && !stop_requested.load() && esp_timer_get_time() < deadline_us) {
        if (offset == frame_bytes) {
            offset = 0;
            frames_submitted.fetch_add(1);
            if (render_ready.load(std::memory_order_acquire)) {
                front_index.store(1U - front_index.load());
                render_ready.store(false, std::memory_order_release);
            } else {
                frames_repeated.fetch_add(1);
            }
        }
        const size_t count = std::min(CHUNK_BYTES, frame_bytes - offset);
        const uint8_t *source = frames[front_index.load()] + offset;
#if defined(BB_BACKEND_I2S)
        size_t written = 0;
        err = i2s_channel_write(i2s_tx, source, count, &written, 20);
        if (err == ESP_OK && written != count) err = ESP_ERR_INVALID_SIZE;
        bytes_submitted.fetch_add(static_cast<uint32_t>(written));
#elif defined(BB_BACKEND_SPI)
        spi_transaction_t transaction = {};
        transaction.length = count * 8;
        transaction.tx_buffer = source;
        err = spi_device_queue_trans(spi_device, &transaction, pdMS_TO_TICKS(20));
        if (err == ESP_OK) {
            spi_transaction_t *finished = nullptr;
            err = spi_device_get_trans_result(spi_device, &finished, pdMS_TO_TICKS(20));
            if (err != ESP_OK || finished != &transaction) {
                // An unresolved in-flight DMA must never outlive its stack descriptor.
                // Disconnect output immediately and reboot into the stopped default.
                idle_pins();
                esp_restart();
            }
        }
        if (err == ESP_OK) {
            dma_blocks.fetch_add(1);
            bytes_submitted.fetch_add(static_cast<uint32_t>(count));
        }
#else
        (void)source;
        err = ESP_ERR_NOT_SUPPORTED;
#endif
        offset += count;
        blocks_submitted.fetch_add(1);
        run_elapsed_us.store(static_cast<uint32_t>(esp_timer_get_time() - started_us));
    }
    if (err != ESP_OK) { worker_failed.store(true); last_error.store(err); }
    stop_requested.store(true);
    destroy_backend(enabled);
    run_elapsed_us.store(static_cast<uint32_t>(esp_timer_get_time() - started_us));
    running.store(false);
    worker_done.store(true);
    vTaskDelete(nullptr);
}

void release_buffers() {
    for (auto &frame : frames) { if (frame) heap_caps_free(frame); frame = nullptr; }
    frame_bytes = 0;
}

void status() {
    char buffer[1600];
    const int64_t now = esp_timer_get_time();
    const uint32_t elapsed = run_elapsed_us.load();
    std::snprintf(buffer, sizeof(buffer),
        "{\"protocol\":\"BYTEBANG/1\",\"ok\":true,\"command\":\"STATUS\","
        "\"source\":\"LIVE_DEVICE\",\"backend\":\"%s\",\"state\":\"%s\","
        "\"rate_requested_hz\":%" PRIu32 ",\"spi_driver_clock_khz\":%" PRIu32 ","
        "\"rate_observed_hz\":null,\"elapsed_us\":%" PRIu32 ","
        "\"bytes_submitted\":%" PRIu32 ",\"dma_completions\":%" PRIu32 ","
        "\"queue_overflows\":%" PRIu32 ",\"underruns\":null,"
        "\"underrun_detection\":\"queue_overflow_fail_stop_only\","
        "\"frames_rendered\":%" PRIu32 ",\"frames_submitted\":%" PRIu32 ","
        "\"frames_repeated\":%" PRIu32 ",\"last_render_us\":%" PRIu32 ","
        "\"heap_free\":%u,\"heap_minimum\":%u,\"cpu_utilisation\":null,"
        "\"drops\":null,\"radio_enabled\":false,\"last_error\":%d}",
        BACKEND, running.load() ? "RUNNING" : (arm_deadline_us > now ? "ARMED" : "STOPPED"),
        config.bit_rate, actual_spi_clock_khz.load(), elapsed,
        bytes_submitted.load(), dma_blocks.load(), queue_overflows.load(),
        frames_rendered.load(), frames_submitted.load(), frames_repeated.load(), render_microseconds.load(),
        static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL)),
        static_cast<unsigned>(heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL)), last_error.load());
    emit(buffer);
}

void info() {
    char buffer[1200];
    std::snprintf(buffer, sizeof(buffer),
        "{\"protocol\":\"BYTEBANG/1\",\"ok\":true,\"command\":\"INFO\","
        "\"firmware\":\"bytebang-tv-s3\",\"version\":\"%s\",\"chip\":\"ESP32-S3\","
        "\"sdk\":\"%s\",\"backend\":\"%s\",\"source\":\"LIVE_DEVICE\","
        "\"radio_enabled\":false,\"rf_commands\":false,\"usb\":\"native-serial-jtag\","
        "\"data_pin\":%d,\"clock_pin\":%d,\"ws_pin\":%d,"
        "\"max_duration_ms\":%" PRIu32 ",\"max_frame_bytes\":%u,"
        "\"formats\":[\"PAL625\",\"PAL312\",\"TAL\"],"
        "\"scenes\":[\"PLASMA\",\"GATE\",\"KALEIDO\",\"TESTCARD\"],"
        "\"encoders\":[\"PWM\",\"PDM\",\"SIGMA_DELTA\"],"
        "\"rate_requests_hz\":[2000000,4000000,8000000,16000000],"
        "\"waveform_observation\":\"NOT_RUN\"}",
        BB_FIRMWARE_VERSION, esp_get_idf_version(), BACKEND, DATA_PIN, CLOCK_PIN, WS_PIN,
        MAX_DURATION_MS, static_cast<unsigned>(MAX_FRAME_BYTES));
    emit(buffer);
}

void command(const char *line) {
    char requested[24] = "COMMAND";
    const size_t token_length = std::strcspn(line, " ");
    bool token_valid = token_length > 0 && token_length < sizeof(requested);
    for (size_t i = 0; i < token_length; ++i)
        if (line[i] < 'A' || line[i] > 'Z') token_valid = false;
    if (token_valid) { std::memcpy(requested, line, token_length); requested[token_length] = '\0'; }
    char arguments[160]; char *parts[8];
    const size_t argument_count = bytebang_s3::tokens(line, arguments, sizeof(arguments), parts, 8);
    const bool busy = running.load() || !worker_done.load() || renderer_active.load();
    if (!std::strcmp(line, "INFO")) { info(); return; }
    if (!std::strcmp(line, "STATUS")) { status(); return; }
    if (!std::strcmp(line, "STOP") || !std::strcmp(line, "ESTOP")) {
        arm_deadline_us = 0;
        stop_requested.store(true);
        // Acknowledges the request; STATUS STOPPED establishes software completion.
        ack("STOP", true, busy ? "stop_requested_poll_STATUS" : "already_stopped");
        return;
    }
    if (busy) { ack(requested, false, "busy_STOP_first"); return; }
    if (frames[0]) release_buffers();
    if (!std::strncmp(line, "CONFIG ", 7)) {
        arm_deadline_us = 0;
        uint32_t width, height, rate;
        if (argument_count != 7 || !bytebang_s3::parse_u32(parts[4], width)
                || !bytebang_s3::parse_u32(parts[5], height) || !bytebang_s3::parse_u32(parts[6], rate)
                || width > 320 || height > 240 || !width || !height || !valid_rate(rate)) {
            ack("CONFIG", false, "invalid_configuration"); return;
        }
        bytebang::Profile p;
        bytebang::Scene s;
        bytebang::Encoding e;
        if (!bytebang::parse_profile(parts[1], p) || !bytebang::parse_scene(parts[2], s)
                || !bytebang::parse_encoding(parts[3], e)) {
            ack("CONFIG", false, "unsupported_selection"); return;
        }
        const bytebang::Config proposed = bytebang::make_config(p, rate, static_cast<uint16_t>(width), static_cast<uint16_t>(height));
        if (!bytebang::validate(proposed) || static_cast<size_t>(proposed.total_lines) * (proposed.line_bits / 8) > MAX_FRAME_BYTES) {
            ack("CONFIG", false, "timing_or_memory_budget"); return;
        }
        config = proposed; scene = s; encoding = e; arm_deadline_us = 0;
        ack("CONFIG", true, "configured_stopped"); return;
    }
    if (!std::strncmp(line, "ARM ", 4)) {
        arm_deadline_us = 0;
#if defined(BB_BACKEND_RADIO_DISABLED)
        ack("ARM", false, "RF_DISABLED_BUILD"); return;
#else
        uint32_t duration;
        if (argument_count != 2 || !bytebang_s3::parse_u32(parts[1], duration)
                || duration < 1 || duration > MAX_DURATION_MS) {
            ack("ARM", false, "duration_must_be_1_to_30000_ms"); return;
        }
        arm_duration_ms = duration;
        arm_deadline_us = esp_timer_get_time() + ARM_TTL_MS * 1000;
        ack("ARM", true, "armed_for_5s"); return;
#endif
    }
    if (!std::strcmp(line, "START")) {
#if defined(BB_BACKEND_RADIO_DISABLED)
        ack("START", false, "RF_DISABLED_BUILD"); return;
#else
        if (!arm_deadline_us || esp_timer_get_time() >= arm_deadline_us) {
            arm_deadline_us = 0; ack("START", false, "not_armed_or_expired"); return;
        }
        arm_deadline_us = 0;
        stop_requested.store(false); worker_failed.store(false); last_error.store(0);
        render_ready.store(false); front_index.store(0);
        frames_rendered.store(0); frames_submitted.store(0); frames_repeated.store(0);
        blocks_submitted.store(0); bytes_submitted.store(0); dma_blocks.store(0); queue_overflows.store(0); run_elapsed_us.store(0);
        frame_bytes = static_cast<size_t>(config.total_lines) * (config.line_bits / 8);
        frames[0] = static_cast<uint8_t *>(heap_caps_malloc(frame_bytes, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL));
        frames[1] = static_cast<uint8_t *>(heap_caps_malloc(frame_bytes, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL));
        if (!frames[0] || !frames[1]) {
            release_buffers(); stop_requested.store(true); ack("START", false, "insufficient_internal_DMA_memory"); return;
        }
        if (!render_frame(frames[0], 0)) {
            release_buffers(); stop_requested.store(true); ack("START", false, "initial_render_failed"); return;
        }
        renderer_active.store(true);
        if (xTaskCreatePinnedToCore(render_task, "bb-render", 4096, nullptr, 5, nullptr, 1) != pdPASS) {
            renderer_active.store(false); release_buffers(); stop_requested.store(true);
            ack("START", false, "renderer_task_allocation_failed"); return;
        }
        worker_done.store(false); running.store(true);
        if (xTaskCreatePinnedToCore(stream_task, "bb-stream", 4096, nullptr, 12, nullptr, 0) != pdPASS) {
            running.store(false); worker_done.store(true); stop_requested.store(true);
            ack("START", false, "stream_task_allocation_failed"); return;
        }
        ack("START", true, "finite_digital_output_start_requested_poll_STATUS"); return;
#endif
    }
    if (!std::strncmp(line, "BENCH ", 6)) {
        arm_deadline_us = 0;
        uint32_t lines;
        if (argument_count != 2 || !bytebang_s3::parse_u32(parts[1], lines)
                || lines < 1 || lines > 4096) {
            ack("BENCH", false, "lines_must_be_1_to_4096"); return;
        }
        uint8_t packed[640];
        bytebang::EncoderState state; state.reset();
        const int64_t start = esp_timer_get_time();
        uint32_t checksum = 2166136261U;
        size_t bytes = 0;
        for (unsigned n = 0; n < lines; ++n) {
            const size_t count = bytebang::render_line(config, scene, n / config.total_lines,
                        n % config.total_lines, encoding, state, packed, sizeof(packed));
            if (!count) { ack("BENCH", false, "render_failed"); return; }
            bytes += count;
            for (size_t i = 0; i < count; ++i) checksum = (checksum ^ packed[i]) * 16777619U;
            if ((n & 31U) == 31U) vTaskDelay(1);
        }
        const int64_t elapsed = esp_timer_get_time() - start;
        char buffer[600];
        std::snprintf(buffer, sizeof(buffer),
            "{\"protocol\":\"BYTEBANG/1\",\"ok\":true,\"command\":\"BENCH\","
            "\"source\":\"LIVE_DEVICE\",\"backend\":\"%s\",\"lines\":%u,"
            "\"bytes_generated\":%u,\"elapsed_us\":%" PRId64 ",\"fnv1a\":%" PRIu32 ","
            "\"includes_cooperative_yields\":true,\"waveform_output\":false,"
            "\"heap_free\":%u,\"radio_enabled\":false}",
            BACKEND, static_cast<unsigned>(lines), static_cast<unsigned>(bytes), elapsed, checksum,
            static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL)));
        emit(buffer); return;
    }
    arm_deadline_us = 0;
    ack(requested, false, "unknown_command");
}
} // namespace

extern "C" void app_main() {
    idle_pins();
    usb_serial_jtag_driver_config_t usb = {};
    usb.rx_buffer_size = 512;
    usb.tx_buffer_size = 2048;
    const esp_err_t err = usb_serial_jtag_driver_install(&usb);
    if (err != ESP_OK) { idle_pins(); return; }
    info();
    bytebang_s3::LineReceiver receiver;
    while (true) {
        char c;
        const int count = usb_serial_jtag_read_bytes(&c, 1, pdMS_TO_TICKS(10));
        if (count == 1) {
            const auto event = receiver.push(c);
            if (event == bytebang_s3::LineReceiver::Event::INVALID) {
                arm_deadline_us = 0;
                stop_requested.store(true);
                ack("COMMAND", false, "invalid_line_stop_requested");
                receiver.reset();
            } else if (event == bytebang_s3::LineReceiver::Event::READY) {
                if (receiver.length) command(receiver.text);
                receiver.reset();
            }
        }
        if (worker_done.load() && !renderer_active.load() && frames[0]) release_buffers();
        if (arm_deadline_us && esp_timer_get_time() >= arm_deadline_us) arm_deadline_us = 0;
        vTaskDelay(1);
    }
}
