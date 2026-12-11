/* Execute the production finite task adapter against deterministic SDK policy
 * shims. This is not a scheduler, multicore timing, heap-fragmentation or target
 * performance test. Real portable queue concurrency is tested separately. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include "../idf/sri_tasks.h"
#include "esp_heap_caps.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { void *pointer; size_t bytes; unsigned domain; } allocation;
static struct {
    allocation entries[64];
    size_t used[2], peak[2], capacity[2], largest_limit;
    unsigned allocations, frees, task_creations, task_deletions, event_deletions;
    bool psram_ready, refuse_events, hold_fake_tasks;
    size_t psram_size;
    uint64_t clock_us;
} sdk;

static unsigned domain(uint32_t caps) { return (caps&MALLOC_CAP_SPIRAM)?1u:0u; }
static void sdk_reset(void) {
    assert(sdk.used[0]==0&&sdk.used[1]==0);
    memset(&sdk,0,sizeof(sdk));
    sdk.capacity[0]=1024u*1024u;sdk.capacity[1]=2u*1024u*1024u;
    sdk.psram_ready=true;sdk.psram_size=sdk.capacity[1];sdk.clock_us=100;
}
void *heap_caps_calloc(size_t count,size_t bytes,uint32_t caps) {
    unsigned d=domain(caps);
    assert(count==1&&bytes<=sdk.capacity[d]-sdk.used[d]);
    void *p=calloc(count,bytes);assert(p);
    unsigned i=0;while(i<64&&sdk.entries[i].pointer) ++i;assert(i<64);
    sdk.entries[i]=(allocation){p,bytes,d};sdk.used[d]+=bytes;sdk.allocations++;
    if(sdk.used[d]>sdk.peak[d]) sdk.peak[d]=sdk.used[d];
    return p;
}
void sri_policy_free(void *p) {
    if(!p) return;
    unsigned i=0;while(i<64&&sdk.entries[i].pointer!=p) ++i;assert(i<64);
    allocation a=sdk.entries[i];sdk.used[a.domain]-=a.bytes;
    sdk.entries[i].pointer=NULL;sdk.frees++;(free)(p);
}
size_t heap_caps_get_free_size(uint32_t caps) {
    unsigned d=domain(caps);return sdk.capacity[d]-sdk.used[d];
}
size_t heap_caps_get_largest_free_block(uint32_t caps) {
    size_t n=heap_caps_get_free_size(caps);
    return sdk.largest_limit&&sdk.largest_limit<n?sdk.largest_limit:n;
}
size_t heap_caps_get_minimum_free_size(uint32_t caps) {
    unsigned d=domain(caps);return sdk.capacity[d]-sdk.peak[d];
}
bool esp_psram_is_initialized(void) {return sdk.psram_ready;}
size_t esp_psram_get_size(void) {return sdk.psram_size;}
int64_t esp_timer_get_time(void) {return (int64_t)++sdk.clock_us;}
void vTaskDelay(TickType_t ticks) {sdk.clock_us+=(uint64_t)ticks*1000;}
void vTaskSuspend(TaskHandle_t task) {(void)task;assert(!"No shim task runs");}
UBaseType_t uxTaskGetStackHighWaterMark(TaskHandle_t task) {(void)task;return 0;}
eTaskState eTaskGetState(TaskHandle_t task) {(void)task;return eRunning;}
TaskHandle_t xTaskCreateStaticPinnedToCore(TaskFunction_t function,const char *name,
    uint32_t stack_bytes,void *argument,UBaseType_t priority,StackType_t *stack,
    StaticTask_t *control,BaseType_t core) {
    (void)function;(void)name;(void)stack_bytes;(void)argument;(void)priority;
    (void)stack;(void)core;sdk.task_creations++;
    return sdk.hold_fake_tasks?(TaskHandle_t)control:NULL;
}
void vTaskDelete(TaskHandle_t task) {assert(task);sdk.task_deletions++;}
EventGroupHandle_t xEventGroupCreateStatic(StaticEventGroup_t *storage) {
    if(sdk.refuse_events) return NULL;
    storage->bits=0;return storage;
}
EventBits_t xEventGroupSetBits(EventGroupHandle_t group,EventBits_t bits) {
    assert(group);group->bits|=bits;return group->bits;
}
EventBits_t xEventGroupWaitBits(EventGroupHandle_t group,EventBits_t bits,
    BaseType_t clear,BaseType_t all,TickType_t ticks) {
    (void)all;assert(group);EventBits_t result=group->bits;
    if(clear) group->bits&=~bits;
    vTaskDelay(ticks);return result;
}
void vEventGroupDelete(EventGroupHandle_t group) {assert(group);sdk.event_deletions++;}

typedef enum {
    GOOD, CALLBACK_FALSE, BAD_COUNT, BAD_GENERATION, BAD_SOURCE,
    BAD_INDEX, BAD_CONFIG, PROCESS_FALSE, INVALID_RECORD,
    INVALID_WRITE, STALLED_WRITE, FINISH_RETRIES, FINISH_NEVER
} scenario;
typedef struct {
    sri_tasks_context task;
    scenario scenario;
    unsigned generated,processed,finishes;
    uint8_t delivered[4096];size_t delivered_bytes;
} fixture;
static sri_iq8 value_at(uint64_t index) {
    int8_t value=(int8_t)(index&63u);return (sri_iq8){value,(int8_t)-value};
}
static bool generate(void *context,sri_sample_meta *meta,sri_iq8 *destination) {
    fixture *f=context;f->generated++;
    for(unsigned i=0;i<meta->count;++i) destination[i]=value_at(meta->first_index+i);
    if(f->generated!=2) return true;
    switch(f->scenario) {
        case CALLBACK_FALSE:return false;
        case BAD_COUNT:meta->count--;break;
        case BAD_GENERATION:meta->generation++;break;
        case BAD_SOURCE:meta->flags=(uint16_t)((meta->flags&~SRI_SOURCE_FLAGS)|SRI_FLAG_PHYSICAL);break;
        case BAD_INDEX:meta->first_index++;break;
        case BAD_CONFIG:meta->config_id++;break;
        default:break;
    }
    return true;
}
static bool process(void *context,const sri_sample_meta *meta,const sri_iq8 *samples) {
    fixture *f=context;f->processed++;
    for(unsigned i=0;i<meta->count;++i) {
        sri_iq8 expected=value_at(meta->first_index+i);
        assert(samples[i].i==expected.i&&samples[i].q==expected.q);
    }
    if(f->scenario==PROCESS_FALSE&&f->processed==2) return false;
    sri_record_header h={.kind=SRI_RECORD_RAW,.flags=meta->flags,.encoding=SRI_ENCODING_IQ8,
        .payload_bytes=(uint32_t)meta->count*2,.generation=meta->generation,.epoch=meta->epoch,
        .config_id=meta->config_id,.first_index=meta->first_index,.timestamp_us=meta->timestamp_us,
        .sample_rate_hz=meta->sample_rate_hz,.stride=1,.sample_count=meta->count};
    if(f->scenario==INVALID_RECORD&&f->processed==2) h.payload_bytes++;
    sri_export_result result=sri_export_emit(&f->task.export_queue,&h,samples);
    if(f->scenario==INVALID_RECORD&&f->processed==2) assert(result==SRI_EXPORT_INVALID);
    else assert(result==SRI_EXPORT_OK||result==SRI_EXPORT_FULL);
    return true;
}
static bool finish(void *context) {
    fixture *f=context;f->finishes++;
    if(f->scenario==FINISH_NEVER) return false;
    return f->scenario!=FINISH_RETRIES||f->finishes>=3;
}
static size_t write_prefix(void *context,const uint8_t *bytes,size_t count) {
    fixture *f=context;
    if(f->scenario==INVALID_WRITE) return count+1;
    if(f->scenario==STALLED_WRITE) return 0;
    if(count>7) count=7;
    assert(f->delivered_bytes+count<=sizeof(f->delivered));
    memcpy(f->delivered+f->delivered_bytes,bytes,count);f->delivered_bytes+=count;
    return count;
}
static sri_tasks_config config(void) {
    sri_tasks_config c;sri_tasks_defaults(&c);
    c.concurrent=false;c.paced=false;c.pool_slots=4;c.internal_slots=2;
    c.block_pairs=32;c.total_samples=96;c.first_index=(1ull<<53)+17;
    c.event_capacity=512;c.summary_capacity=512;c.raw_capacity=512;
    c.export_budget_bytes=64;c.drain_timeout_ms=25;c.max_wall_ms=20;
    return c;
}
static sri_tasks_ops operations(fixture *f) {
    return (sri_tasks_ops){.source_context=f,.process_context=f,.transport_context=f,
        .generate=generate,.process=process,.finish=finish,.write=write_prefix};
}
static void assert_clean(const fixture *f,const sri_tasks_report *r) {
    assert(!f->task.running&&r->cleanup_safe&&sdk.used[0]==0&&sdk.used[1]==0);
    assert(sdk.allocations==sdk.frees);
    assert(r->acquisition_pending_blocks==0&&r->acquisition_pending_samples==0);
    assert(r->free_internal_after_cleanup==sdk.capacity[0]);
    assert(r->free_psram_after_cleanup==sdk.capacity[1]);
}
static unsigned decode_complete(const fixture *f) {
    size_t offset=0;unsigned records=0;
    while(offset<f->delivered_bytes) {
        sri_record_header h;const uint8_t *payload=NULL;
        assert(f->delivered_bytes-offset>=SRI_WIRE_HEADER_BYTES);
        assert(sri_wire_header_decode(f->delivered+offset,SRI_WIRE_HEADER_BYTES,&h));
        size_t n=SRI_WIRE_HEADER_BYTES+h.payload_bytes;
        assert(n<=f->delivered_bytes-offset);
        assert(sri_wire_decode(f->delivered+offset,n,&h,&payload));
        assert(h.first_index>(1ull<<53));
        for(uint32_t i=0;i<h.sample_count;++i) {
            sri_iq8 expected=value_at(h.first_index+i);
            assert((int8_t)payload[2*i]==expected.i&&(int8_t)payload[2*i+1]==expected.q);
        }
        offset+=n;records++;
    }
    return records;
}
static void success_and_alias_restart(void) {
    sdk_reset();fixture f={0};sri_tasks_config c=config();sri_tasks_ops o=operations(&f);sri_tasks_report r;
    assert(sri_tasks_run(&f.task,&c,&o,&r));assert(r.status==SRI_RUN_PASS);
    assert(r.completed&&r.accounting_valid&&r.finish_complete);
    assert(r.source_calls==3&&r.generated_blocks==3&&r.generated_samples==96);
    assert(r.processed_samples==96&&r.source_rejected_samples==0&&r.export_invalid_records==0);
    assert(r.allocation_calls==10&&r.allocated_psram_bytes==0);
    assert(decode_complete(&f)==3);assert_clean(&f,&r);
    /* Aliased configuration/ops are explicitly supported after quiescence. */
    f.generated=f.processed=f.finishes=0;f.delivered_bytes=0;f.task.config.generation++;
    assert(sri_tasks_run(&f.task,&f.task.config,&f.task.ops,&r));
    assert(r.status==SRI_RUN_PASS&&decode_complete(&f)==3);assert_clean(&f,&r);
}
static void source_failure_accounting(void) {
    const scenario cases[]={CALLBACK_FALSE,BAD_COUNT,BAD_GENERATION,BAD_SOURCE,BAD_INDEX,BAD_CONFIG};
    for(unsigned i=0;i<sizeof(cases)/sizeof(cases[0]);++i) {
        sdk_reset();fixture f={.scenario=cases[i]};sri_tasks_config c=config();
        sri_tasks_ops o=operations(&f);sri_tasks_report r;
        assert(sri_tasks_run(&f.task,&c,&o,&r));
        assert(r.status==SRI_RUN_SOURCE_FAILED&&r.completed&&r.accounting_valid);
        assert(r.source_calls==2&&r.acquisition_producer.offered_samples==32);
        assert(r.processed_samples==32&&r.discarded_samples==0);
        if(cases[i]==CALLBACK_FALSE) {
            assert(r.source_callback_failures==1&&r.source_invalid_replies==0);
            assert(r.generated_samples==32&&r.generated_blocks==1);
        } else if(cases[i]==BAD_INDEX||cases[i]==BAD_CONFIG) {
            assert(r.source_callback_failures==0&&r.source_invalid_replies==0);
            assert(r.generated_samples==64&&r.generated_blocks==2);
            assert(r.source_rejected_samples==32&&r.source_rejected_blocks==1);
            assert(r.acquisition_producer.refused_metadata==1);
        } else {
            assert(r.source_invalid_replies==1&&r.source_callback_failures==0);
            assert(r.generated_samples==32&&r.generated_blocks==1);
        }
        assert(decode_complete(&f)==1);assert_clean(&f,&r);
    }
}
static void processing_and_export_failures(void) {
    const scenario cases[]={PROCESS_FALSE,INVALID_RECORD,INVALID_WRITE,STALLED_WRITE,FINISH_RETRIES,FINISH_NEVER};
    for(unsigned i=0;i<sizeof(cases)/sizeof(cases[0]);++i) {
        sdk_reset();fixture f={.scenario=cases[i]};sri_tasks_config c=config();
        sri_tasks_ops o=operations(&f);sri_tasks_report r;
        bool ok=sri_tasks_run(&f.task,&c,&o,&r);
        if(cases[i]==INVALID_WRITE) assert(!ok&&!r.accounting_valid);
        else assert(ok&&r.accounting_valid);
        if(cases[i]==PROCESS_FALSE) {
            assert(r.status==SRI_RUN_PROCESS_FAILED&&r.process_failures==1);
            assert(r.generated_samples==64&&r.processed_samples==32&&r.discarded_samples==32);
            assert(decode_complete(&f)==1);
        } else if(cases[i]==INVALID_RECORD) {
            assert(r.status==SRI_RUN_PROCESS_FAILED&&r.export_invalid_records==1);
            assert(r.generated_samples==96&&r.processed_samples==96);
            assert(decode_complete(&f)==2);
        } else if(cases[i]==INVALID_WRITE) {
            assert(r.status==SRI_RUN_PROCESS_FAILED&&r.export_consumer[SRI_LANE_RAW].invalid_writes==1);
            assert(r.export_pending_records[SRI_LANE_RAW]==1&&r.export_pending_bytes[SRI_LANE_RAW]==128);
        } else if(cases[i]==STALLED_WRITE) {
            assert(r.status==SRI_RUN_EXPORT_INCOMPLETE&&r.finish_complete);
            assert(r.export_pending_records[SRI_LANE_RAW]==3&&r.export_pending_bytes[SRI_LANE_RAW]==384);
            assert(r.export_consumer[SRI_LANE_RAW].zero_writes>0);
        } else if(cases[i]==FINISH_RETRIES) {
            assert(r.status==SRI_RUN_PASS&&r.finish_complete&&r.finish_calls==3);
            assert(decode_complete(&f)==3);
        } else {
            assert(r.status==SRI_RUN_EXPORT_INCOMPLETE&&!r.finish_complete);
            assert(r.finish_calls>1&&r.finish_calls<40&&r.export_pending_records[SRI_LANE_RAW]==0);
            assert(decode_complete(&f)==3);
        }
        assert_clean(&f,&r);
    }
    sdk_reset();fixture f={.scenario=STALLED_WRITE};sri_tasks_config c=config();
    c.raw_capacity=128;sri_tasks_ops o=operations(&f);sri_tasks_report r;
    assert(sri_tasks_run(&f.task,&c,&o,&r));assert(r.status==SRI_RUN_EXPORT_INCOMPLETE);
    assert(r.export_producer[SRI_LANE_RAW].offered_records==3);
    assert(r.export_producer[SRI_LANE_RAW].refused_records==2);
    assert(r.export_pending_records[SRI_LANE_RAW]==1);assert_clean(&f,&r);
}
static void allocations_and_memory_domains(void) {
    for(unsigned n=1;n<=10;++n) {
        sdk_reset();fixture f={0};sri_tasks_config c=config();c.fail_allocation_number=n;
        sri_tasks_ops o=operations(&f);sri_tasks_report r;
        assert(!sri_tasks_run(&f.task,&c,&o,&r));
        assert(r.status==SRI_RUN_ALLOCATION_REFUSED&&!r.completed&&f.generated==0);
        assert_clean(&f,&r);
    }
    for(unsigned memory=0;memory<=2;++memory) {
        sdk_reset();fixture f={0};sri_tasks_config c=config();c.memory=(sri_memory_profile)memory;
        sri_tasks_ops o=operations(&f);sri_tasks_report r;
        assert(sri_tasks_run(&f.task,&c,&o,&r));assert(r.status==SRI_RUN_PASS);
        size_t expected=memory==SRI_MEMORY_INTERNAL?0:
            memory==SRI_MEMORY_PSRAM?4u*32u*2u+3u*512u:2u*32u*2u+2u*512u;
        assert(r.allocated_psram_bytes==expected&&sdk.peak[1]==expected);
        assert(r.allocated_internal_bytes==sdk.peak[0]);assert_clean(&f,&r);
    }
    for(unsigned refusal=0;refusal<4;++refusal) {
        sdk_reset();fixture f={0};sri_tasks_config c=config();c.memory=SRI_MEMORY_HYBRID;
        if(refusal==0) sdk.psram_ready=false;
        if(refusal==1) sdk.psram_size=8u*1024u*1024u;
        if(refusal==2) c.min_internal_free=(uint32_t)sdk.capacity[0];
        if(refusal==3) sdk.largest_limit=2048;
        sri_tasks_ops o=operations(&f);sri_tasks_report r;
        assert(!sri_tasks_run(&f.task,&c,&o,&r));
        assert(r.status==SRI_RUN_ALLOCATION_REFUSED&&f.generated==0);assert_clean(&f,&r);
    }
}
static void lifecycle_and_deadlines(void) {
    for(unsigned events=0;events<2;++events) {
        sdk_reset();sdk.refuse_events=events!=0;fixture f={0};sri_tasks_config c=config();c.concurrent=true;
        sri_tasks_ops o=operations(&f);sri_tasks_report r;
        assert(sri_tasks_run(&f.task,&c,&o,&r));assert(r.status==SRI_RUN_TASK_REFUSED);
        assert(f.generated==0&&r.source_calls==0&&sdk.task_creations==(events?0u:1u));assert_clean(&f,&r);
    }
    sdk_reset();fixture f={0};sri_tasks_config c=config();c.paced=true;c.sample_rate_hz=1;
    sri_tasks_ops o=operations(&f);sri_tasks_report r;
    assert(sri_tasks_run(&f.task,&c,&o,&r));assert(r.status==SRI_RUN_DEADLINE);
    assert(r.generated_samples==32&&r.processed_samples==32);assert_clean(&f,&r);

    sdk_reset();memset(&f,0,sizeof(f));c=config();c.concurrent=true;sdk.hold_fake_tasks=true;
    o=operations(&f);assert(!sri_tasks_run(&f.task,&c,&o,&r));
    assert(r.status==SRI_RUN_STUCK_HELD&&!r.cleanup_safe&&!r.completed&&f.task.running);
    assert(sdk.used[0]>0&&sdk.frees==0&&sdk.task_deletions==0);
    unsigned allocations=sdk.allocations;
    assert(!sri_tasks_run(&f.task,&c,&o,&r));
    assert(r.status==SRI_RUN_STUCK_HELD&&!r.cleanup_safe&&sdk.allocations==allocations);
    /* No fake task actually ran. Host-only teardown after checking retention;
     * this is not a supported target recovery operation. */
    for(unsigned i=0;i<64;++i) if(sdk.entries[i].pointer) sri_policy_free(sdk.entries[i].pointer);
    assert(sdk.used[0]==0&&sdk.used[1]==0);
}
int main(void) {
    success_and_alias_restart();source_failure_accounting();processing_and_export_failures();
    allocations_and_memory_domains();lifecycle_and_deadlines();
    puts("PASS: actual finite task adapter policy, source conservation, failure accounting, memory domains, refusal, retained-active lifecycle; SDK scheduler/timing NOT_EMULATED");
    return 0;
}
