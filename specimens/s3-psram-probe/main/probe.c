#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "esp_heap_caps.h"
#include "esp_memory_utils.h"
#include "esp_psram.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

/* No Wi-Fi, PHY, NVS or flash-write calls. Ordinary malloc remains internal.
 * Injections return before allocation; neither allocation path starts radio. */
static void *telemetry_allocate(size_t bytes, bool inject_failure) {
    if (inject_failure) return NULL;
    return heap_caps_calloc(1, bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
}

static void info(void) {
    printf("SPROBE {\"type\":\"info\",\"profile\":\"s3-psram-probe-0.1.0\","
           "\"sdk\":\"%s\",\"mode\":\"quad\",\"clock_mhz\":40,"
           "\"initialized\":%s,\"physical_bytes\":%u,\"heap_total\":%u,"
           "\"heap_free\":%u,\"heap_largest\":%u,\"radio_initialized\":false}\n",
           esp_get_idf_version(), esp_psram_is_initialized() ? "true" : "false",
           (unsigned)esp_psram_get_size(),
           (unsigned)heap_caps_get_total_size(MALLOC_CAP_SPIRAM),
           (unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM),
           (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM));
}

static uint8_t pattern(size_t index, unsigned pass) {
    return (uint8_t)((index * 73u + (index >> 8) * 19u + pass * 97u) ^ (index >> 16));
}

static void test_block(size_t bytes, bool inject_failure) {
    const size_t free_before = heap_caps_get_free_size(MALLOC_CAP_SPIRAM);
    const int64_t start = esp_timer_get_time();
    uint8_t *p = telemetry_allocate(bytes, inject_failure);
    if (!p) {
        printf("SPROBE {\"type\":\"allocation\",\"bytes\":%u,\"injected\":%s,"
               "\"allocated\":false,\"radio_initialized\":false}\n",
               (unsigned)bytes, inject_failure ? "true" : "false");
        return;
    }
    const bool external = esp_ptr_external_ram(p) && esp_ptr_external_ram(p + bytes - 1);
    uint32_t zero_errors = 0;
    for (size_t i = 0; i < bytes; ++i) if (p[i] != 0) ++zero_errors;
    for (unsigned pass = 0; pass < 3; ++pass) {
        for (size_t i = 0; i < bytes; ++i) p[i] = pattern(i, pass);
        /* The 1 MiB case exceeds cache size, exercising physical storage. */
        uint32_t errors = 0, fnv = 2166136261u;
        for (size_t i = 0; i < bytes; ++i) {
            const uint8_t value = ((volatile uint8_t *)p)[i];
            if (value != pattern(i, pass)) ++errors;
            fnv = (fnv ^ value) * 16777619u;
        }
        printf("SPROBE {\"type\":\"block\",\"bytes\":%u,\"pass\":%u,"
               "\"external\":%s,\"zero_errors\":%" PRIu32 ",\"errors\":%" PRIu32 ","
               "\"fnv1a32\":%" PRIu32 ",\"radio_initialized\":false}\n",
               (unsigned)bytes, pass, external ? "true" : "false", zero_errors, errors, fnv);
    }
    free(p);
    printf("SPROBE {\"type\":\"released\",\"bytes\":%u,\"elapsed_us\":%" PRId64 ","
           "\"heap_free_before\":%u,\"heap_free_after\":%u}\n", (unsigned)bytes,
           esp_timer_get_time() - start, (unsigned)free_before,
           (unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
}

void app_main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    vTaskDelay(pdMS_TO_TICKS(1500));
    info();
    char line[64];
    while (true) {
        if (!fgets(line, sizeof(line), stdin)) {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (!strncmp(line, "INFO?", 5)) info();
        else if (!strncmp(line, "TEST", 4)) {
            test_block(14536, false);
            test_block(65536, false);
            test_block(1048576, false);
            printf("SPROBE {\"type\":\"done\",\"radio_initialized\":false}\n");
        } else if (!strncmp(line, "FAIL", 4)) test_block(14536, true);
    }
}
