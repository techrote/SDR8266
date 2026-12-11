/* Finite radio-disabled workload instrument. No receiver or Wi-Fi startup. */
#include "sri_graph.h"
#include "sri_signal.h"
#include "sri_signal_fast.h"
#include "sri_tasks.h"
#if SRI_PROFILE_ID == 7
#include "sri_dsp_benchmark.h"
#include "sri_source_benchmark.h"
#endif
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include "esp_heap_caps.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    sri_tasks_context tasks;
    sri_graph graph;
    sri_tasks_report report;
    sri_signal_kind signal;
    sri_signal_fast source;
    void *hot,*cold;
    size_t hot_bytes,cold_bytes;
} run_state;
static bool generate(void *p,sri_sample_meta *m,sri_iq8 *x){
    run_state *r=p;
#if SRI_USE_LOOKUP
    return sri_signal_fast_generate(&r->source,8266,m->sample_rate_hz,m->first_index,x,m->count);
#else
    sri_signal_generate(r->signal,8266,m->sample_rate_hz,m->first_index,x,m->count);return true;
#endif
}
static bool validate_source(run_state *r,uint32_t rate) {
    if(!sri_signal_fast_init(&r->source,r->signal)) return false;
    sri_iq8 expected[256],actual[256];
    for(unsigned k=0;k<2;k++) {
        uint64_t first=k?rate/4u:0;
        sri_signal_generate(r->signal,8266,rate,first,expected,256);
        if(!sri_signal_fast_generate(&r->source,8266,rate,first,actual,256) ||
            memcmp(expected,actual,sizeof(expected))) return false;
    }
    return true;
}
static bool process(void *p,const sri_sample_meta *m,const sri_iq8 *x){
    return sri_graph_feed(&((run_state*)p)->graph,m,x);
}
static bool finish(void *p){return sri_graph_finish(&((run_state*)p)->graph);}
static bool emit(void *p,const sri_record_header *h,const void *x){
    return sri_export_emit(&((run_state*)p)->tasks.export_queue,h,x)==SRI_EXPORT_OK;
}
static size_t write_usb(void *p,const uint8_t *x,size_t n){
    (void)p;int written=usb_serial_jtag_write_bytes(x,n,0);return written>0?(size_t)written:0;
}
static void histogram(const char *name,const sri_latency_histogram *h){
    printf("\"%s\":{\"count\":%" PRIu64 ",\"sum_us\":%" PRIu64
        ",\"p50_upper_us\":%" PRIu32 ",\"p95_upper_us\":%" PRIu32
        ",\"p99_upper_us\":%" PRIu32 ",\"max_us\":%" PRIu32 "}",
        name,h->count,h->sum_us,sri_latency_quantile_upper(h,500),
        sri_latency_quantile_upper(h,950),sri_latency_quantile_upper(h,990),h->max_us);
}
static void distribution(const char *name,const uint64_t *bins,unsigned count) {
    printf("\"%s\":[",name);
    for(unsigned i=0;i<count;i++)printf("%s%" PRIu64,i?",":"",bins[i]);
    printf("]");
}
static void report(run_state *r,uint32_t rate,uint32_t generation,size_t dsp_delta){
    sri_tasks_report *t=&r->report;
    printf("\nSRI_TARGET {\"schema\":\"sri-target-service/2\",\"source\":\"GENERATED\","
        "\"source_commit\":\"%s\",\"profile\":\"%s\",\"memory\":\"%s\","
        "\"source_generator\":\"%s\",\"power_backend\":\"%s\",\"owner_state_bytes\":%zu,\"source_state_bytes\":%zu,"
        "\"rate_workload_hz\":%" PRIu32 ",\"generation\":%" PRIu32 ",\"status\":\"%s\","
        "\"accounting_valid\":%s,\"cleanup_safe\":%s,\"wall_us\":%" PRIu64
        ",\"generated_samples\":%" PRIu64 ",\"processed_samples\":%" PRIu64
        ",\"discarded_samples\":%" PRIu64 ",\"queue_refused_blocks\":%" PRIu64
        ",\"queue_high_water_blocks\":%" PRIu32 ",\"graph_state_bytes\":%zu,"
        "\"hot_workspace_bytes\":%zu,\"cold_retention_bytes\":%zu,"
        "\"esp_dsp_init_internal_delta_bytes\":%zu,\"task_internal_bytes\":%" PRIu32
        ",\"task_psram_bytes\":%" PRIu32 ",\"psram_physical_bytes\":%" PRIu32
        ",\"initial_internal_free\":%zu,\"admitted_internal_free\":%zu,"
        "\"min_internal_free_since_boot\":%zu,\"min_psram_free_since_boot\":%zu,"
        "\"stack_min_free_bytes\":[%" PRIu32 ",%" PRIu32 ",%" PRIu32 "],",
        SRI_SOURCE_COMMIT,SRI_PROFILE_NAME,SRI_MEMORY_NAME,SRI_GENERATOR_NAME,SRI_POWER_NAME,sizeof(*r),sizeof(r->source),
        rate,generation,sri_run_status_name(t->status),
        t->accounting_valid?"true":"false",t->cleanup_safe?"true":"false",t->wall_us,
        t->generated_samples,t->processed_samples,t->discarded_samples,
        t->acquisition_producer.refused_full,t->acquisition_producer.high_water_blocks,sizeof(r->graph),
        r->hot_bytes,r->cold_bytes,dsp_delta,t->allocated_internal_bytes,t->allocated_psram_bytes,
        t->psram_physical_bytes,t->initial_internal_free,t->admitted_internal_free,
        t->minimum_internal_free_since_boot,t->minimum_psram_free_since_boot,
        t->task_stack_min_free_bytes[0],t->task_stack_min_free_bytes[1],t->task_stack_min_free_bytes[2]);
    printf("\"finish_complete\":%s,\"finish_calls\":%" PRIu64 ",\"finish_us\":%" PRIu64
        ",\"acquisition_pending_blocks\":%" PRIu32 ",\"concurrent\":%s,"
        "\"queue_histogram_buckets\":\"0,1,2,3-4,5-8,...,129-256\",",
        t->finish_complete?"true":"false",t->finish_calls,t->finish_us,t->acquisition_pending_blocks,
        r->tasks.config.concurrent?"true":"false");
    printf("\"completed\":%s,\"generated_blocks\":%" PRIu64
        ",\"source_calls\":%" PRIu64 ",\"source_callback_failures\":%" PRIu64
        ",\"source_invalid_replies\":%" PRIu64 ",\"source_rejected_blocks\":%" PRIu64
        ",\"source_rejected_samples\":%" PRIu64 ",\"acquisition_pending_samples\":%" PRIu64
        ",\"acquisition_offered_samples\":%" PRIu64 ",\"acquisition_published_samples\":%" PRIu64
        ",\"acquisition_dropped_samples\":%" PRIu64 ",\"acquisition_consumed_samples\":%" PRIu64
        ",\"process_failures\":%" PRIu64 ",\"export_invalid_records\":%" PRIu64 ",",
        t->completed?"true":"false",t->generated_blocks,t->source_calls,t->source_callback_failures,
        t->source_invalid_replies,t->source_rejected_blocks,t->source_rejected_samples,
        t->acquisition_pending_samples,t->acquisition_producer.offered_samples,
        t->acquisition_producer.published_samples,t->acquisition_producer.dropped_samples,
        t->acquisition_consumer.consumed_samples,t->process_failures,t->export_invalid_records);
    distribution("queue_occupancy_per_offer",t->acquisition_producer.occupancy_histogram,10);printf(",");
    histogram("generation_time",&t->generation_time);printf(",");
    histogram("processing",&t->processing_time);printf(",");
    histogram("queue_residence",&t->queue_residence);printf(",");
    histogram("source_lateness",&t->source_lateness);
    printf(",\"export_acceptance_scope\":\"USB_DRIVER_ENQUEUE_REQUIRES_HOST_CRC_RECEIPT\",\"lanes\":[");
    for(unsigned i=0;i<SRI_LANE_COUNT;i++){
        printf("%s{\"lane\":%u,\"offered\":%" PRIu64 ",\"enqueued\":%" PRIu64
            ",\"refused\":%" PRIu64 ",\"driver_accepted_bytes\":%" PRIu64
            ",\"pending_bytes\":%" PRIu32 ",\"pending_records\":%" PRIu64
            ",\"high_water_bytes\":%" PRIu32 ",",
            i?",":"",i,t->export_producer[i].offered_records,t->export_producer[i].enqueued_records,
            t->export_producer[i].refused_records,t->export_consumer[i].accepted_bytes,
            t->export_pending_bytes[i],t->export_pending_records[i],t->export_producer[i].high_water_bytes);
        distribution("occupancy_per_offer_log2",t->export_producer[i].occupancy_histogram,32);printf("}");
    }
    printf("]}\n");
}
void app_main(void){
    usb_serial_jtag_driver_config_t usb={.tx_buffer_size=4096,.rx_buffer_size=256};
    if(usb_serial_jtag_driver_install(&usb)!=ESP_OK){
        printf("SRI_TARGET {\"status\":\"USB_DRIVER_REFUSED\",\"radio\":\"off\"}\n");return;
    }
    /* Prevent console writes from bypassing the driver's binary TX ordering.
     * Pinned VFS caps absent-host waits; worker callbacks never print. */
    usb_serial_jtag_vfs_use_driver();
    usb_serial_jtag_vfs_set_tx_line_endings(ESP_LINE_ENDINGS_LF);
    printf("SRI_TARGET {\"schema\":\"sri-target-application/1\",\"status\":\"APPLICATION_START\","
        "\"source_commit\":\"%s\",\"source_dirty\":%s,\"profile\":\"%s\","
        "\"memory\":\"%s\",\"source\":\"GENERATED\",\"radio\":\"off\","
        "\"source_generator\":\"%s\",\"power_backend\":\"%s\","
        "\"image_identity\":\"match_external_build_receipt\"}\n",
        SRI_SOURCE_COMMIT,SRI_SOURCE_DIRTY?"true":"false",SRI_PROFILE_NAME,SRI_MEMORY_NAME,SRI_GENERATOR_NAME,SRI_POWER_NAME);
#if SRI_PROFILE_ID == 7
    if(!sri_source_benchmark_run() || !sri_dsp_benchmark_run()){
        printf("SRI_TARGET {\"status\":\"NUMERICAL_FAILURE\",\"radio\":\"off\"}\n");return;
    }
    const uint32_t rates[]={32000,64000,125000,250000,500000};
#else
    const uint32_t rates[]={SRI_SAMPLE_RATE};
#endif
    const unsigned modes=2; /* same generated workloads, sequential then dual-core */
    for(unsigned mode=0;mode<modes;mode++)
    for(unsigned k=0;k<sizeof(rates)/sizeof(rates[0]);k++){
        uint32_t rate=rates[k];sri_graph_config gc=sri_graph_defaults((sri_profile)SRI_PROFILE_ID);
        gc.sample_rate_hz=rate;gc.stats_every_samples=rate;gc.power_backend=(sri_power_backend)SRI_POWER_ID;
        for(unsigned c=0;c<SRI_GRAPH_CHANNELS;c++)gc.centers_hz[c]*=(float)rate/125000.0f;
        size_t before=heap_caps_get_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
#if SRI_USE_ESP_DSP
        if(!sri_fft_esp_init(gc.fft_size)){printf("SRI_TARGET {\"status\":\"DSP_INIT_REFUSED\"}\n");break;}
        gc.fft_backend=sri_fft_esp;
#endif
        size_t after=heap_caps_get_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
        size_t delta=before>=after?before-after:0;
        run_state *r=heap_caps_calloc(1,sizeof(*r),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
        if(!r){
            printf("SRI_TARGET {\"status\":\"STATE_ALLOCATION_REFUSED\"}\n");
#if SRI_USE_ESP_DSP
            sri_fft_esp_deinit();
#endif
            break;
        }
        r->signal=(SRI_PROFILE_ID==3||SRI_PROFILE_ID==4)?SRI_SIGNAL_MULTITONE:SRI_SIGNAL_EVENT;
        if(!validate_source(r,rate)) {
            printf("SRI_TARGET {\"status\":\"SOURCE_NUMERICAL_FAILURE\",\"radio\":\"off\"}\n");
            heap_caps_free(r);
#if SRI_USE_ESP_DSP
            sri_fft_esp_deinit();
#endif
            break;
        }
        r->hot_bytes=sri_graph_hot_bytes(&gc);r->cold_bytes=sri_graph_cold_bytes(&gc);
        r->hot=heap_caps_aligned_alloc(16,r->hot_bytes,MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
        uint32_t caps=(SRI_MEMORY_ID==0?MALLOC_CAP_INTERNAL:MALLOC_CAP_SPIRAM)|MALLOC_CAP_8BIT;
        r->cold=heap_caps_aligned_alloc(16,r->cold_bytes,caps);
        if(!r->hot||!r->cold||!sri_graph_init(&r->graph,&gc,r->hot,r->hot_bytes,r->cold,r->cold_bytes,emit,r)){
            printf("SRI_TARGET {\"status\":\"GRAPH_ADMISSION_REFUSED\",\"hot_bytes\":%zu,\"cold_bytes\":%zu}\n",
                r->hot_bytes,r->cold_bytes);
            heap_caps_free(r->hot);heap_caps_free(r->cold);heap_caps_free(r);
#if SRI_USE_ESP_DSP
            sri_fft_esp_deinit();
#endif
            break;
        }
        sri_tasks_config cfg;sri_tasks_defaults(&cfg);
        cfg.generation=mode*(uint32_t)(sizeof(rates)/sizeof(rates[0]))+k+1u;cfg.epoch=1;cfg.config_id=r->graph.config.config_id;
        cfg.sample_rate_hz=rate;cfg.total_samples=(uint64_t)rate*SRI_DURATION_MS/1000u;
        cfg.source_flags=SRI_FLAG_SYNTHETIC;cfg.memory=(sri_memory_profile)SRI_MEMORY_ID;
        cfg.concurrent=mode!=0u;cfg.paced=true;cfg.block_pairs=256;cfg.pool_slots=16;cfg.internal_slots=8;
        cfg.event_capacity=16384;cfg.summary_capacity=8192;cfg.raw_capacity=16384;
        cfg.drain_timeout_ms=1500;cfg.max_wall_ms=SRI_DURATION_MS+15000u;
        sri_tasks_ops ops={.source_context=r,.process_context=r,.transport_context=r,
            .generate=generate,.process=process,.finish=finish,.write=write_usb};
        (void)sri_tasks_run(&r->tasks,&cfg,&ops,&r->report);report(r,rate,cfg.generation,delta);
        if(!r->report.cleanup_safe||r->tasks.running){
            printf("SRI_TARGET {\"status\":\"STUCK_CONTEXT_RETAINED_UNTIL_RESET\"}\n");return;
        }
        heap_caps_free(r->hot);heap_caps_free(r->cold);heap_caps_free(r);
#if SRI_USE_ESP_DSP
        sri_fft_esp_deinit();
#endif
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    printf("SRI_TARGET {\"status\":\"FINITE_APPLICATION_RETURNED\",\"radio\":\"off\"}\n");
}
