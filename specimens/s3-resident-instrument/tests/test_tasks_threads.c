/* Actual sri_tasks_run() with three native OS worker threads. The SDK boundary
 * preserves only ownership, publication, wake-up and quiescent-delete contracts.
 * This is HOST_CONCURRENCY_NOT_RTOS_TIMING, not a FreeRTOS simulator. */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#include "../idf/sri_tasks.h"
#include "esp_heap_caps.h"
#include <assert.h>
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#ifdef _MSC_VER
#define SRI_THREAD_LOCAL __declspec(thread)
#else
#define SRI_THREAD_LOCAL _Thread_local
#endif
static SRI_THREAD_LOCAL StaticTask_t *current_task;
static unsigned host_wait_quantum_ms=1;
static unsigned rounded_wait(unsigned ms) {
    return ms?(ms+host_wait_quantum_ms-1u)/host_wait_quantum_ms*host_wait_quantum_ms:0;
}

void sri_test_mutex_init(sri_test_mutex *m) {
#ifdef _WIN32
    InitializeCriticalSection(m);
#else
    assert(pthread_mutex_init(m,NULL)==0);
#endif
}
void sri_test_mutex_destroy(sri_test_mutex *m) {
#ifdef _WIN32
    DeleteCriticalSection(m);
#else
    assert(pthread_mutex_destroy(m)==0);
#endif
}
void sri_test_lock(sri_test_mutex *m) {
#ifdef _WIN32
    EnterCriticalSection(m);
#else
    assert(pthread_mutex_lock(m)==0);
#endif
}
void sri_test_unlock(sri_test_mutex *m) {
#ifdef _WIN32
    LeaveCriticalSection(m);
#else
    assert(pthread_mutex_unlock(m)==0);
#endif
}
void sri_test_condition_init(sri_test_condition *c) {
#ifdef _WIN32
    InitializeConditionVariable(c);
#else
    assert(pthread_cond_init(c,NULL)==0);
#endif
}
void sri_test_condition_destroy(sri_test_condition *c) {
#ifdef _WIN32
    (void)c;
#else
    assert(pthread_cond_destroy(c)==0);
#endif
}
void sri_test_broadcast(sri_test_condition *c) {
#ifdef _WIN32
    WakeAllConditionVariable(c);
#else
    assert(pthread_cond_broadcast(c)==0);
#endif
}
void sri_test_wait(sri_test_condition *c,sri_test_mutex *m,unsigned ms) {
    ms=rounded_wait(ms);
#ifdef _WIN32
    if(!SleepConditionVariableCS(c,m,ms)) assert(GetLastError()==ERROR_TIMEOUT);
#else
    struct timespec until;assert(clock_gettime(CLOCK_REALTIME,&until)==0);
    until.tv_sec+=(time_t)(ms/1000);
    until.tv_nsec+=(long)(ms%1000)*1000000L;
    if(until.tv_nsec>=1000000000L) {until.tv_sec++;until.tv_nsec-=1000000000L;}
    int result=pthread_cond_timedwait(c,m,&until);
    assert(result==0||result==ETIMEDOUT);
#endif
}
void sri_test_sleep(unsigned ms) {
    ms=rounded_wait(ms);
#ifdef _WIN32
    Sleep(ms);
#else
    struct timespec request={(time_t)(ms/1000),(long)(ms%1000)*1000000L};
    while(nanosleep(&request,&request)!=0) assert(errno==EINTR);
#endif
}
int64_t esp_timer_get_time(void) {
#ifdef _WIN32
    LARGE_INTEGER value={0},frequency={0};
    assert(QueryPerformanceCounter(&value)&&QueryPerformanceFrequency(&frequency));
    return (value.QuadPart/frequency.QuadPart)*1000000+
        (value.QuadPart%frequency.QuadPart)*1000000/frequency.QuadPart;
#else
    struct timespec t;assert(clock_gettime(CLOCK_MONOTONIC,&t)==0);
    return (int64_t)t.tv_sec*1000000+t.tv_nsec/1000;
#endif
}

typedef struct { void *pointer;size_t bytes;unsigned domain; } allocation;
static struct {
    allocation allocations[300];
    size_t used[2],peak[2];
    unsigned allocation_calls,free_calls,task_creations,task_deletions;
    unsigned event_creations,event_deletions,refuse_task_number;
    bool refuse_event;
} sdk;
static unsigned memory_domain(uint32_t caps) {return (caps&MALLOC_CAP_SPIRAM)?1u:0u;}
static size_t capacity(unsigned d) {return d?2u*1024u*1024u:1024u*1024u;}
static void reset_sdk(void) {
    assert(sdk.used[0]==0&&sdk.used[1]==0);memset(&sdk,0,sizeof(sdk));
}
void *heap_caps_calloc(size_t count,size_t bytes,uint32_t caps) {
    unsigned d=memory_domain(caps);assert(count==1&&bytes<=capacity(d)-sdk.used[d]);
    void *p=calloc(count,bytes);assert(p);
    unsigned i=0;while(i<300&&sdk.allocations[i].pointer) ++i;assert(i<300);
    sdk.allocations[i]=(allocation){p,bytes,d};sdk.used[d]+=bytes;sdk.allocation_calls++;
    if(sdk.used[d]>sdk.peak[d]) sdk.peak[d]=sdk.used[d];
    return p;
}
void sri_policy_free(void *p) {
    if(!p) return;
    unsigned i=0;while(i<300&&sdk.allocations[i].pointer!=p) ++i;assert(i<300);
    allocation a=sdk.allocations[i];sdk.used[a.domain]-=a.bytes;
    sdk.allocations[i].pointer=NULL;sdk.free_calls++;(free)(p);
}
size_t heap_caps_get_free_size(uint32_t caps) {
    unsigned d=memory_domain(caps);return capacity(d)-sdk.used[d];
}
size_t heap_caps_get_largest_free_block(uint32_t caps) {return heap_caps_get_free_size(caps);}
size_t heap_caps_get_minimum_free_size(uint32_t caps) {
    unsigned d=memory_domain(caps);return capacity(d)-sdk.peak[d];
}
bool esp_psram_is_initialized(void) {return true;}
size_t esp_psram_get_size(void) {return 2u*1024u*1024u;}

#ifdef _WIN32
static unsigned __stdcall worker_entry(void *argument) {
#else
static void *worker_entry(void *argument) {
#endif
    StaticTask_t *task=argument;current_task=task;
    task->function(task->argument);
    assert(!"Production workers must park before returning");
#ifdef _WIN32
    return 0;
#else
    return NULL;
#endif
}
TaskHandle_t xTaskCreateStaticPinnedToCore(TaskFunction_t fn,const char *name,
    uint32_t stack_bytes,void *arg,UBaseType_t priority,StackType_t *stack,
    StaticTask_t *control,BaseType_t core) {
    assert(fn&&name&&stack&&control&&stack_bytes>=2048&&priority>0&&core>=0&&core<2);
    sdk.task_creations++;
    if(sdk.task_creations==sdk.refuse_task_number) return NULL;
    memset(control,0,sizeof(*control));control->function=fn;control->argument=arg;
    control->state=eRunning;sri_test_mutex_init(&control->mutex);
    sri_test_condition_init(&control->wake);
    /* ESP caller-owned stacks are checked ownership tokens; native threads use
     * their OS stacks. Core and priority declarations are intentionally unused. */
#ifdef _WIN32
    control->thread=(HANDLE)_beginthreadex(NULL,0,worker_entry,control,0,NULL);
    assert(control->thread!=NULL);
#else
    assert(pthread_create(&control->thread,NULL,worker_entry,control)==0);
#endif
    return control;
}
void vTaskDelay(TickType_t ticks) {sri_test_sleep(ticks);}
void vTaskSuspend(TaskHandle_t requested) {
    StaticTask_t *task=requested?requested:current_task;assert(task==current_task);
    sri_test_lock(&task->mutex);task->state=eSuspended;
    while(!task->deletion_requested) sri_test_wait(&task->wake,&task->mutex,1000);
    task->state=eDeleted;sri_test_unlock(&task->mutex);
#ifdef _WIN32
    _endthreadex(0);
#else
    pthread_exit(NULL);
#endif
}
eTaskState eTaskGetState(TaskHandle_t task) {
    assert(task);sri_test_lock(&task->mutex);int state=task->state;
    sri_test_unlock(&task->mutex);return (eTaskState)state;
}
void vTaskDelete(TaskHandle_t task) {
    assert(task&&task!=current_task);sri_test_lock(&task->mutex);
    assert(task->state==eSuspended&&!task->deletion_requested);
    task->deletion_requested=true;sri_test_broadcast(&task->wake);sri_test_unlock(&task->mutex);
#ifdef _WIN32
    assert(WaitForSingleObject(task->thread,10000)==WAIT_OBJECT_0);assert(CloseHandle(task->thread));
#else
    assert(pthread_join(task->thread,NULL)==0);
#endif
    sri_test_condition_destroy(&task->wake);sri_test_mutex_destroy(&task->mutex);sdk.task_deletions++;
}
UBaseType_t uxTaskGetStackHighWaterMark(TaskHandle_t task) {
    (void)task;return 0; /* Unavailable; never presented as target stack evidence. */
}
EventGroupHandle_t xEventGroupCreateStatic(StaticEventGroup_t *storage) {
    if(sdk.refuse_event) return NULL;
    storage->bits=0;sri_test_mutex_init(&storage->mutex);sri_test_condition_init(&storage->changed);
    sdk.event_creations++;return storage;
}
EventBits_t xEventGroupSetBits(EventGroupHandle_t group,EventBits_t bits) {
    assert(group);sri_test_lock(&group->mutex);group->bits|=bits;
    EventBits_t result=group->bits;sri_test_broadcast(&group->changed);
    sri_test_unlock(&group->mutex);return result;
}
EventBits_t xEventGroupWaitBits(EventGroupHandle_t group,EventBits_t bits,
    BaseType_t clear,BaseType_t all,TickType_t ticks) {
    assert(group);sri_test_lock(&group->mutex);
    bool ready=all?(group->bits&bits)==bits:(group->bits&bits)!=0;
    if(!ready&&ticks) sri_test_wait(&group->changed,&group->mutex,ticks);
    EventBits_t result=group->bits;ready=all?(result&bits)==bits:(result&bits)!=0;
    if(clear&&ready) group->bits&=~bits;
    sri_test_unlock(&group->mutex);return result;
}
void vEventGroupDelete(EventGroupHandle_t group) {
    assert(group);sri_test_condition_destroy(&group->changed);sri_test_mutex_destroy(&group->mutex);
    sdk.event_deletions++;
}

typedef enum { NORMAL, PAUSED_EXPORT, PERMANENT_STALL, SLOW_PROCESS,
    SOURCE_FAILURE, INVALID_SOURCE, PROCESS_FAILURE, INVALID_WRITE,
    FINISH_RETRY, FINISH_NEVER, EXPLICIT_GAP, HELD_SOURCE } scenario;
typedef struct {
    sri_tasks_context tasks;
    scenario mode;
    unsigned generated,processed,finishes,writes;
    uint64_t expected_next,first_write_us;
    uint32_t previous_epoch;
    bool have_previous,tail_emitted;
    sri_sample_meta last_meta;
    sri_atomic_u32 source_entered,release_source;
    uint8_t delivered[512u*1024u];
    size_t delivered_bytes;
} fixture;
static sri_iq8 sample_value(uint64_t index) {
    return (sri_iq8){(int8_t)(index%127u-63u),(int8_t)((index/7u)%127u-63u)};
}
static bool generate(void *context,sri_sample_meta *meta,sri_iq8 *samples) {
    fixture *f=context;f->generated++;
    if(f->mode==HELD_SOURCE&&f->generated==1) {
        sri_atomic_store(&f->source_entered,1);
        while(!sri_atomic_load(&f->release_source)) sri_test_sleep(1);
    }
    if(f->mode==SOURCE_FAILURE&&f->generated==5) return false;
    if(f->mode==INVALID_SOURCE&&f->generated==5) meta->count--;
    if(f->mode==EXPLICIT_GAP&&f->generated>=7) {
        meta->first_index+=13;meta->epoch++;
        if(f->generated==7) meta->flags|=SRI_FLAG_GAP_BEFORE;
    }
    for(unsigned i=0;i<meta->count;++i) samples[i]=sample_value(meta->first_index+i);
    return true;
}
static sri_record_header header(const sri_sample_meta *meta,uint8_t kind) {
    return (sri_record_header){.kind=kind,.flags=meta->flags,.encoding=SRI_ENCODING_IQ8,
        .payload_bytes=(uint32_t)meta->count*2,.generation=meta->generation,.epoch=meta->epoch,
        .config_id=meta->config_id,.first_index=meta->first_index,.timestamp_us=meta->timestamp_us,
        .sample_rate_hz=meta->sample_rate_hz,.stride=1,.sample_count=meta->count};
}
static bool emit_metadata(fixture *f,uint8_t kind,const char *text) {
    sri_record_header h=header(&f->last_meta,kind);h.encoding=SRI_ENCODING_JSON_UTF8;
    h.sample_count=0;h.payload_bytes=(uint32_t)strlen(text);
    sri_export_result result=sri_export_emit(&f->tasks.export_queue,&h,text);
    assert(result==SRI_EXPORT_OK||result==SRI_EXPORT_FULL);return result==SRI_EXPORT_OK;
}
static bool process(void *context,const sri_sample_meta *meta,const sri_iq8 *samples) {
    fixture *f=context;f->processed++;
    if(f->have_previous&&(meta->first_index!=f->expected_next||meta->epoch!=f->previous_epoch))
        assert(meta->flags&SRI_FLAG_GAP_BEFORE);
    f->have_previous=true;f->expected_next=meta->first_index+meta->count;
    f->previous_epoch=meta->epoch;f->last_meta=*meta;
    for(unsigned i=0;i<meta->count;++i) {
        sri_iq8 expected=sample_value(meta->first_index+i);
        assert(samples[i].i==expected.i&&samples[i].q==expected.q);
    }
    if(f->mode==SLOW_PROCESS) sri_test_sleep(2);
    if(f->mode==PROCESS_FAILURE&&f->processed==5) return false;
    sri_record_header h=header(meta,SRI_RECORD_RAW);
    sri_export_result result=sri_export_emit(&f->tasks.export_queue,&h,samples);
    assert(result==SRI_EXPORT_OK||result==SRI_EXPORT_FULL);
    if(f->processed%5u==0) (void)emit_metadata(f,SRI_RECORD_EVENT_META,"{\"host_test_event\":true}");
    return true;
}
static bool finish(void *context) {
    fixture *f=context;f->finishes++;
    if(f->mode==FINISH_NEVER) return false;
    if(f->mode==FINISH_RETRY&&f->finishes<20) return false;
    if(!f->have_previous) return true;
    if(!f->tail_emitted) f->tail_emitted=emit_metadata(f,SRI_RECORD_STATS,"{\"host_test_tail\":true}");
    return f->tail_emitted;
}
static size_t write_prefix(void *context,const uint8_t *bytes,size_t count) {
    fixture *f=context;f->writes++;
    if(f->mode==INVALID_WRITE) return count+1;
    if(f->mode==PERMANENT_STALL) return 0;
    if(!f->first_write_us) f->first_write_us=(uint64_t)esp_timer_get_time();
    if(f->mode==PAUSED_EXPORT&&(uint64_t)esp_timer_get_time()-f->first_write_us<20000) return 0;
    if(f->writes%17u==0) return 0;
    static const size_t prefixes[]={1,7,31,129};
    size_t prefix=prefixes[f->writes%4u];if(count>prefix) count=prefix;
    assert(f->delivered_bytes+count<=sizeof(f->delivered));
    memcpy(f->delivered+f->delivered_bytes,bytes,count);f->delivered_bytes+=count;
    return count;
}
static sri_tasks_config configuration(void) {
#ifndef SRI_TEST_NORMAL_DRAIN_MS
#define SRI_TEST_NORMAL_DRAIN_MS 2000u
#endif
    sri_tasks_config c;sri_tasks_defaults(&c);
    c.concurrent=true;c.paced=true;c.pool_slots=128;c.internal_slots=8;
    c.block_pairs=61;c.total_samples=4099;c.first_index=(1ull<<53)+117;
    c.sample_rate_hz=64000;c.event_capacity=8192;c.summary_capacity=1024;c.raw_capacity=32768;
    /* Normal runs exercise ownership, not an assumed one-millisecond native
     * timer. Deliberate timeout cases below retain their own short deadlines. */
    c.export_budget_bytes=65536;c.drain_timeout_ms=SRI_TEST_NORMAL_DRAIN_MS;c.max_wall_ms=5000;
    return c;
}
static sri_tasks_ops operations(fixture *f) {
    return (sri_tasks_ops){.source_context=f,.process_context=f,.transport_context=f,
        .generate=generate,.process=process,.finish=finish,.write=write_prefix};
}
static void check_conservation(const sri_tasks_report *r) {
    assert(r->completed&&r->cleanup_safe);
    assert(r->generated_samples==r->acquisition_producer.offered_samples+r->source_rejected_samples);
    assert(r->acquisition_producer.offered_samples==r->acquisition_producer.published_samples+r->acquisition_producer.dropped_samples);
    assert(r->acquisition_producer.published_samples==r->acquisition_consumer.consumed_samples+r->acquisition_pending_samples);
    assert(r->acquisition_consumer.consumed_samples==r->processed_samples+r->discarded_samples);
    assert(r->source_calls==r->generated_blocks+r->source_callback_failures+r->source_invalid_replies);
}
static void check_clean(const fixture *f,const sri_tasks_report *r) {
    assert(!f->tasks.running&&r->cleanup_safe&&sdk.used[0]==0&&sdk.used[1]==0);
    assert(sdk.allocation_calls==sdk.free_calls);
    assert(sdk.event_creations==sdk.event_deletions);
    assert(sdk.task_deletions==sdk.task_creations-(sdk.refuse_task_number?1u:0u));
    assert(r->acquisition_pending_blocks==0&&r->acquisition_pending_samples==0);
}
static unsigned decode_stream(const fixture *f,const sri_tasks_report *r,bool complete) {
    size_t offset=0;uint64_t lane_records[3]={0},lane_bytes[3]={0};
    uint32_t prior_sequence[3]={0};bool have_sequence[3]={false};unsigned tails=0;
    while(f->delivered_bytes-offset>=SRI_WIRE_HEADER_BYTES) {
        sri_record_header h;assert(sri_wire_header_decode(f->delivered+offset,SRI_WIRE_HEADER_BYTES,&h));
        size_t n=SRI_WIRE_HEADER_BYTES+h.payload_bytes;if(n>f->delivered_bytes-offset) break;
        const uint8_t *payload;assert(sri_wire_decode(f->delivered+offset,n,&h,&payload));
        assert(h.generation==f->tasks.config.generation&&h.first_index>(1ull<<53));
        assert((h.flags&SRI_SOURCE_FLAGS)==SRI_FLAG_SYNTHETIC);
        unsigned lane=(unsigned)sri_record_lane(h.kind);
        if(have_sequence[lane]) assert((uint32_t)(h.sequence-prior_sequence[lane])<0x80000000u&&h.sequence!=prior_sequence[lane]);
        have_sequence[lane]=true;prior_sequence[lane]=h.sequence;
        if(h.kind==SRI_RECORD_RAW) {
            for(uint32_t i=0;i<h.sample_count;++i) {
                sri_iq8 expected=sample_value(h.first_index+i);
                assert((int8_t)payload[2*i]==expected.i&&(int8_t)payload[2*i+1]==expected.q);
            }
        } else if(h.kind==SRI_RECORD_STATS) tails++;
        lane_records[lane]++;lane_bytes[lane]+=n;offset+=n;
    }
    if(complete) assert(offset==f->delivered_bytes);
    uint64_t accepted_bytes=0;
    for(unsigned i=0;i<3;++i) {
        assert(lane_records[i]==r->export_consumer[i].accepted_records);
        assert(lane_bytes[i]<=r->export_consumer[i].accepted_bytes);
        accepted_bytes+=r->export_consumer[i].accepted_bytes;
    }
    assert(accepted_bytes==f->delivered_bytes);return tails;
}
static unsigned case_count;
static uint64_t generated_total,processed_total,dropped_total;
static void record_case(const sri_tasks_report *r) {
    case_count++;generated_total+=r->generated_samples;processed_total+=r->processed_samples;
    dropped_total+=r->acquisition_producer.dropped_samples;
}
static void case_diagnostic(const fixture *f,const sri_tasks_config *c,const sri_tasks_report *r) {
    fprintf(stderr,"SRI_TASK_CASE {\"mode\":%u,\"status\":\"%s\",\"host_wait_quantum_ms\":%u,"
        "\"drain_timeout_ms\":%u,\"generated\":%" PRIu64 ",\"processed\":%" PRIu64 ","
        "\"discarded\":%" PRIu64 ",\"acquisition_dropped\":%" PRIu64 ",\"finish_complete\":%s,"
        "\"pending_bytes\":[%u,%u,%u],\"accounting_valid\":%s,\"wall_us\":%" PRIu64 "}\n",
        (unsigned)f->mode,sri_run_status_name(r->status),host_wait_quantum_ms,c->drain_timeout_ms,
        r->generated_samples,r->processed_samples,r->discarded_samples,r->acquisition_producer.dropped_samples,
        r->finish_complete?"true":"false",r->export_pending_bytes[0],r->export_pending_bytes[1],
        r->export_pending_bytes[2],r->accounting_valid?"true":"false",r->wall_us);
}
static void ordinary_cases(void) {
    const scenario modes[]={NORMAL,PAUSED_EXPORT,FINISH_RETRY,EXPLICIT_GAP,SOURCE_FAILURE,
        INVALID_SOURCE,PROCESS_FAILURE,INVALID_WRITE,PERMANENT_STALL,FINISH_NEVER,SLOW_PROCESS};
    for(unsigned i=0;i<sizeof(modes)/sizeof(modes[0]);++i) {
        reset_sdk();fixture *f=calloc(1,sizeof(*f));assert(f);f->mode=modes[i];
        sri_tasks_config c=configuration();c.memory=(sri_memory_profile)(i%3u);
        if(f->mode==PERMANENT_STALL||f->mode==FINISH_NEVER) c.drain_timeout_ms=40;
        if(f->mode==SLOW_PROCESS) {
            c.paced=false;c.source_yield_every=0;c.processing_yield_every=0;c.pool_slots=4;c.internal_slots=2;
            c.total_samples=30013;c.raw_capacity=512;c.drain_timeout_ms=500;
        }
        sri_tasks_ops ops=operations(f);sri_tasks_report r;
        bool ok=sri_tasks_run(&f->tasks,&c,&ops,&r);
        check_conservation(&r);check_clean(f,&r);
        case_diagnostic(f,&c,&r);
        if(f->mode==INVALID_WRITE) {
            assert(!ok&&!r.accounting_valid&&r.status==SRI_RUN_PROCESS_FAILED);
            assert(r.export_consumer[SRI_LANE_RAW].invalid_writes==1||r.export_consumer[SRI_LANE_EVENT].invalid_writes==1);
        } else assert(ok&&r.accounting_valid);
        if(f->mode==SOURCE_FAILURE) assert(r.status==SRI_RUN_SOURCE_FAILED&&r.source_callback_failures==1);
        else if(f->mode==INVALID_SOURCE) assert(r.status==SRI_RUN_SOURCE_FAILED&&r.source_invalid_replies==1);
        else if(f->mode==PROCESS_FAILURE) assert(r.status==SRI_RUN_PROCESS_FAILED&&r.process_failures==1);
        else if(f->mode==PERMANENT_STALL) {
            assert(r.status==SRI_RUN_EXPORT_INCOMPLETE&&f->delivered_bytes==0);
            assert(r.export_pending_bytes[SRI_LANE_RAW]>0&&r.export_pending_records[SRI_LANE_EVENT]>0);
        } else if(f->mode==FINISH_NEVER) assert(r.status==SRI_RUN_EXPORT_INCOMPLETE&&!r.finish_complete);
        else if(f->mode==SLOW_PROCESS) assert(r.status==SRI_RUN_ACCOUNTED_LOSS&&r.acquisition_producer.dropped_samples>0);
        else if(f->mode!=INVALID_WRITE) {
            assert(r.status==SRI_RUN_PASS&&r.processed_samples==c.total_samples&&r.finish_complete);
            assert(r.generation_time.count==r.generated_blocks&&r.processing_time.count==r.acquisition_consumer.consumed_blocks);
        }
        if(f->mode==FINISH_RETRY) assert(r.finish_calls>=20&&f->tail_emitted);
        bool drained=true;
        for(unsigned lane=0;lane<3;++lane) drained&=r.export_pending_bytes[lane]==0;
        /* Native Windows waits may be coarser than one millisecond. A deliberately
         * incomplete export can end inside a frame; validate its complete prefix
         * and exact accepted-byte accounting instead of asserting false delivery. */
        unsigned tails=decode_stream(f,&r,drained);
        if(r.status==SRI_RUN_PASS) assert(tails==1);
        record_case(&r);(free)(f);
    }
}
static void creation_refusal(void) {
    for(unsigned failure=0;failure<=3;++failure) {
        reset_sdk();sdk.refuse_event=failure==0;sdk.refuse_task_number=failure;
        fixture *f=calloc(1,sizeof(*f));assert(f);sri_tasks_config c=configuration();
        sri_tasks_ops ops=operations(f);sri_tasks_report r;
        assert(sri_tasks_run(&f->tasks,&c,&ops,&r));
        assert(r.status==SRI_RUN_TASK_REFUSED&&r.generated_samples==0);
        check_conservation(&r);check_clean(f,&r);record_case(&r);(free)(f);
    }
}
static void repeated_restart(void) {
    reset_sdk();fixture *f=calloc(1,sizeof(*f));assert(f);
    sri_tasks_config c=configuration();c.paced=false;c.total_samples=139;c.block_pairs=32;
    sri_tasks_ops ops=operations(f);sri_tasks_report r;
    for(unsigned i=0;i<49;++i) {
        f->mode=i%2u?PAUSED_EXPORT:NORMAL;f->generated=f->processed=f->finishes=f->writes=0;
        f->have_previous=f->tail_emitted=false;f->first_write_us=0;f->delivered_bytes=0;
        if(i) {
            f->tasks.config.generation++;
            assert(sri_tasks_run(&f->tasks,&f->tasks.config,&f->tasks.ops,&r));
        } else assert(sri_tasks_run(&f->tasks,&c,&ops,&r));
        if(r.status!=SRI_RUN_PASS)case_diagnostic(f,&f->tasks.config,&r);
        assert(r.status==SRI_RUN_PASS&&r.processed_samples==139);
        check_conservation(&r);check_clean(f,&r);assert(decode_stream(f,&r,true)==1);record_case(&r);
    }
    (free)(f);
}
static void coordinator_deadline(void) {
    reset_sdk();fixture *f=calloc(1,sizeof(*f));assert(f);
    sri_tasks_config c=configuration();c.sample_rate_hz=1000;c.max_wall_ms=15;c.drain_timeout_ms=50;
    sri_tasks_ops ops=operations(f);sri_tasks_report r;
    assert(sri_tasks_run(&f->tasks,&c,&ops,&r));
    assert(r.status==SRI_RUN_DEADLINE&&r.generated_samples<c.total_samples);
    check_conservation(&r);check_clean(f,&r);(void)decode_stream(f,&r,false);record_case(&r);(free)(f);
}
static void worker_stack_allocation_refusal(void) {
    for(unsigned site=11;site<=13;++site) {
        reset_sdk();fixture *f=calloc(1,sizeof(*f));assert(f);
        sri_tasks_config c=configuration();c.pool_slots=4;c.internal_slots=2;c.fail_allocation_number=site;
        sri_tasks_ops ops=operations(f);sri_tasks_report r;
        assert(!sri_tasks_run(&f->tasks,&c,&ops,&r));
        assert(r.status==SRI_RUN_ALLOCATION_REFUSED&&!r.completed&&r.cleanup_safe);
        assert(sdk.task_creations==0&&sdk.event_creations==0&&r.allocation_calls==site);
        check_clean(f,&r);case_count++;(free)(f);
    }
}
static void genuine_held_callback(void) {
    reset_sdk();fixture *f=calloc(1,sizeof(*f));assert(f);f->mode=HELD_SOURCE;
    sri_tasks_config c=configuration();c.max_wall_ms=200;c.drain_timeout_ms=20;c.paced=false;
    sri_tasks_ops ops=operations(f);sri_tasks_report r;
    assert(!sri_tasks_run(&f->tasks,&c,&ops,&r));
    assert(r.status==SRI_RUN_STUCK_HELD&&!r.completed&&!r.cleanup_safe&&!r.accounting_valid);
    assert(sri_atomic_load(&f->source_entered)&&f->tasks.running);
    size_t held=sdk.used[0]+sdk.used[1];assert(held>0&&sdk.task_deletions==0);
    assert(!sri_tasks_run(&f->tasks,&c,&ops,&r));
    assert(r.status==SRI_RUN_STUCK_HELD&&sdk.used[0]+sdk.used[1]==held);
    /* Fault-injection teardown only: release the external test gate, wait for
     * every owner to park, then join and free. This is not a production recovery
     * API and must not be mistaken for permission to free a STUCK_HELD context. */
    sri_atomic_store(&f->release_source,1);
    uint64_t limit=(uint64_t)esp_timer_get_time()+5000000;
    for(;;) {
        bool parked=true;for(unsigned i=0;i<3;++i) parked&=eTaskGetState(f->tasks.tasks[i])==eSuspended;
        if(parked) break;
        assert((uint64_t)esp_timer_get_time()<limit);sri_test_sleep(1);
    }
    for(unsigned i=0;i<3;++i) vTaskDelete(f->tasks.tasks[i]);
    vEventGroupDelete(f->tasks.events);
    for(unsigned i=0;i<f->tasks.config.pool_slots;++i) sri_policy_free(f->tasks.slots[i].samples);
    sri_policy_free(f->tasks.slots);sri_policy_free(f->tasks.enqueue_us);sri_policy_free(f->tasks.discard_buffer);
    for(unsigned i=0;i<3;++i) {sri_policy_free(f->tasks.stacks[i]);sri_policy_free(f->tasks.lane_memory[i]);}
    assert(sdk.used[0]+sdk.used[1]==0&&sdk.allocation_calls==sdk.free_calls);
    assert(sdk.task_deletions==3&&sdk.event_deletions==1);case_count++;(free)(f);
}
int main(int argc,char **argv) {
    if(argc==2) {
        char *end;unsigned long q=strtoul(argv[1],&end,10);
        assert(*argv[1]&&!*end&&q>=1&&q<=64);host_wait_quantum_ms=(unsigned)q;
    } else assert(argc==1);
    ordinary_cases();creation_refusal();repeated_restart();coordinator_deadline();
    worker_stack_allocation_refusal();genuine_held_callback();
    printf("SRI_TASK_THREADS {\"classification\":\"HOST_CONCURRENCY_NOT_RTOS_TIMING\","
        "\"status\":\"PASS\",\"cases\":%u,\"worker_threads_per_normal_run\":3,"
        "\"safe_restarts\":48,\"host_wait_quantum_ms\":%u,\"generated_samples\":%" PRIu64 ",\"processed_samples\":%" PRIu64 ","
        "\"acquisition_dropped_samples\":%" PRIu64 ",\"held_callback_retains_storage\":true,"
        "\"target_execution\":false}\n",case_count,host_wait_quantum_ms,generated_total,processed_total,dropped_total);
    return 0;
}
