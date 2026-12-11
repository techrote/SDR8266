#include "sri_tasks.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "sdkconfig.h"
#if CONFIG_SPIRAM
#include "esp_psram.h"
#endif
#include <limits.h>
#include <stdlib.h>
#include <string.h>

#define EVENT_DATA (1u << 0)
#define EVENT_EXPORT (1u << 1)
#define EVENT_STATE (1u << 2)
#define INTERNAL_CAPS (MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)
#define EXTERNAL_CAPS (MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT)

void sri_tasks_defaults(sri_tasks_config *c) {
    if(!c) return;
    *c=(sri_tasks_config){
        .generation=1,.epoch=1,.sample_rate_hz=125000,.source_flags=SRI_FLAG_SYNTHETIC,
        .block_pairs=512,.pool_slots=8,.internal_slots=2,.total_samples=250000,
        .memory=SRI_MEMORY_INTERNAL,.concurrent=true,.paced=true,
        .acquisition_core=0,.processing_core=1,.export_core=0,
        .acquisition_priority=8,.processing_priority=7,.export_priority=5,
        .acquisition_stack_bytes=4096,.processing_stack_bytes=8192,.export_stack_bytes=4096,
        .source_yield_every=8,.processing_yield_every=16,.export_budget_bytes=4096,.drain_timeout_ms=2000,.max_wall_ms=15000,
        .event_capacity=8192,.summary_capacity=8192,.raw_capacity=8192,
        .min_internal_free=16384,.min_largest_internal=4096};
}
const char *sri_run_status_name(sri_run_status s) {
    static const char *const names[]={"PASS","ACCOUNTED_LOSS","SOURCE_FAILED","PROCESS_FAILED",
        "EXPORT_INCOMPLETE","DEADLINE","ALLOCATION_REFUSED","CONFIG_REFUSED","TASK_REFUSED","STUCK_HELD"};
    return (unsigned)s<sizeof(names)/sizeof(names[0])?names[s]:"INVALID";
}
void sri_latency_add(sri_latency_histogram *h,uint64_t us) {
    if(!h) return;
    uint32_t v=us>UINT32_MAX?UINT32_MAX:(uint32_t)us;
    unsigned bin=0;
    while(bin<31&&v>(1u<<bin)) ++bin;
    h->count++;h->sum_us+=us;h->bins[bin]++;
    if(v>h->max_us) h->max_us=v;
}
uint32_t sri_latency_quantile_upper(const sri_latency_histogram *h,unsigned permille) {
    if(!h||!h->count||permille>1000) return 0;
    uint64_t target=(h->count*permille+999)/1000;
    if(!target) target=1;
    uint64_t count=0;
    for(unsigned i=0;i<32;++i) {
        count+=h->bins[i];
        if(count>=target) return i==31?UINT32_MAX:(1u<<i);
    }
    return UINT32_MAX;
}
static uint64_t now_us(void) {return (uint64_t)esp_timer_get_time();}
static bool power_two(uint32_t n) {return n&&!(n&(n-1u));}
static bool capacity_valid(uint32_t n) {return !n||(n>=128&&n<=(1u<<20)&&power_two(n));}
static bool config_valid(const sri_tasks_config *c,const sri_tasks_ops *ops) {
    if(!c||!ops||!ops->generate||!ops->process||!ops->write||
       !c->generation||!sri_source_flag_valid(c->source_flags)||
       (c->source_flags&~SRI_SOURCE_FLAGS)||
       (c->source_flags&SRI_FLAG_PHYSICAL)||!c->sample_rate_hz||
       !c->total_samples||c->total_samples>1000000000ull||
       c->first_index>UINT64_MAX-c->total_samples||
       !c->block_pairs||c->block_pairs>SRI_ACQ_MAX_PAIRS||
       !power_two(c->pool_slots)||c->pool_slots>SRI_ACQ_MAX_SLOTS||
       c->internal_slots>c->pool_slots||(unsigned)c->memory>SRI_MEMORY_HYBRID||
       !capacity_valid(c->event_capacity)||!capacity_valid(c->summary_capacity)||
       !capacity_valid(c->raw_capacity)||!c->export_budget_bytes||
       c->export_budget_bytes>(1u<<20)||!c->drain_timeout_ms||
       c->drain_timeout_ms>60000||!c->max_wall_ms||c->max_wall_ms>120000) return false;
    if(c->concurrent) {
        if(c->acquisition_core>=portNUM_PROCESSORS||c->processing_core>=portNUM_PROCESSORS||
           c->export_core>=portNUM_PROCESSORS||!c->acquisition_priority||
           !c->processing_priority||!c->export_priority||
           c->acquisition_priority>=configMAX_PRIORITIES||
           c->processing_priority>=configMAX_PRIORITIES||
           c->export_priority>=configMAX_PRIORITIES) return false;
        uint32_t stacks[3]={c->acquisition_stack_bytes,c->processing_stack_bytes,c->export_stack_bytes};
        for(unsigned i=0;i<3;++i) if(stacks[i]<2048||stacks[i]>65536||stacks[i]%sizeof(StackType_t)) return false;
    }
    return true;
}
static void *admit(sri_tasks_context *c,size_t bytes,bool external) {
    if(!bytes) return NULL;
    c->allocation_calls++;
    if(c->config.fail_allocation_number==c->allocation_calls) return NULL;
    void *p=heap_caps_calloc(1,bytes,external?EXTERNAL_CAPS:INTERNAL_CAPS);
    if(p) {
        if(external) c->allocated_psram_bytes+=(uint32_t)bytes;
        else c->allocated_internal_bytes+=(uint32_t)bytes;
    }
    return p;
}
static void release_storage(sri_tasks_context *c) {
    for(unsigned i=0;i<3;++i) {
        if(c->tasks[i]) {vTaskDelete(c->tasks[i]);c->tasks[i]=NULL;}
    }
    if(c->events) {vEventGroupDelete(c->events);c->events=NULL;}
    if(c->slots) {
        for(unsigned i=0;i<c->config.pool_slots;++i) free(c->slots[i].samples);
    }
    free(c->slots);c->slots=NULL;
    free(c->enqueue_us);c->enqueue_us=NULL;
    free(c->discard_buffer);c->discard_buffer=NULL;
    for(unsigned i=0;i<SRI_LANE_COUNT;++i) {free(c->lane_memory[i]);c->lane_memory[i]=NULL;}
    for(unsigned i=0;i<3;++i) {free(c->stacks[i]);c->stacks[i]=NULL;}
}
static bool allocate_storage(sri_tasks_context *c) {
    const sri_tasks_config *p=&c->config;
    c->slots=admit(c,p->pool_slots*sizeof(*c->slots),false);
    c->enqueue_us=admit(c,p->pool_slots*sizeof(*c->enqueue_us),false);
    c->discard_buffer=admit(c,p->block_pairs*sizeof(*c->discard_buffer),false);
    if(!c->slots||!c->enqueue_us||!c->discard_buffer) return false;
    for(unsigned i=0;i<p->pool_slots;++i) {
        bool external=p->memory==SRI_MEMORY_PSRAM||
            (p->memory==SRI_MEMORY_HYBRID&&i>=p->internal_slots);
        c->slots[i].samples=admit(c,p->block_pairs*sizeof(sri_iq8),external);
        if(!c->slots[i].samples) return false;
    }
    uint32_t capacities[SRI_LANE_COUNT]={p->event_capacity,p->summary_capacity,p->raw_capacity};
    for(unsigned i=0;i<SRI_LANE_COUNT;++i) {
        bool external=p->memory==SRI_MEMORY_PSRAM||
            (p->memory==SRI_MEMORY_HYBRID&&i!=SRI_LANE_SUMMARY);
        c->lane_memory[i]=admit(c,capacities[i],external);
        if(capacities[i]&&!c->lane_memory[i]) return false;
    }
    if(p->concurrent) {
        uint32_t sizes[3]={p->acquisition_stack_bytes,p->processing_stack_bytes,p->export_stack_bytes};
        for(unsigned i=0;i<3;++i) {
            c->stacks[i]=admit(c,sizes[i],false);
            if(!c->stacks[i]) return false;
        }
    }
    return sri_acq_init(&c->acquisition,c->slots,p->pool_slots,p->block_pairs,p->generation)&&
        sri_export_init(&c->export_queue,p->generation,
            c->lane_memory[0],p->event_capacity,c->lane_memory[1],p->summary_capacity,
            c->lane_memory[2],p->raw_capacity);
}
static bool source_block(sri_tasks_context *c,uint64_t ordinal) {
    const sri_tasks_config *p=&c->config;
    uint64_t remaining=p->total_samples-ordinal;
    uint16_t count=(uint16_t)(remaining<p->block_pairs?remaining:p->block_pairs);
    sri_sample_meta m={.first_index=p->first_index+ordinal,.timestamp_us=now_us(),
        .generation=p->generation,.epoch=p->epoch,.config_id=p->config_id,
        .sample_rate_hz=p->sample_rate_hz,.count=count,.flags=p->source_flags};
    if(ordinal+count==p->total_samples) m.flags|=SRI_FLAG_END_EPOCH;
    sri_lease lease={0};
    sri_iq8 *dst=sri_acq_borrow(&c->acquisition,p->generation,&lease);
    bool borrowed=dst!=NULL;
    if(!dst) dst=c->discard_buffer;
    uint64_t start=now_us();
    c->source_calls++;
    bool ok=c->ops.generate(c->ops.source_context,&m,dst);
    sri_latency_add(&c->generation_time,now_us()-start);
    bool valid_reply=m.count==count&&m.generation==p->generation&&
       (m.flags&SRI_SOURCE_FLAGS)==(p->source_flags&SRI_SOURCE_FLAGS);
    if(!ok||!valid_reply) {
        if(!ok) c->source_callback_failures++;
        else c->source_invalid_replies++;
        if(borrowed) (void)sri_acq_cancel(&c->acquisition,lease);
        c->source_failed=true;sri_atomic_store(&c->stop,1);return false;
    }
    c->generated_samples+=count;c->generated_blocks++;
    if(borrowed) {
        c->enqueue_us[lease.cursor&(p->pool_slots-1u)]=now_us();
        ok=sri_acq_commit(&c->acquisition,lease,&m);
        if(!ok) (void)sri_acq_cancel(&c->acquisition,lease);
    } else ok=sri_acq_note_drop(&c->acquisition,&m);
    if(!ok) {
        c->source_rejected_blocks++;c->source_rejected_samples+=count;
        c->source_failed=true;sri_atomic_store(&c->stop,1);return false;
    }
    if(c->events) xEventGroupSetBits(c->events,EVENT_DATA);
    return true;
}
static bool process_one(sri_tasks_context *c) {
    sri_lease lease;
    const sri_sample_slot *slot=sri_acq_peek(&c->acquisition,c->config.generation,&lease);
    if(!slot) return false;
    uint64_t begin=now_us();
    uint64_t enqueued=c->enqueue_us[lease.cursor&(c->config.pool_slots-1u)];
    sri_latency_add(&c->queue_residence,begin-enqueued);
    if(sri_atomic_load(&c->stop)) c->discarded_samples+=slot->meta.count;
    else {
        bool ok=c->ops.process(c->ops.process_context,&slot->meta,slot->samples);
        sri_latency_add(&c->processing_time,now_us()-begin);
        if(ok) c->processed_samples+=slot->meta.count;
        else {
            c->discarded_samples+=slot->meta.count;c->process_failures++;c->process_failed=true;
            sri_atomic_store(&c->stop,1);
        }
    }
    if(!sri_acq_release(&c->acquisition,lease)) {
        c->process_failed=true;c->process_failures++;sri_atomic_store(&c->stop,1);
    }
    if(c->events) xEventGroupSetBits(c->events,EVENT_EXPORT);
    return true;
}
static bool finish_once(sri_tasks_context *c) {
    if(c->finish_complete) return true;
    uint64_t start=now_us();
    c->finish_calls++;
    c->finish_complete=!c->ops.finish||c->ops.finish(c->ops.process_context);
    c->finish_us+=now_us()-start;
    if(c->events) xEventGroupSetBits(c->events,EVENT_EXPORT);
    return c->finish_complete;
}
static void wait_start(sri_tasks_context *c) {
    while(!sri_atomic_load(&c->start_gate)) vTaskDelay(1);
}
static void park_worker(sri_tasks_context *c,unsigned which,sri_atomic_u32 *done) {
    c->task_stack_min_free_bytes[which]=(uint32_t)uxTaskGetStackHighWaterMark(NULL);
    sri_atomic_store(done,1);
    xEventGroupSetBits(c->events,EVENT_STATE);
    /* Coordinator waits until eSuspended before deleting static task storage. */
    for(;;) vTaskSuspend(NULL);
}
static void source_task(void *arg) {
    sri_tasks_context *c=arg;wait_start(c);
    for(uint64_t ordinal=0;ordinal<c->config.total_samples&&!sri_atomic_load(&c->stop);) {
        uint64_t due=c->start_us+ordinal*1000000ull/c->config.sample_rate_hz;
        if(c->config.paced) {
            while(now_us()<due&&!sri_atomic_load(&c->stop)) vTaskDelay(1);
            if(sri_atomic_load(&c->stop)) break;
            sri_latency_add(&c->source_lateness,now_us()-due);
        }
        uint64_t left=c->config.total_samples-ordinal;
        uint32_t count=left<c->config.block_pairs?(uint32_t)left:c->config.block_pairs;
        if(!source_block(c,ordinal)) break;
        ordinal+=count;
        if(c->config.source_yield_every&&c->generated_blocks%c->config.source_yield_every==0)
            vTaskDelay(1);
    }
    c->source_end_us=now_us();
    park_worker(c,0,&c->source_done);
}
static void processing_task(void *arg) {
        sri_tasks_context *c=arg;wait_start(c);
    uint64_t serviced=0;
    for(;;) {
        if(process_one(c)) {
            serviced++;
            if(c->config.processing_yield_every&&serviced%c->config.processing_yield_every==0)
                vTaskDelay(1);
            continue;
        }
        if(sri_atomic_load(&c->source_done)&&!sri_acq_occupancy(&c->acquisition)) break;
        (void)xEventGroupWaitBits(c->events,EVENT_DATA,pdTRUE,pdFALSE,1);
    }
    uint64_t deadline=c->source_end_us+(uint64_t)c->config.drain_timeout_ms*1000;
    while(!sri_atomic_load(&c->stop)&&!finish_once(c)&&now_us()<deadline) vTaskDelay(1);
    park_worker(c,1,&c->processor_done);
}
static void export_task(void *arg) {
    sri_tasks_context *c=arg;wait_start(c);
    for(;;) {
        sri_export_pump(&c->export_queue,c->config.export_budget_bytes,c->ops.write,c->ops.transport_context);
        if(c->export_queue.faulted) {sri_atomic_store(&c->stop,1);break;}
        if(sri_atomic_load(&c->processor_done)) {
            if(sri_export_empty(&c->export_queue)) break;
            if(now_us()>=c->source_end_us+(uint64_t)c->config.drain_timeout_ms*1000) {
                c->export_timed_out=true;break;
            }
        }
        (void)xEventGroupWaitBits(c->events,EVENT_EXPORT,pdTRUE,pdFALSE,1);
        /* Bounded service even when a hot producer leaves the bit continuously set. */
        vTaskDelay(1);
    }
    park_worker(c,2,&c->exporter_done);
}
static bool all_done(sri_tasks_context *c) {
    return sri_atomic_load(&c->source_done)&&sri_atomic_load(&c->processor_done)&&
        sri_atomic_load(&c->exporter_done);
}
static bool all_parked(sri_tasks_context *c) {
    if(!all_done(c)) return false;
    for(unsigned i=0;i<3;++i) if(c->tasks[i]&&eTaskGetState(c->tasks[i])!=eSuspended) return false;
    return true;
}
static bool run_concurrent(sri_tasks_context *c,bool *creation_failed) {
    c->events=xEventGroupCreateStatic(&c->event_storage);
    if(!c->events) {
        *creation_failed=true;c->start_us=now_us();c->source_end_us=c->start_us;
        sri_atomic_store(&c->source_done,1);sri_atomic_store(&c->processor_done,1);
        sri_atomic_store(&c->exporter_done,1);return true;
    }
    TaskFunction_t functions[3]={source_task,processing_task,export_task};
    const char *names[3]={"sri-source","sri-process","sri-export"};
    uint32_t sizes[3]={c->config.acquisition_stack_bytes,c->config.processing_stack_bytes,c->config.export_stack_bytes};
    UBaseType_t priorities[3]={c->config.acquisition_priority,c->config.processing_priority,c->config.export_priority};
    BaseType_t cores[3]={c->config.acquisition_core,c->config.processing_core,c->config.export_core};
    for(int i=2;i>=0;--i) {
        c->tasks[i]=xTaskCreateStaticPinnedToCore(functions[i],names[i],sizes[i],c,priorities[i],
            c->stacks[i],&c->task_controls[i],cores[i]);
        if(!c->tasks[i]) {*creation_failed=true;break;}
    }
    if(*creation_failed) {
        sri_atomic_store(&c->stop,1);
        if(!c->tasks[0]) sri_atomic_store(&c->source_done,1);
        if(!c->tasks[1]) sri_atomic_store(&c->processor_done,1);
        if(!c->tasks[2]) sri_atomic_store(&c->exporter_done,1);
        c->source_end_us=now_us();
    }
    c->start_us=now_us();
    sri_atomic_store(&c->start_gate,1);
    uint64_t hard_deadline=c->start_us+(uint64_t)c->config.max_wall_ms*1000;
    while(!all_parked(c)&&now_us()<hard_deadline) vTaskDelay(1);
    if(all_parked(c)) return true;
    c->deadline=true;sri_atomic_store(&c->stop,1);
    xEventGroupSetBits(c->events,EVENT_DATA|EVENT_EXPORT);
    uint64_t grace=now_us()+(uint64_t)c->config.drain_timeout_ms*1000+1000000;
    while(!all_parked(c)&&now_us()<grace) vTaskDelay(1);
    return all_parked(c);
}
static void run_sequential(sri_tasks_context *c) {
    c->start_us=now_us();
    uint64_t hard_deadline=c->start_us+(uint64_t)c->config.max_wall_ms*1000;
    for(uint64_t ordinal=0;ordinal<c->config.total_samples&&!sri_atomic_load(&c->stop);) {
        uint64_t due=c->start_us+ordinal*1000000ull/c->config.sample_rate_hz;
        if(c->config.paced) {
            while(now_us()<due&&now_us()<hard_deadline) vTaskDelay(1);
            if(now_us()>=hard_deadline) {c->deadline=true;sri_atomic_store(&c->stop,1);break;}
            sri_latency_add(&c->source_lateness,now_us()-due);
        }
        uint64_t left=c->config.total_samples-ordinal;
        uint32_t count=left<c->config.block_pairs?(uint32_t)left:c->config.block_pairs;
        if(!source_block(c,ordinal)) break;
        ordinal+=count;
        while(process_one(c)) {}
        sri_export_pump(&c->export_queue,c->config.export_budget_bytes,c->ops.write,c->ops.transport_context);
        if(c->export_queue.faulted) sri_atomic_store(&c->stop,1);
        if(now_us()>=hard_deadline) {c->deadline=true;sri_atomic_store(&c->stop,1);}
        if(c->config.source_yield_every&&c->generated_blocks%c->config.source_yield_every==0) vTaskDelay(1);
    }
    c->source_end_us=now_us();sri_atomic_store(&c->source_done,1);
    while(process_one(c)) {}
    uint64_t drain_deadline=c->source_end_us+(uint64_t)c->config.drain_timeout_ms*1000;
    do {
        if(!sri_atomic_load(&c->stop)) (void)finish_once(c);
        sri_export_pump(&c->export_queue,c->config.export_budget_bytes,c->ops.write,c->ops.transport_context);
        if(sri_export_empty(&c->export_queue)&&(c->finish_complete||sri_atomic_load(&c->stop))) break;
        vTaskDelay(1);
    } while(now_us()<drain_deadline);
    c->export_timed_out=!sri_export_empty(&c->export_queue);
    sri_atomic_store(&c->processor_done,1);sri_atomic_store(&c->exporter_done,1);
}
static void snapshot(sri_tasks_context *c,sri_tasks_report *r) {
    r->wall_us=now_us()-c->start_us;
    r->generated_samples=c->generated_samples;r->processed_samples=c->processed_samples;
    r->discarded_samples=c->discarded_samples;r->generated_blocks=c->generated_blocks;
    r->source_calls=c->source_calls;r->source_callback_failures=c->source_callback_failures;
    r->source_invalid_replies=c->source_invalid_replies;
    r->source_rejected_blocks=c->source_rejected_blocks;r->source_rejected_samples=c->source_rejected_samples;
    r->process_failures=c->process_failures;r->finish_calls=c->finish_calls;r->finish_us=c->finish_us;
    r->export_invalid_records=c->export_queue.invalid_records;
    r->finish_complete=c->finish_complete;
    r->generation_time=c->generation_time;r->processing_time=c->processing_time;
    r->queue_residence=c->queue_residence;r->source_lateness=c->source_lateness;
    r->acquisition_producer=c->acquisition.producer;r->acquisition_consumer=c->acquisition.consumer;
    r->acquisition_pending_blocks=sri_acq_occupancy(&c->acquisition);
    uint32_t tail=sri_atomic_load(&c->acquisition.tail);
    for(uint32_t i=0;i<r->acquisition_pending_blocks;++i)
        r->acquisition_pending_samples+=c->slots[(tail+i)&(c->config.pool_slots-1u)].meta.count;
    for(unsigned i=0;i<SRI_LANE_COUNT;++i) {
        sri_export_ring *lane=&c->export_queue.lanes[i];
        r->export_producer[i]=lane->producer;r->export_consumer[i]=lane->consumer;
        r->export_pending_bytes[i]=sri_export_occupancy(&c->export_queue,(sri_lane)i);
        r->export_pending_records[i]=lane->producer.enqueued_records-lane->consumer.accepted_records;
    }
    for(unsigned i=0;i<3;++i) r->task_stack_min_free_bytes[i]=c->task_stack_min_free_bytes[i];
    r->accounting_valid=sri_acq_accounting_valid(&c->acquisition)&&
        sri_export_accounting_valid(&c->export_queue)&&
        c->processed_samples+c->discarded_samples==c->acquisition.consumer.consumed_samples&&
        c->source_calls==c->generated_blocks+c->source_callback_failures+c->source_invalid_replies&&
        c->generated_blocks==c->acquisition.producer.offered_blocks+c->source_rejected_blocks&&
        c->generated_samples==c->acquisition.producer.offered_samples+c->source_rejected_samples;
}
bool sri_tasks_run(sri_tasks_context *c,const sri_tasks_config *config,
                   const sri_tasks_ops *ops,sri_tasks_report *r) {
    if(!r) return false;
    memset(r,0,sizeof(*r));r->status=SRI_RUN_CONFIG_REFUSED;r->cleanup_safe=true;
    if(!c||c->running||!config_valid(config,ops)) {
        if(c&&c->running) {r->status=SRI_RUN_STUCK_HELD;r->cleanup_safe=false;}
        return false;
    }
        sri_tasks_config requested=*config;
    sri_tasks_ops requested_ops=*ops;
    memset(c,0,sizeof(*c));c->config=requested;c->ops=requested_ops;c->running=true;
    config=&c->config;
    r->initial_internal_free=heap_caps_get_free_size(INTERNAL_CAPS);
    r->initial_psram_free=heap_caps_get_free_size(EXTERNAL_CAPS);
    r->initial_internal_largest=heap_caps_get_largest_free_block(INTERNAL_CAPS);
#if CONFIG_SPIRAM
    if(esp_psram_is_initialized()) r->psram_physical_bytes=(uint32_t)esp_psram_get_size();
#endif
    if(config->memory!=SRI_MEMORY_INTERNAL&&r->psram_physical_bytes!=2u*1024u*1024u) {
        r->status=SRI_RUN_ALLOCATION_REFUSED;c->running=false;
        r->free_internal_after_cleanup=r->initial_internal_free;
        r->free_psram_after_cleanup=r->initial_psram_free;return false;
    }
    bool allocated=allocate_storage(c);
    r->allocation_calls=c->allocation_calls;
    r->allocated_internal_bytes=c->allocated_internal_bytes;r->allocated_psram_bytes=c->allocated_psram_bytes;
    r->admitted_internal_free=heap_caps_get_free_size(INTERNAL_CAPS);
    r->admitted_internal_largest=heap_caps_get_largest_free_block(INTERNAL_CAPS);
    if(!allocated||r->admitted_internal_free<config->min_internal_free||
       r->admitted_internal_largest<config->min_largest_internal) {
        r->status=SRI_RUN_ALLOCATION_REFUSED;
        release_storage(c);c->running=false;
        r->free_internal_after_cleanup=heap_caps_get_free_size(INTERNAL_CAPS);
        r->free_psram_after_cleanup=heap_caps_get_free_size(EXTERNAL_CAPS);
        return false;
    }
    bool creation_failed=false,quiescent=true;
    if(config->concurrent) quiescent=run_concurrent(c,&creation_failed);
    else run_sequential(c);
    if(!quiescent) {
        /* Do not read owner statistics or free shared buffers while a callback
         * remains active. Restart is refused by c->running. */
        r->status=SRI_RUN_STUCK_HELD;r->cleanup_safe=false;return false;
    }
    snapshot(c,r);r->completed=true;
    r->minimum_internal_free_since_boot=heap_caps_get_minimum_free_size(INTERNAL_CAPS);
    r->minimum_psram_free_since_boot=heap_caps_get_minimum_free_size(EXTERNAL_CAPS);
    r->status=SRI_RUN_PASS;
    bool loss=c->acquisition.producer.refused_full!=0;
    for(unsigned i=0;i<SRI_LANE_COUNT;++i) loss|=c->export_queue.lanes[i].producer.refused_records!=0;
    if(loss) r->status=SRI_RUN_ACCOUNTED_LOSS;
    if(!c->finish_complete||c->export_timed_out||!sri_export_empty(&c->export_queue))
        r->status=SRI_RUN_EXPORT_INCOMPLETE;
    if(c->source_failed) r->status=SRI_RUN_SOURCE_FAILED;
    if(c->process_failed||c->export_queue.faulted||c->export_queue.invalid_records||
       !r->accounting_valid) r->status=SRI_RUN_PROCESS_FAILED;
    if(c->deadline) r->status=SRI_RUN_DEADLINE;
    if(creation_failed) r->status=SRI_RUN_TASK_REFUSED;
    release_storage(c);c->running=false;
    r->free_internal_after_cleanup=heap_caps_get_free_size(INTERNAL_CAPS);
    r->free_psram_after_cleanup=heap_caps_get_free_size(EXTERNAL_CAPS);
    return r->accounting_valid;
}
