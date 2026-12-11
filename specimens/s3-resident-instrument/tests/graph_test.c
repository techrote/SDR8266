#include "sri_graph.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    uint64_t records[9], bytes, raw_samples, event_samples, events;
    uint64_t event_id;
    uint32_t event_next, event_total;
    bool reject_event_once, rejected;
} sink_state;
static sri_iq8 sample(uint64_t index) {
    double phase=6.283185307179586*17.0*(double)(index%512u)/512.0;
    int amp=(index>=4096u && index<5120u)?90:2;
    sri_iq8 x={(int8_t)lround(amp*cos(phase)),(int8_t)lround(amp*sin(phase))};
    return x;
}
static bool sink(void *context,const sri_record_header *h,const void *data) {
    sink_state *s=context;
    uint8_t frame[SRI_WIRE_HEADER_BYTES+SRI_WIRE_MAX_PAYLOAD];
    const uint8_t *p=data,*decoded;
    sri_record_header got;
    size_t n=sri_wire_encode(frame,sizeof(frame),h,data);
    assert(n==SRI_WIRE_HEADER_BYTES+h->payload_bytes);
    assert(sri_wire_decode(frame,n,&got,&decoded));
    assert(got.kind==h->kind && got.first_index==h->first_index);
    assert((h->flags&SRI_SOURCE_FLAGS)==SRI_FLAG_SYNTHETIC);
    if(h->kind==SRI_RECORD_EVENT) {
        uint64_t id=sri_get_u64(p);
        uint32_t offset=sri_get_u32(p+20),total=sri_get_u32(p+16);
        if(s->reject_event_once && offset>0 && !s->rejected) {
            s->rejected=true; return false;
        }
        if(id!=s->event_id) {
            assert(offset==0);
            if(s->event_id) assert(s->event_next==s->event_total);
            s->event_id=id; s->event_next=0; s->event_total=total;
        }
        assert(offset==s->event_next && total==s->event_total);
        for(uint32_t i=0;i<h->sample_count;i++) {
            sri_iq8 expected=sample(h->first_index+i);
            assert(p[SRI_EVENT_PREFIX_BYTES+2u*i]==(uint8_t)expected.i);
            assert(p[SRI_EVENT_PREFIX_BYTES+2u*i+1u]==(uint8_t)expected.q);
        }
        s->event_next+=h->sample_count; s->event_samples+=h->sample_count;
        if(s->event_next==s->event_total) s->events++;
    } else if(h->kind==SRI_RECORD_RAW) {
        for(uint32_t i=0;i<h->sample_count;i++) {
            sri_iq8 expected=sample(h->first_index+i);
            assert(p[2u*i]==(uint8_t)expected.i && p[2u*i+1u]==(uint8_t)expected.q);
        }
        s->raw_samples+=h->sample_count;
    }
    s->records[h->kind]++; s->bytes+=n;
    return true;
}
static void *allocate(size_t n,void **original) {
    *original=malloc(n+15u); assert(*original);
    return (void*)(((uintptr_t)*original+15u)&~(uintptr_t)15u);
}
static void test_profile(sri_profile profile) {
    sri_graph_config c=sri_graph_defaults(profile);
    c.config_id=0x10203040u;
    c.observer.window_samples=64;c.observer.warmup_windows=4;
    c.observer.attack_windows=1;c.observer.release_windows=1;
    c.observer.minimum_power=100;c.observer.threshold_ratio=6;c.observer.release_ratio=2;
    sri_graph g; sink_state s={0}; s.reject_event_once=true;
    void *a,*b;size_t hn=sri_graph_hot_bytes(&c),cn=sri_graph_cold_bytes(&c);
    void *hot=allocate(hn,&a),*cold=allocate(cn,&b);
    assert(sri_graph_init(&g,&c,hot,hn,cold,cn,sink,&s));
    uint64_t index=0;unsigned partitions[]={1,17,3,511,128,37,256};
    while(index<16384u) {
        unsigned count=partitions[g.stats.input_blocks%7u];
        if(index+count>16384u) count=(unsigned)(16384u-index);
        sri_iq8 block[512];for(unsigned i=0;i<count;i++)block[i]=sample(index+i);
        sri_sample_meta m={0};m.first_index=index;m.generation=1;m.epoch=7;
        m.config_id=g.config.config_id;m.sample_rate_hz=c.sample_rate_hz;
        m.count=(uint16_t)count;m.flags=SRI_FLAG_SYNTHETIC;
        if(index+count==16384u)m.flags|=SRI_FLAG_END_EPOCH;
        assert(sri_graph_feed(&g,&m,block));
        index+=count;
    }
    for(unsigned i=0;i<8u && !sri_graph_finish(&g);i++){}
    assert(g.finished && !g.faulted && g.stats.input_samples==16384u);
    assert(sri_graph_finish(&g));
    assert(s.records[SRI_RECORD_CONFIG]==1 && s.records[SRI_RECORD_STATS]>=1);
    if(profile==SRI_PROFILE_RAW) assert(s.raw_samples==16384u);
    if(g.spectral_enabled) {
        uint64_t windows=1u+(16384u-c.fft_size)/c.hop_size;
        assert(s.records[SRI_RECORD_SPECTRUM]==windows/c.averages);
    }
    if(g.channel_enabled) assert(s.records[SRI_RECORD_CHANNEL]>0 && g.stats.channel_outputs>0);
    if(g.event_enabled) {
        assert(s.events==1 && s.rejected && g.stats.partial_event_retries==1);
        assert(g.stats.fully_enqueued_events==1 && s.event_next==s.event_total);
    }
    free(a);free(b);
}
static void test_boundaries(void) {
    sri_graph_config c=sri_graph_defaults(SRI_PROFILE_HYBRID);c.config_id=42;
    sri_graph g; sink_state s={0};void *a,*b;
    size_t hn=sri_graph_hot_bytes(&c),cn=sri_graph_cold_bytes(&c);
    void *hot=allocate(hn,&a),*cold=allocate(cn,&b);
    assert(!sri_graph_init(&g,&c,hot,hn-1u,cold,cn,sink,&s));
    assert(!sri_graph_init(&g,&c,hot,hn,hot,cn,sink,&s));
    assert(!sri_graph_init(&g,&c,(uint8_t*)hot+1,hn,cold,cn,sink,&s));
    assert(sri_graph_init(&g,&c,hot,hn,cold,cn,sink,&s));
    sri_iq8 x[256];for(unsigned i=0;i<256;i++)x[i]=sample(i);
    sri_sample_meta m={0};m.generation=1;m.epoch=1;m.config_id=42;
    m.sample_rate_hz=c.sample_rate_hz;m.count=256;m.flags=SRI_FLAG_SYNTHETIC;
    assert(sri_graph_feed(&g,&m,x));
    m.first_index=512;
    assert(!sri_graph_feed(&g,&m,x));
    assert(g.stats.input_samples==256 && g.stats.refused_blocks==1);
    m.flags|=SRI_FLAG_GAP_BEFORE;m.epoch=2;
    assert(sri_graph_feed(&g,&m,x));
    assert(g.stats.explicit_gaps==1);
    m.first_index=768;m.flags=SRI_FLAG_SYNTHETIC|SRI_FLAG_END_EPOCH;
    assert(sri_graph_feed(&g,&m,x));
    m.first_index=1024;m.flags=SRI_FLAG_SYNTHETIC;
    assert(!sri_graph_feed(&g,&m,x));
    assert(sri_graph_finish(&g));
    assert(sri_graph_init(&g,&c,hot,hn,cold,cn,sink,&s));
    m.first_index=UINT64_MAX-15u;m.count=16;
    assert(!sri_graph_feed(&g,&m,x));
    m.first_index=0;m.count=1;m.flags=SRI_FLAG_SYNTHETIC|SRI_FLAG_REPLAY;
    assert(!sri_graph_feed(&g,&m,x));
    free(a);free(b);
}
int main(void) {
    for(unsigned p=0;p<SRI_PROFILE_COUNT;p++)test_profile((sri_profile)p);
    test_boundaries();
    puts("PASS graph: eight actual workloads, CRC-framed records, irregular partitions, exact raw/event samples, chunk retry, gaps and admission");
    return 0;
}
