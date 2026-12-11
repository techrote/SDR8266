#include "../common/sri_pipeline.h"
#include "../common/sri_wire.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#define THREAD_RETURN DWORD WINAPI
#define THREAD_DONE return 0
static void yield_thread(void){SwitchToThread();}
#else
#include <pthread.h>
#include <sched.h>
#define THREAD_RETURN void *
#define THREAD_DONE return NULL
static void yield_thread(void){sched_yield();}
#endif

static sri_sample_meta meta(uint64_t first,uint16_t count){
    sri_sample_meta m={.first_index=first,.timestamp_us=first*8,.generation=1,
        .epoch=7,.config_id=0x13579bdfu,.sample_rate_hz=125000,.count=count,.flags=SRI_FLAG_SYNTHETIC};
    return m;
}
static sri_iq8 pattern(uint64_t n){
    return (sri_iq8){(int8_t)((n*17+11)&255),(int8_t)((n*29+3)&255)};
}
static void fill(sri_iq8 *x,uint64_t first,unsigned count){
    for(unsigned i=0;i<count;++i)x[i]=pattern(first+i);
}
static void check_samples(const sri_sample_slot *s){
    for(unsigned i=0;i<s->meta.count;++i){
        sri_iq8 v=pattern(s->meta.first_index+i);
        assert(v.i==s->samples[i].i&&v.q==s->samples[i].q);
    }
}
static void queue_boundaries(void){
    sri_acq_queue q;sri_iq8 a[64],b[64],input[64];
    sri_sample_slot slots[2]={{{0},a},{{0},b}};
    assert(!sri_acq_init(&q,slots,3,64,1));
    assert(!sri_acq_init(&q,slots,2,513,1));
    slots[1].samples=a;assert(!sri_acq_init(&q,slots,2,64,1));slots[1].samples=b;
    assert(sri_acq_init(&q,slots,2,64,1));
    for(unsigned i=0;i<4;++i){
        sri_sample_meta m=meta(i*64,64);fill(input,m.first_index,64);
        assert(sri_acq_offer(&q,&m,input)==(i<2));
    }
    assert(sri_acq_occupancy(&q)==2&&q.producer.dropped_samples==128);
    assert(sri_acq_accounting_valid(&q));
    sri_lease lease;const sri_sample_slot *s=sri_acq_peek(&q,1,&lease);
    assert(s&&s->meta.first_index==0);check_samples(s);
    assert(!sri_acq_peek(&q,1,&lease));
    assert(sri_acq_release(&q,lease));assert(!sri_acq_release(&q,lease));
    sri_sample_meta m=meta(256,64);fill(input,m.first_index,64);
    assert(sri_acq_offer(&q,&m,input));
    s=sri_acq_peek(&q,1,&lease);assert(s&&s->meta.first_index==64);
    assert(sri_acq_release(&q,lease));
    s=sri_acq_peek(&q,1,&lease);
    assert(s&&s->meta.first_index==256&&(s->meta.flags&SRI_FLAG_GAP_BEFORE));
    check_samples(s);assert(sri_acq_release(&q,lease));assert(sri_acq_accounting_valid(&q));
    m=meta(321,1);assert(!sri_acq_offer(&q,&m,input));
    m=meta(320,1);m.epoch++;assert(!sri_acq_offer(&q,&m,input));
    m.flags|=SRI_FLAG_GAP_BEFORE;assert(sri_acq_offer(&q,&m,input));
    s=sri_acq_peek(&q,1,&lease);assert(s);assert(sri_acq_release(&q,lease));
    m=meta(UINT64_MAX,1);m.flags|=SRI_FLAG_GAP_BEFORE;assert(!sri_acq_offer(&q,&m,input));
    m=meta(0,1);m.epoch=9;m.flags|=SRI_FLAG_GAP_BEFORE|SRI_FLAG_END_EPOCH;
    assert(sri_acq_offer(&q,&m,input));
    m.first_index=1;m.flags=SRI_FLAG_SYNTHETIC;assert(!sri_acq_offer(&q,&m,input));
    m.flags|=SRI_FLAG_GAP_BEFORE;assert(!sri_acq_offer(&q,&m,input));
    m.epoch++;assert(sri_acq_offer(&q,&m,input));assert(sri_acq_accounting_valid(&q));
    while((s=sri_acq_peek(&q,1,&lease)))assert(sri_acq_release(&q,lease));
    sri_iq8 *dst=sri_acq_borrow(&q,1,&lease);assert(dst);
    m=meta(0,1);m.epoch=11;m.flags|=SRI_FLAG_GAP_BEFORE;
    assert(!sri_acq_offer(&q,&m,input));assert(!sri_acq_note_drop(&q,&m));
    assert(sri_acq_cancel(&q,lease));assert(!sri_acq_commit(&q,lease,&m));
    assert(sri_acq_init(&q,slots,2,64,2));assert(!sri_acq_borrow(&q,1,&lease));
    assert(!sri_acq_commit(&q,(sri_lease){1,0},&m));assert(sri_acq_accounting_valid(&q));
}
static void queue_wrap(void){
    sri_acq_queue q;sri_iq8 arrays[4][16];sri_sample_slot slots[4];
    for(unsigned i=0;i<4;++i)slots[i].samples=arrays[i];
    assert(sri_acq_init(&q,slots,4,16,1));
    sri_atomic_store(&q.head,UINT32_MAX-1u);sri_atomic_store(&q.tail,UINT32_MAX-1u);
    for(unsigned n=0;n<8;++n){
        sri_lease p,c;sri_iq8 *dst=sri_acq_borrow(&q,1,&p);assert(dst);fill(dst,n*16,16);
        sri_sample_meta m=meta(n*16,16);assert(sri_acq_commit(&q,p,&m));
        const sri_sample_slot *s=sri_acq_peek(&q,1,&c);assert(s);check_samples(s);
        assert(sri_acq_release(&q,c));
    }
    assert(sri_atomic_load(&q.head)==6&&sri_acq_accounting_valid(&q));
}
typedef struct{
    sri_acq_queue q;sri_sample_slot slots[8];sri_iq8 arrays[8][16];
    sri_atomic_u32 done;uint64_t observed,last;
} concurrent;
static THREAD_RETURN producer(void *arg){
    concurrent *t=(concurrent *)arg;sri_iq8 data[16];
    for(uint64_t k=0;k<50000;++k){
        sri_sample_meta m=meta(k*16,16);fill(data,m.first_index,16);
        (void)sri_acq_offer(&t->q,&m,data);
        if(k%97==0)yield_thread();
    }
    sri_atomic_store(&t->done,1);THREAD_DONE;
}
static THREAD_RETURN consumer(void *arg){
    concurrent *t=(concurrent *)arg;
    for(;;){
        sri_lease lease;const sri_sample_slot *s=sri_acq_peek(&t->q,1,&lease);
        if(!s){
            if(sri_atomic_load(&t->done)&&!sri_acq_occupancy(&t->q))break;
            yield_thread();continue;
        }
        if(t->observed&&s->meta.first_index!=t->last)assert(s->meta.flags&SRI_FLAG_GAP_BEFORE);
        assert(!t->observed||s->meta.first_index>=t->last);
        check_samples(s);t->last=s->meta.first_index+s->meta.count;t->observed++;
        assert(sri_acq_release(&t->q,lease));
        if(t->observed%37==0)yield_thread();
    }
    THREAD_DONE;
}
static void concurrent_queue(void){
    concurrent t={0};
    for(unsigned i=0;i<8;++i)t.slots[i].samples=t.arrays[i];
    assert(sri_acq_init(&t.q,t.slots,8,16,1));
#ifdef _WIN32
    HANDLE p=CreateThread(NULL,0,producer,&t,0,NULL),c=CreateThread(NULL,0,consumer,&t,0,NULL);
    assert(p&&c);
    assert(WaitForSingleObject(p,INFINITE)==WAIT_OBJECT_0);
    assert(WaitForSingleObject(c,INFINITE)==WAIT_OBJECT_0);
    CloseHandle(p);CloseHandle(c);
#else
    pthread_t p,c;
    assert(!pthread_create(&p,NULL,producer,&t));assert(!pthread_create(&c,NULL,consumer,&t));
    assert(!pthread_join(p,NULL));assert(!pthread_join(c,NULL));
#endif
    assert(t.observed>0&&t.q.producer.offered_blocks==50000&&sri_acq_accounting_valid(&t.q));
    printf("SRI_CONCURRENCY {\"source\":\"generated-host\",\"offered_blocks\":50000,\"consumed_blocks\":%llu,\"refused_full\":%llu,\"sample_integrity\":true}\n",
        (unsigned long long)t.observed,(unsigned long long)t.q.producer.refused_full);
}
static sri_record_header raw_header(unsigned pairs){
    sri_record_header h={.kind=SRI_RECORD_RAW,.flags=SRI_FLAG_SYNTHETIC,.encoding=SRI_ENCODING_IQ8,
        .payload_bytes=pairs*2,.generation=1,.epoch=7,.config_id=0x12345678u,
        .first_index=0x123456789abcdef0ull,.timestamp_us=123456,
        .sample_rate_hz=125000,.stride=1,.sample_count=pairs};
    return h;
}
typedef struct{uint8_t bytes[65536];size_t used,limit;unsigned calls;bool stalls;} collector;
static size_t collect(void *context,const uint8_t *p,size_t n){
    collector *c=(collector *)context;c->calls++;
    if(c->stalls&&c->calls%7==0)return 0;
    if(n>c->limit)n=c->limit;
    assert(c->used+n<=sizeof(c->bytes));
    memcpy(c->bytes+c->used,p,n);c->used+=n;return n;
}
static size_t stalled(void *context,const uint8_t *p,size_t n){
    (void)context;(void)p;(void)n;return 0;
}
static size_t invalid_write(void *context,const uint8_t *p,size_t n){
    (void)context;(void)p;return n+1;
}
static unsigned decode_collected(const collector *c,uint8_t *order,uint32_t *sequences){
    size_t offset=0;unsigned records=0;
    while(offset<c->used){
        sri_record_header h;const uint8_t *p;
        assert(sri_wire_header_decode(c->bytes+offset,c->used-offset,&h));
        size_t n=SRI_WIRE_HEADER_BYTES+h.payload_bytes;
        assert(sri_wire_decode(c->bytes+offset,n,&h,&p));
        if(order)order[records]=h.kind;
        if(sequences)sequences[records]=h.sequence;
        records++;offset+=n;
    }
    assert(offset==c->used);return records;
}
static void wire_and_backpressure(void){
    assert(sri_crc32(0,"123456789",9)==0xcbf43926u);
    assert(sri_crc32(sri_crc32(0,"1234",4),"56789",5)==0xcbf43926u);
    uint8_t population[4096];
    for(unsigned i=0;i<sizeof(population);++i)population[i]=(uint8_t)(i*31u+(i>>3));
    for(unsigned n=0;n<=sizeof(population);++n)
        assert(sri_crc32(0,population,n)==sri_crc32_reference(0,population,n));
    uint8_t payload[64];for(unsigned i=0;i<64;++i)payload[i]=(uint8_t)i;
    sri_record_header h=raw_header(32),decoded;uint8_t encoded[128];const uint8_t *p;
    assert(sri_wire_encode(encoded,sizeof(encoded),&h,payload)==128);
    assert(!memcmp(encoded,"SRI2\1\1\4\0\100\0\1\0",12));
    assert(sri_wire_decode(encoded,sizeof(encoded),&decoded,&p));
    assert(decoded.first_index==h.first_index&&!memcmp(p,payload,64));
    encoded[90]^=1;assert(!sri_wire_decode(encoded,sizeof(encoded),&decoded,&p));encoded[90]^=1;
    encoded[4]=2;assert(!sri_wire_decode(encoded,sizeof(encoded),&decoded,&p));encoded[4]=1;
    assert(!sri_wire_decode(encoded,sizeof(encoded)-1,&decoded,&p));
    sri_export e;uint8_t event[512],summary[512],raw[512];
    assert(sri_export_init(&e,1,event,sizeof(event),summary,sizeof(summary),raw,sizeof(raw)));
    for(unsigned i=0;i<4;++i)assert(sri_export_emit(&e,&h,payload)==SRI_EXPORT_OK);
    assert(sri_export_emit(&e,&h,payload)==SRI_EXPORT_FULL);
    sri_record_header stats=h;
    stats.kind=SRI_RECORD_STATS;stats.encoding=SRI_ENCODING_JSON_UTF8;stats.payload_bytes=2;stats.sample_count=0;
    assert(sri_export_emit(&e,&stats,"{}")==SRI_EXPORT_OK);
    uint8_t ep[SRI_EVENT_PREFIX_BYTES+4]={0};
    sri_put_u64(ep,99);sri_put_u64(ep+8,h.first_index);sri_put_u32(ep+16,2);
    ep[28]=1;ep[29]=2;ep[30]=3;ep[31]=4;
    sri_record_header ev=h;
    ev.kind=SRI_RECORD_EVENT;ev.encoding=SRI_ENCODING_EVENT_IQ8;ev.payload_bytes=sizeof(ep);ev.sample_count=2;
    assert(sri_export_emit(&e,&ev,ep)==SRI_EXPORT_OK);
    uint32_t before=sri_export_occupancy(&e,SRI_LANE_EVENT);
    assert(!sri_export_pump(&e,4096,stalled,NULL));
    assert(sri_export_occupancy(&e,SRI_LANE_EVENT)==before);
    collector c={.limit=13,.stalls=true};unsigned guard=0;
    while(!sri_export_empty(&e)){
        sri_export_pump(&e,37,collect,&c);assert(++guard<1000);
    }
    uint8_t order[8];uint32_t seq[8];assert(decode_collected(&c,order,seq)==6);
    assert(order[0]==SRI_RECORD_EVENT&&order[1]==SRI_RECORD_STATS&&order[2]==SRI_RECORD_RAW&&seq[5]==3);
    assert(sri_export_accounting_valid(&e));
    assert(e.lanes[SRI_LANE_RAW].producer.refused_records==1);
    assert(sri_export_emit(&e,&h,payload)==SRI_EXPORT_OK);
    c=(collector){.limit=1};assert(sri_export_pump(&e,1,collect,&c)==1);
    assert(sri_export_emit(&e,&ev,ep)==SRI_EXPORT_OK);
    c.limit=4096;
    while(!sri_export_empty(&e))sri_export_pump(&e,4096,collect,&c);
    assert(decode_collected(&c,order,seq)==2);
    assert(order[0]==SRI_RECORD_RAW&&order[1]==SRI_RECORD_EVENT&&seq[0]==5);
    assert(sri_export_accounting_valid(&e));
    h.generation=2;assert(sri_export_emit(&e,&h,payload)==SRI_EXPORT_STALE);h.generation=1;
    assert(sri_export_emit(&e,&h,payload)==SRI_EXPORT_OK);
    assert(!sri_export_pump(&e,4096,invalid_write,NULL)&&e.faulted);
    assert(!sri_export_accounting_valid(&e));
}
static void export_wrap(void){
    sri_export e;uint8_t raw[256],payload[64]={0};
    assert(sri_export_init(&e,1,NULL,0,NULL,0,raw,sizeof(raw)));
    sri_export_ring *r=&e.lanes[SRI_LANE_RAW];
    sri_atomic_store(&r->head,UINT32_MAX-31u);sri_atomic_store(&r->tail,UINT32_MAX-31u);
    r->producer.next_sequence=UINT32_MAX;
    sri_record_header h=raw_header(32);
    assert(sri_export_emit(&e,&h,payload)==SRI_EXPORT_OK);
    assert(sri_export_emit(&e,&h,payload)==SRI_EXPORT_OK);
    collector c={.limit=11};
    while(!sri_export_empty(&e))sri_export_pump(&e,17,collect,&c);
    uint32_t seq[2];assert(decode_collected(&c,NULL,seq)==2&&seq[0]==UINT32_MAX&&seq[1]==0);
    assert(sri_export_accounting_valid(&e));
    h.kind=SRI_RECORD_STATS;h.encoding=SRI_ENCODING_JSON_UTF8;h.payload_bytes=2;h.sample_count=0;
    assert(sri_export_emit(&e,&h,"{}")==SRI_EXPORT_FULL&&sri_export_accounting_valid(&e));
}

typedef struct {
    uint8_t record[SRI_WIRE_HEADER_BYTES+SRI_WIRE_MAX_PAYLOAD];
    size_t filled,expected;
    uint64_t records[SRI_LANE_COUNT],bytes;
    uint32_t last_sequence[SRI_LANE_COUNT];
    unsigned calls;
} stream_verifier;
static size_t verify_write(void *context,const uint8_t *bytes,size_t count) {
    stream_verifier *v=context;v->calls++;
    if(v->calls%11u==0) return 0;
    if(count>37) count=37;
    for(size_t i=0;i<count;++i) {
        assert(v->filled<sizeof(v->record));
        v->record[v->filled++]=bytes[i];
        if(v->filled==SRI_WIRE_HEADER_BYTES) {
            sri_record_header h;
            assert(sri_wire_header_decode(v->record,v->filled,&h));
            v->expected=SRI_WIRE_HEADER_BYTES+h.payload_bytes;
        }
        if(v->expected&&v->filled==v->expected) {
            sri_record_header h;const uint8_t *payload;
            assert(sri_wire_decode(v->record,v->filled,&h,&payload));
            sri_lane lane=sri_record_lane(h.kind);
            if(v->records[lane]) {
                uint32_t delta=h.sequence-v->last_sequence[lane];
                assert(delta>0&&delta<0x80000000u);
            }
            v->last_sequence[lane]=h.sequence;v->records[lane]++;
            if(h.kind==SRI_RECORD_RAW) {
                for(unsigned k=0;k<h.sample_count;++k) {
                    sri_iq8 want=pattern(h.first_index+k);
                    assert(payload[2*k]==(uint8_t)want.i&&payload[2*k+1]==(uint8_t)want.q);
                }
            }
            v->filled=v->expected=0;
        }
    }
    v->bytes+=count;
    if(v->calls%3==0) yield_thread();
    return count;
}
typedef struct {
    sri_export queue;uint8_t events[512],summary[512],raw[2048];
    sri_atomic_u32 done;stream_verifier verifier;
} export_campaign;
static THREAD_RETURN export_producer(void *arg) {
    export_campaign *t=arg;sri_iq8 iq[32];
    for(uint32_t i=0;i<20000;++i) {
        sri_record_header h=raw_header(32);
        h.first_index=(uint64_t)i*32;fill(iq,h.first_index,32);
        sri_export_result status=sri_export_emit(&t->queue,&h,iq);
        assert(status==SRI_EXPORT_OK||status==SRI_EXPORT_FULL);
        if(i%17==0) {
            h.kind=SRI_RECORD_STATS;h.encoding=SRI_ENCODING_JSON_UTF8;h.payload_bytes=2;h.sample_count=0;
            status=sri_export_emit(&t->queue,&h,"{}");
            assert(status==SRI_EXPORT_OK||status==SRI_EXPORT_FULL);
        }
        if(i%113==0) {
            uint8_t payload[SRI_EVENT_PREFIX_BYTES+4]={0};
            sri_put_u64(payload,(uint64_t)i+1);sri_put_u64(payload+8,h.first_index);
            sri_put_u32(payload+16,2);
            h.kind=SRI_RECORD_EVENT;h.encoding=SRI_ENCODING_EVENT_IQ8;h.payload_bytes=sizeof(payload);h.sample_count=2;
            status=sri_export_emit(&t->queue,&h,payload);
            assert(status==SRI_EXPORT_OK||status==SRI_EXPORT_FULL);
        }
        if(i%97==0) yield_thread();
    }
    sri_atomic_store(&t->done,1);THREAD_DONE;
}
static THREAD_RETURN export_consumer(void *arg) {
    export_campaign *t=arg;
    for(;;) {
        sri_export_pump(&t->queue,271,verify_write,&t->verifier);
        assert(!t->queue.faulted);
        if(sri_atomic_load(&t->done)&&sri_export_empty(&t->queue)) break;
        yield_thread();
    }
    THREAD_DONE;
}
static void concurrent_export(void) {
    export_campaign t={0};
    assert(sri_export_init(&t.queue,1,t.events,sizeof(t.events),t.summary,sizeof(t.summary),t.raw,sizeof(t.raw)));
#ifdef _WIN32
    HANDLE p=CreateThread(NULL,0,export_producer,&t,0,NULL),c=CreateThread(NULL,0,export_consumer,&t,0,NULL);
    assert(p&&c);assert(WaitForSingleObject(p,INFINITE)==WAIT_OBJECT_0);
    assert(WaitForSingleObject(c,INFINITE)==WAIT_OBJECT_0);CloseHandle(p);CloseHandle(c);
#else
    pthread_t p,c;
    assert(!pthread_create(&p,NULL,export_producer,&t));assert(!pthread_create(&c,NULL,export_consumer,&t));
    assert(!pthread_join(p,NULL));assert(!pthread_join(c,NULL));
#endif
    assert(!t.verifier.filled&&sri_export_accounting_valid(&t.queue));
    uint64_t accepted=0,refused=0;
    for(unsigned i=0;i<SRI_LANE_COUNT;++i) {
        assert(t.verifier.records[i]==t.queue.lanes[i].consumer.accepted_records);
        accepted+=t.queue.lanes[i].consumer.accepted_records;
        refused+=t.queue.lanes[i].producer.refused_records;
    }
    assert(t.verifier.records[SRI_LANE_RAW]>0&&t.verifier.records[SRI_LANE_EVENT]>0);
    printf("SRI_EXPORT_CONCURRENCY {\"accepted_records\":%llu,\"refused_records\":%llu,\"crc_and_samples_valid\":true}\n",
        (unsigned long long)accepted,(unsigned long long)refused);
}

int main(void){
    queue_boundaries();queue_wrap();concurrent_queue();wire_and_backpressure();export_wrap();concurrent_export();
    puts("SRI_PIPELINE_PASS: ownership, lifecycle, 32-bit wrap, host SPSC concurrency, CRC, priority reserve, partial writes, backpressure");
    return 0;
}
