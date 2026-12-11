#include "sri_source_benchmark.h"
#include "sri_signal_fast.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define SOURCE_REPEATS 33u
static volatile uint32_t source_checksum;
static int compare_us(const void *a,const void *b) {
    uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;
    return x<y?-1:x>y?1:0;
}
static void timing(const char *label,uint64_t *values) {
    uint64_t sum=0;for(unsigned i=0;i<SOURCE_REPEATS;i++)sum+=values[i];
    qsort(values,SOURCE_REPEATS,sizeof(*values),compare_us);
    printf("\"%s\":{\"sum_us\":%" PRIu64 ",\"p50_us\":%" PRIu64
        ",\"p95_us\":%" PRIu64 ",\"p99_us\":%" PRIu64 ",\"max_us\":%" PRIu64 "}",
        label,sum,values[SOURCE_REPEATS/2],values[SOURCE_REPEATS*95/100],
        values[SOURCE_REPEATS*99/100],values[SOURCE_REPEATS-1]);
}
bool sri_source_benchmark_run(void) {
    sri_signal_fast *source=heap_caps_malloc(sizeof(*source),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
    sri_iq8 *pairs=heap_caps_malloc(1024*sizeof(*pairs),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
    if(!source || !pairs) {
        free(source);free(pairs);
        printf("SRI_BENCH {\"kind\":\"source_generator\",\"status\":\"ALLOCATION_REFUSED\"}\n");
        return false;
    }
    bool all=true;
    for(unsigned k=0;k<2;k++) {
        sri_signal_kind kind=k?SRI_SIGNAL_MULTITONE:SRI_SIGNAL_EVENT;
        uint64_t analytic[SOURCE_REPEATS],lookup[SOURCE_REPEATS];
        int64_t start=esp_timer_get_time();bool okay=sri_signal_fast_init(source,kind);
        uint64_t init_us=(uint64_t)(esp_timer_get_time()-start);
        unsigned completed=0;
        for(unsigned rep=0;rep<SOURCE_REPEATS && okay;rep++) {
            uint64_t first=(rep&1u?31250u:0u)+rep*17u;
            for(unsigned order=0;order<2;order++) {
                bool use_lookup=((rep+order)&1u)!=0;
                start=esp_timer_get_time();
                if(use_lookup) {
                    okay=sri_signal_fast_generate(source,8266,125000,first,pairs+512,512);
                    lookup[rep]=(uint64_t)(esp_timer_get_time()-start);
                } else {
                    sri_signal_generate(kind,8266,125000,first,pairs,512);
                    analytic[rep]=(uint64_t)(esp_timer_get_time()-start);
                }
            }
            if(memcmp(pairs,pairs+512,512*sizeof(*pairs)))okay=false;
            source_checksum=(source_checksum^(uint8_t)pairs[rep].i)*16777619u;
            completed++;vTaskDelay(1);
        }
        printf("SRI_BENCH {\"kind\":\"source_generator\",\"status\":\"%s\","
            "\"signal\":\"%s\",\"source\":\"generated\",\"pairs_per_repetition\":512,"
            "\"repetitions\":%u,\"byte_identical\":%s,\"warmup_repetitions\":0,"
            "\"lookup_state_bytes\":%zu,\"lookup_initialization_us\":%" PRIu64,
            okay?"PASS":"FAIL",sri_signal_name(kind),completed,okay?"true":"false",sizeof(*source),init_us);
        if(okay) {printf(",");timing("analytic",analytic);printf(",");timing("lookup",lookup);}
        printf(",\"call_order\":\"alternating_analytic_lookup\","
            "\"timing_scope\":\"observed_generator_wall_time_including_preemption\"}\n");
        all&=okay;
    }
    free(source);free(pairs);return all;
}
