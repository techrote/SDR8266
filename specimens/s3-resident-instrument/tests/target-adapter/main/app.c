/* Radio-disabled finite service instrument. Build success is not execution. */
#include "sri_tasks.h"
#include "sdkconfig.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
static sri_tasks_context context;
static sri_tasks_report report;
static uint64_t transport_bytes;
static uint32_t transport_crc;
static bool generate(void *user,sri_sample_meta *m,sri_iq8 *x) {
    (void)user;
    for(unsigned i=0;i<m->count;++i) {
        uint64_t n=m->first_index+i;
        x[i]=(sri_iq8){(int8_t)((n*17u+11u)&255u),(int8_t)((n*29u+3u)&255u)};
    }
    return true;
}
static bool process(void *user,const sri_sample_meta *m,const sri_iq8 *x) {
    sri_tasks_context *c=user;
    sri_record_header h={.kind=SRI_RECORD_RAW,.flags=m->flags,.encoding=SRI_ENCODING_IQ8,
        .payload_bytes=m->count*2u,.generation=m->generation,.epoch=m->epoch,.config_id=m->config_id,
        .first_index=m->first_index,.timestamp_us=m->timestamp_us,.sample_rate_hz=m->sample_rate_hz,
        .stride=1,.sample_count=m->count};
    sri_export_result result=sri_export_emit(&c->export_queue,&h,x);
    return result==SRI_EXPORT_OK||result==SRI_EXPORT_FULL;
}
static bool finish(void *user) {(void)user;return true;}
static size_t consume(void *user,const uint8_t *bytes,size_t count) {
    (void)user;
    /* This sink measures framed processing/service, not physical USB goodput. */
    transport_crc=sri_crc32(transport_crc,bytes,count);transport_bytes+=count;
    return count;
}
void app_main(void) {
    sri_tasks_config config;sri_tasks_defaults(&config);
    config.config_id=0x534d4b31u;
#if CONFIG_SPIRAM
    config.memory=SRI_MEMORY_HYBRID;
#endif
    sri_tasks_ops ops={.source_context=NULL,.process_context=&context,.transport_context=NULL,
        .generate=generate,.process=process,.finish=finish,.write=consume};
    bool completed=sri_tasks_run(&context,&config,&ops,&report);
    printf("SRI_ADAPTER {\"status\":\"%s\",\"completed\":%s,\"source\":\"generated\","
        "\"transport\":\"checksum-sink\",\"radio_initialized\":false,"
        "\"generated\":%" PRIu64 ",\"processed\":%" PRIu64 ",\"acquisition_dropped\":%" PRIu64 ","
        "\"transport_bytes\":%" PRIu64 ",\"transport_crc32\":%" PRIu32 ","
        "\"wall_us\":%" PRIu64 ",\"process_p50_upper_us\":%" PRIu32 ","
        "\"process_p99_upper_us\":%" PRIu32 ",\"process_max_us\":%" PRIu32 ","
        "\"internal_allocated\":%" PRIu32 ",\"psram_allocated\":%" PRIu32 ","
        "\"internal_min_since_boot\":%zu,\"psram_min_since_boot\":%zu}\n",
        sri_run_status_name(report.status),completed?"true":"false",
        report.generated_samples,report.processed_samples,report.acquisition_producer.dropped_samples,
        transport_bytes,transport_crc,report.wall_us,
        sri_latency_quantile_upper(&report.processing_time,500),
        sri_latency_quantile_upper(&report.processing_time,990),report.processing_time.max_us,
        report.allocated_internal_bytes,report.allocated_psram_bytes,
        report.minimum_internal_free_since_boot,report.minimum_psram_free_since_boot);
    if(!report.cleanup_safe) return;
    /* Explicit allocation-refusal rehearsal; never reaches task creation. */
    config.generation++;config.fail_allocation_number=1;
    bool refused=!sri_tasks_run(&context,&config,&ops,&report)&&report.status==SRI_RUN_ALLOCATION_REFUSED;
    printf("SRI_ADMISSION {\"injected_refusal\":%s,\"cleanup_safe\":%s}\n",
        refused?"true":"false",report.cleanup_safe?"true":"false");
}
