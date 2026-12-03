/*
 * Radio-disabled ESP32-S3 DSP comparison specimen.
 *
 * It intentionally links only the USB Serial/JTAG, clock, heap and system
 * components. There are no Wi-Fi, PHY, transmit, receive or ADC calls.
 * The FIR fixture is copied from SDR8266 foundation diagnostic 0.1.3.
 */
#include <inttypes.h>
#include <math.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/usb_serial_jtag.h"
#include "esp_chip_info.h"
#include "esp_cpu.h"
#include "esp_flash.h"
#include "esp_heap_caps.h"
#include "esp_rom_crc.h"
#include "esp_system.h"
#include "esp_private/esp_clk.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#ifndef S3DSPBENCH_SOURCE_DIGEST
#error "CMake must provide the source digest"
#endif

#define DSPBENCH_VERSION "0.1.0"
#define DSP_SAMPLES 256u
#define DSP_TAPS 17u
#define DSP_PADDING (DSP_TAPS - 1u)
#define DSP_REPETITIONS 8u
#define DSP_TRIALS 7u

static const float kFloatTaps[DSP_TAPS] = {
    0.00311301068f, 0.00356453967f, -0.00282061287f, -0.0219401094f,
    -0.03296522f, 0.0094802757f, 0.124059175f, 0.258210342f,
    0.318597199f, 0.258210342f, 0.124059175f, 0.0094802757f,
    -0.03296522f, -0.0219401094f, -0.00282061287f, 0.00356453967f,
    0.00311301068f,
};

static const int16_t kQ15Taps[DSP_TAPS] = {
    102, 117, -92, -719, -1080, 311, 4065, 8461, 10440,
    8461, 4065, 311, -1080, -719, -92, 117, 102,
};

static int16_t s_input_q15[DSP_SAMPLES + DSP_PADDING];
static float s_input_float[DSP_SAMPLES + DSP_PADDING];
static int16_t s_output_q15[DSP_SAMPLES];
static float s_output_float[DSP_SAMPLES];

static size_t internal_free(void) {
    return heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
}

static size_t internal_largest(void) {
    return heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
}

static size_t internal_minimum(void) {
    return heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
}

static bool write_all(const void *src, size_t size) {
    const uint8_t *bytes = src;
    while (size != 0u) {
        const size_t chunk = size > 1024u ? 1024u : size;
        const int written = usb_serial_jtag_write_bytes(bytes, chunk, pdMS_TO_TICKS(1000));
        if (written <= 0 || (size_t)written > chunk) return false;
        bytes += (size_t)written;
        size -= (size_t)written;
    }
    return true;
}

static void output_line(const char *fmt, ...) {
    char line[1024];
    va_list args;
    va_start(args, fmt);
    const int length = vsnprintf(line, sizeof(line) - 1u, fmt, args);
    va_end(args);
    if (length < 0 || (size_t)length >= sizeof(line) - 1u) return;
    line[length] = '\n';
    (void)write_all(line, (size_t)length + 1u);
}

static void prepare_input(void) {
    memset(s_input_q15, 0, sizeof(s_input_q15));
    memset(s_input_float, 0, sizeof(s_input_float));
    uint32_t state = 0x8266u;
    for (size_t i = 0; i < DSP_SAMPLES; ++i) {
        state = state * 1664525u + 1013904223u;
        const int16_t raw = (int16_t)(state >> 16u);
        const int16_t sample = (int16_t)(((int32_t)raw * 3) / 8);
        s_input_q15[DSP_PADDING + i] = sample;
        s_input_float[DSP_PADDING + i] = (float)sample / 32768.0f;
    }
}

__attribute__((noinline)) static void run_float_fir(uint8_t repetitions) {
    for (uint8_t repeat = 0; repeat < repetitions; ++repeat) {
        for (size_t i = 0; i < DSP_SAMPLES; ++i) {
            float accumulator = 0.0f;
            for (size_t tap = 0; tap < DSP_TAPS; ++tap) {
                accumulator += s_input_float[DSP_PADDING + i - tap] * kFloatTaps[tap];
            }
            s_output_float[i] = accumulator;
        }
    }
}

__attribute__((noinline)) static void run_q15_fir(uint8_t repetitions) {
    for (uint8_t repeat = 0; repeat < repetitions; ++repeat) {
        for (size_t i = 0; i < DSP_SAMPLES; ++i) {
            int32_t accumulator = 0;
            for (size_t tap = 0; tap < DSP_TAPS; ++tap) {
                accumulator += (int32_t)s_input_q15[DSP_PADDING + i - tap] *
                               (int32_t)kQ15Taps[tap];
            }
            const int32_t rounded = accumulator >= 0 ? accumulator + 16384 : accumulator - 16384;
            s_output_q15[i] = (int16_t)(rounded / 32768);
        }
    }
}

static uint32_t crc32(const void *data, size_t size) {
    return esp_rom_crc32_le(0u, (const uint8_t *)data, (uint32_t)size);
}

static void send_info(void) {
    esp_chip_info_t chip;
    uint32_t flash_bytes = 0;
    esp_chip_info(&chip);
    const esp_err_t flash_status = esp_flash_get_size(NULL, &flash_bytes);
    output_line(
        "S3DSP {\"schema\":1,\"type\":\"info\",\"profile\":\"s3-dspbench\","
        "\"version\":\"%s\",\"source_digest\":\"%s\",\"idf_version\":\"%s\","
        "\"compiler\":\"%s\",\"optimization\":\"-O2 -fno-fast-math -ffp-contract=off\","
        "\"chip\":\"ESP32-S3\",\"chip_revision\":%d,\"cores\":%d,"
        "\"cpu_hz\":%d,\"flash_bytes\":%" PRIu32 ",\"flash_read_status\":%d,"
        "\"core_id\":%d,\"init_mode\":\"none\",\"wifi_driver_initialized\":false,"
        "\"phy_initialized\":false,\"rf_init_called\":false,"
        "\"internal_free_8bit\":%zu,\"internal_largest_8bit\":%zu,"
        "\"internal_minimum_8bit\":%zu}",
        DSPBENCH_VERSION, S3DSPBENCH_SOURCE_DIGEST, esp_get_idf_version(), __VERSION__,
        chip.revision, chip.cores, esp_clk_cpu_freq(), flash_bytes, (int)flash_status,
        xPortGetCoreID(), internal_free(), internal_largest(), internal_minimum());
}

static uint32_t min_u32(const uint32_t *v, size_t n) {
    uint32_t out = UINT32_MAX;
    for (size_t i = 0; i < n; ++i) if (v[i] < out) out = v[i];
    return out;
}

static uint32_t max_u32(const uint32_t *v, size_t n) {
    uint32_t out = 0u;
    for (size_t i = 0; i < n; ++i) if (v[i] > out) out = v[i];
    return out;
}

static uint32_t median_u32(const uint32_t *values, size_t n) {
    uint32_t sorted[DSP_TRIALS];
    memcpy(sorted, values, n * sizeof(values[0]));
    for (size_t i = 1; i < n; ++i) {
        const uint32_t value = sorted[i];
        size_t j = i;
        while (j > 0u && sorted[j - 1u] > value) {
            sorted[j] = sorted[j - 1u];
            --j;
        }
        sorted[j] = value;
    }
    return sorted[n / 2u];
}

static void format_cycles(char *out, size_t out_size, const uint32_t *values) {
    size_t used = 0u;
    if (out_size == 0u) return;
    out[0] = '\0';
    for (size_t i = 0; i < DSP_TRIALS; ++i) {
        const int n = snprintf(out + used, out_size - used, "%s%" PRIu32,
                               i == 0u ? "" : ",", values[i]);
        if (n < 0 || (size_t)n >= out_size - used) {
            out[0] = '\0';
            return;
        }
        used += (size_t)n;
    }
}

static void run_benchmark(void) {
    uint32_t float_cycles[DSP_TRIALS];
    uint32_t q15_cycles[DSP_TRIALS];
    prepare_input();
    const size_t free_before = internal_free();
    const size_t largest_before = internal_largest();

    run_float_fir(1u);
    run_q15_fir(1u);
    taskYIELD();
    for (size_t trial = 0; trial < DSP_TRIALS; ++trial) {
        uint32_t start;
        if ((trial & 1u) == 0u) {
            start = esp_cpu_get_cycle_count();
            run_float_fir(DSP_REPETITIONS);
            float_cycles[trial] = esp_cpu_get_cycle_count() - start;
            taskYIELD();
            start = esp_cpu_get_cycle_count();
            run_q15_fir(DSP_REPETITIONS);
            q15_cycles[trial] = esp_cpu_get_cycle_count() - start;
        } else {
            start = esp_cpu_get_cycle_count();
            run_q15_fir(DSP_REPETITIONS);
            q15_cycles[trial] = esp_cpu_get_cycle_count() - start;
            taskYIELD();
            start = esp_cpu_get_cycle_count();
            run_float_fir(DSP_REPETITIONS);
            float_cycles[trial] = esp_cpu_get_cycle_count() - start;
        }
        taskYIELD();
    }

    float squared_error = 0.0f;
    float peak_error = 0.0f;
    for (size_t i = 0; i < DSP_SAMPLES; ++i) {
        const float error = s_output_float[i] - ((float)s_output_q15[i] / 32768.0f);
        squared_error += error * error;
        if (fabsf(error) > peak_error) peak_error = fabsf(error);
    }
    const float rms_error_lsb = sqrtf(squared_error / (float)DSP_SAMPLES) * 32768.0f;
    const uint32_t rms_error_micro_lsb = (uint32_t)(rms_error_lsb * 1000000.0f + 0.5f);
    const uint32_t peak_error_micro_lsb = (uint32_t)(peak_error * 32768.0f * 1000000.0f + 0.5f);
    const size_t free_after = internal_free();
    const size_t largest_after = internal_largest();
    char float_text[128], q15_text[128];
    format_cycles(float_text, sizeof(float_text), float_cycles);
    format_cycles(q15_text, sizeof(q15_text), q15_cycles);

    output_line(
        "S3DSP {\"schema\":1,\"type\":\"dspbench\",\"profile\":\"s3-dspbench\","
        "\"version\":\"%s\",\"source_digest\":\"%s\",\"trials\":%u,"
        "\"repetitions\":%u,\"samples\":%u,\"taps\":%u,\"cpu_hz\":%d,"
        "\"core_id\":%d,\"float_cycles\":[%s],\"q15_cycles\":[%s],"
        "\"input_crc32\":\"%08" PRIx32 "\",\"float_output_crc32\":\"%08" PRIx32 "\","
        "\"q15_output_crc32\":\"%08" PRIx32 "\",\"error_rms_micro_lsb\":%" PRIu32 ","
        "\"error_peak_micro_lsb\":%" PRIu32 ",\"float_scratch_bytes\":%zu,"
        "\"q15_scratch_bytes\":%zu,\"internal_free_before\":%zu,"
        "\"internal_free_after\":%zu,\"internal_largest_before\":%zu,"
        "\"internal_largest_after\":%zu,\"float_cycles_min\":%" PRIu32 ","
        "\"float_cycles_median\":%" PRIu32 ",\"float_cycles_max\":%" PRIu32 ","
        "\"q15_cycles_min\":%" PRIu32 ",\"q15_cycles_median\":%" PRIu32 ","
        "\"q15_cycles_max\":%" PRIu32 "}",
        DSPBENCH_VERSION, S3DSPBENCH_SOURCE_DIGEST, DSP_TRIALS, DSP_REPETITIONS,
        DSP_SAMPLES, DSP_TAPS, esp_clk_cpu_freq(), xPortGetCoreID(), float_text, q15_text,
        crc32(s_input_q15, sizeof(s_input_q15)),
        crc32(s_output_float, sizeof(s_output_float)),
        crc32(s_output_q15, sizeof(s_output_q15)), rms_error_micro_lsb,
        peak_error_micro_lsb, sizeof(s_input_float) + sizeof(s_output_float),
        sizeof(s_input_q15) + sizeof(s_output_q15), free_before, free_after,
        largest_before, largest_after,
        min_u32(float_cycles, DSP_TRIALS), median_u32(float_cycles, DSP_TRIALS),
        max_u32(float_cycles, DSP_TRIALS), min_u32(q15_cycles, DSP_TRIALS),
        median_u32(q15_cycles, DSP_TRIALS), max_u32(q15_cycles, DSP_TRIALS));
}

static void handle_line(const char *line) {
    if (strcmp(line, "S3DSP INFO") == 0) {
        send_info();
    } else if (strcmp(line, "S3DSP DSPBENCH") == 0) {
        run_benchmark();
    } else {
        output_line("S3DSP {\"schema\":1,\"type\":\"error\",\"reason\":\"unknown_command\"}");
    }
}

void app_main(void) {
    usb_serial_jtag_driver_config_t usb = {
        .tx_buffer_size = 8192u,
        .rx_buffer_size = 512u,
    };
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usb));

    char line[96];
    size_t length = 0u;
    bool overflow = false;
    for (;;) {
        uint8_t byte;
        if (usb_serial_jtag_read_bytes(&byte, 1u, portMAX_DELAY) != 1) continue;
        if (byte == '\r') continue;
        if (byte == '\n') {
            line[length] = '\0';
            if (overflow) {
                output_line("S3DSP {\"schema\":1,\"type\":\"error\",\"reason\":\"line_too_long\"}");
            } else if (length != 0u) {
                handle_line(line);
            }
            length = 0u;
            overflow = false;
        } else if (length + 1u < sizeof(line)) {
            line[length++] = (char)byte;
        } else {
            overflow = true;
        }
    }
}
