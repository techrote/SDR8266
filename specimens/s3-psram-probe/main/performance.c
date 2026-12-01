#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "esp_cpu.h"
#include "esp_heap_caps.h"
#include "esp_memory_utils.h"
#include "esp_psram.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

/* Workload-specific cache-backed CPU tests; no Wi-Fi, PHY or flash writes.
 * Report raw cycles rather than asserting PSRAM/USB throughput equivalence. */
#define EVENTS 1200u
#define WORDS (EVENTS * 3u)
#define REPETITIONS 31u
#define EVICTION_WORDS (128u * 1024u / 4u)
static portMUX_TYPE bench_lock = portMUX_INITIALIZER_UNLOCKED;
static volatile uint32_t sink;

static int compare(const void *a, const void *b) {
    uint32_t x = *(const uint32_t *)a, y = *(const uint32_t *)b;
    return (x > y) - (x < y);
}

static void measure(const char *memory, bool cold, volatile uint32_t *p,
                    volatile uint32_t *eviction) {
    uint32_t cycles[REPETITIONS], errors = 0;
    /* Warm the kernel and destination before collecting the warm case. */
    for (unsigned i = 0; i < WORDS; ++i) p[i] = i;
    for (unsigned rep = 0; rep < REPETITIONS; ++rep) {
        if (cold) {
            uint32_t checksum = 0;
            for (unsigned i = 0; i < EVICTION_WORDS; i += 8u) checksum ^= eviction[i];
            sink ^= checksum; /* cache churn excluded from timed region */
        }
        portENTER_CRITICAL(&bench_lock);
        const uint32_t start = esp_cpu_get_cycle_count();
        for (unsigned event = 0; event < EVENTS; ++event) {
            p[event * 3u] = event + rep;
            p[event * 3u + 1u] = event * 512u;
            p[event * 3u + 2u] = 0x01000530u;
        }
        cycles[rep] = esp_cpu_get_cycle_count() - start;
        portEXIT_CRITICAL(&bench_lock);
        for (unsigned event = 0; event < EVENTS; ++event) {
            if (p[event * 3u] != event + rep || p[event * 3u + 1u] != event * 512u ||
                p[event * 3u + 2u] != 0x01000530u) ++errors;
        }
    }
    qsort(cycles, REPETITIONS, sizeof(cycles[0]), compare);
    printf("MPERF {\"type\":\"record_write\",\"memory\":\"%s\",\"cache\":\"%s\","
           "\"records\":%u,\"bytes\":%u,\"repetitions\":%u,\"errors\":%" PRIu32 ","
           "\"min_cycles\":%" PRIu32 ",\"median_cycles\":%" PRIu32 ",\"max_cycles\":%" PRIu32 "}\n",
           memory, cold ? "evicted" : "warm", EVENTS, WORDS * 4u, REPETITIONS,
           errors, cycles[0], cycles[REPETITIONS / 2], cycles[REPETITIONS - 1]);
}

static void streaming(const char *memory, volatile uint32_t *p) {
    const unsigned words = 65536u / 4u;
    uint32_t cycles[REPETITIONS], errors = 0;
    for (unsigned rep = 0; rep < REPETITIONS; ++rep) {
        portENTER_CRITICAL(&bench_lock);
        const uint32_t start = esp_cpu_get_cycle_count();
        for (unsigned i = 0; i < words; ++i) p[i] = i ^ rep;
        cycles[rep] = esp_cpu_get_cycle_count() - start;
        portEXIT_CRITICAL(&bench_lock);
        for (unsigned i = 0; i < words; ++i) if (p[i] != (i ^ rep)) ++errors;
    }
    qsort(cycles, REPETITIONS, sizeof(cycles[0]), compare);
    printf("MPERF {\"type\":\"stream_write\",\"memory\":\"%s\",\"bytes\":65536,"
           "\"repetitions\":%u,\"errors\":%" PRIu32 ",\"min_cycles\":%" PRIu32 ","
           "\"median_cycles\":%" PRIu32 ",\"max_cycles\":%" PRIu32 "}\n",
           memory, REPETITIONS, errors, cycles[0], cycles[REPETITIONS / 2], cycles[REPETITIONS - 1]);
}

void app_main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    vTaskDelay(pdMS_TO_TICKS(1500));
    char line[32];
    while (true) {
        if (!fgets(line, sizeof(line), stdin)) {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (!strncmp(line, "INFO?", 5)) {
            printf("MPERF {\"type\":\"info\",\"profile\":\"s3-quad-psram-perf-0.1.0\","
                   "\"cpu_mhz\":%u,\"psram_mhz\":40,\"initialized\":%s,"
                   "\"physical_bytes\":%u,\"radio_initialized\":false}\n",
                   CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ, esp_psram_is_initialized() ? "true" : "false",
                   (unsigned)esp_psram_get_size());
        } else if (!strncmp(line, "BENCH", 5)) {
            uint32_t *internal = heap_caps_malloc(65536u, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
            uint32_t *external = heap_caps_malloc(65536u, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
            uint32_t *eviction = heap_caps_calloc(EVICTION_WORDS, 4u, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
            if (!internal || !external || !eviction || !esp_ptr_internal(internal) ||
                !esp_ptr_external_ram(external) || !esp_ptr_external_ram(eviction)) {
                printf("MPERF {\"type\":\"error\",\"error\":\"allocation_or_placement\"}\n");
            } else {
                measure("internal", false, internal, eviction);
                measure("psram", false, external, eviction);
                measure("psram", true, external, eviction);
                measure("internal", true, internal, eviction);
                streaming("internal", internal);
                streaming("psram", external);
            }
            free(internal); free(external); free(eviction);
            printf("MPERF {\"type\":\"done\",\"radio_initialized\":false}\n");
        }
    }
}
