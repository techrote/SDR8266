/* Real native producer/consumer threads exercise the exact two-owner queue.
 * This is a memory-publication/integrity check, never an ESP32 timing result. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include "../common/sri_cooperative.h"
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#define THREAD_RETURN DWORD WINAPI
#define THREAD_DONE return 0
static void pause_thread(void) {SwitchToThread();}
#else
#include <pthread.h>
#include <sched.h>
#define THREAD_RETURN void *
#define THREAD_DONE return NULL
static void pause_thread(void) {(void)sched_yield();}
#endif

typedef struct {
    sri_cooperative queue;
    sri_atomic_u32 producer_done;
    sri_coop_consumer expected;
    uint64_t source_samples,source_gaps,raw_drop_flags;
} campaign;
static void population(int8_t *iq,unsigned count,uint64_t first) {
    for(unsigned i=0;i<count;++i) {
        uint8_t a=(uint8_t)((first+i)*17u+11u),b=(uint8_t)((first+i)*29u+3u);
        memcpy(iq+2*i,&a,1);memcpy(iq+2*i+1,&b,1);
    }
}
static void account_expected(campaign *c,const int8_t *iq,unsigned count,uint64_t first) {
    sri_coop_consumer *o=&c->expected;
    if(!o->started) {o->started=true;o->first_index=first;}
    else if(first!=o->end_index) {assert(first>o->end_index);o->index_gaps++;o->missing_samples+=first-o->end_index;}
    for(unsigned i=0;i<count;++i) {
        int64_t a=iq[2*i],b=iq[2*i+1];
        uint64_t power=(uint64_t)(a*a+b*b);
        o->sum_i+=a;o->sum_q+=b;o->sum_power+=power;
        if(power>o->peak_power)o->peak_power=(uint32_t)power;
        o->clipped_components+=(a==-128||a==127)+(b==-128||b==127);
    }
    o->end_index=first+count;o->samples+=count;o->frames++;
}
static THREAD_RETURN produce(void *argument) {
    campaign *c=argument;
    static const unsigned counts[]={1,7,32,127,512,63,256};
    int8_t iq[SRI_COOP_MAX_PAIRS*2];
    uint64_t first=(1ull<<53)+123;
    for(unsigned n=0;n<50000;++n) {
        unsigned count=counts[n%(sizeof(counts)/sizeof(counts[0]))];
        uint16_t flags=0;
        if(n&&n%97==0) {first+=13;flags|=1;c->source_gaps++;}
        if(n%257==0) {flags|=2;c->raw_drop_flags++;}
        population(iq,count,first);c->source_samples+=count;
        if(sri_coop_offer(&c->queue,first,iq,(uint16_t)count,flags))
            account_expected(c,iq,count,first);
        first+=count;
        if(n%31==0)pause_thread();
    }
    sri_atomic_store(&c->producer_done,1);THREAD_DONE;
}
static THREAD_RETURN consume(void *argument) {
    campaign *c=argument;unsigned rounds=0;
    for(;;) {
        unsigned budget=1+(rounds*17u)%64;
        unsigned serviced=sri_coop_service(&c->queue,budget);
        assert(serviced<=budget&&serviced<=SRI_COOP_SLICE_PAIRS);
        if(!serviced&&sri_atomic_load(&c->producer_done)&&!sri_coop_pending(&c->queue))break;
        if(!serviced||rounds%53==0)pause_thread();
        rounds++;
    }
    THREAD_DONE;
}
int main(void) {
    campaign c={0};assert(sri_coop_begin(&c.queue,91));
    sri_atomic_store(&c.queue.head,UINT32_MAX-1u);
    sri_atomic_store(&c.queue.tail,UINT32_MAX-1u);
#ifdef _WIN32
    HANDLE p=CreateThread(NULL,0,produce,&c,0,NULL),q=CreateThread(NULL,0,consume,&c,0,NULL);
    assert(p&&q);assert(WaitForSingleObject(p,INFINITE)==WAIT_OBJECT_0);
    assert(WaitForSingleObject(q,INFINITE)==WAIT_OBJECT_0);CloseHandle(p);CloseHandle(q);
#else
    pthread_t p,q;assert(!pthread_create(&p,NULL,produce,&c));
    assert(!pthread_create(&q,NULL,consume,&c));assert(!pthread_join(p,NULL));assert(!pthread_join(q,NULL));
#endif
    sri_coop_finish(&c.queue);assert(sri_coop_accounting_valid(&c.queue));
    const sri_coop_producer *pstats=&c.queue.producer;
    const sri_coop_consumer *actual=&c.queue.consumer,*expected=&c.expected;
    assert(pstats->offered_frames==50000&&pstats->offered_samples==c.source_samples);
    assert(pstats->source_index_gaps==c.source_gaps&&pstats->source_missing_samples==13*c.source_gaps);
    assert(pstats->acquisition_gap_flags==c.source_gaps&&pstats->raw_drop_flags==c.raw_drop_flags);
    assert(!pstats->invalid_frames&&pstats->high_water_blocks<=SRI_COOP_SLOTS);
    assert(actual->frames>0&&actual->frames==expected->frames&&actual->samples==expected->samples);
    assert(actual->first_index==expected->first_index&&actual->end_index==expected->end_index);
    assert(actual->index_gaps==expected->index_gaps&&actual->missing_samples==expected->missing_samples);
    assert(actual->sum_i==expected->sum_i&&actual->sum_q==expected->sum_q);
    assert(actual->sum_power==expected->sum_power&&actual->peak_power==expected->peak_power);
    assert(actual->clipped_components==expected->clipped_components);
    printf("SRI_COOPERATIVE_THREADS {\"source\":\"generated-host\",\"offered_frames\":50000,"
        "\"offered_samples\":%" PRIu64 ",\"accepted_samples\":%" PRIu64 ",\"refused_samples\":%" PRIu64
        ",\"exact_moments_and_indices\":true,\"target_timing\":\"NOT_RUN\"}\n",
        pstats->offered_samples,pstats->accepted_samples,pstats->refused_samples);
    return 0;
}
