#include "sri_graph.h"
#include <assert.h>
#include <math.h>
#include <float.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    uint64_t records[9], bytes, raw_samples, event_samples, events;
    uint64_t event_id;
    uint32_t event_next, event_total;
    bool reject_event_once, rejected;
    uint32_t expected_stride,expected_delay;
    uint64_t channel_next[4]; bool channel_seen[4],channel_float;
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
    } else if(h->kind==SRI_RECORD_CHANNEL) {
        uint32_t ch=sri_get_u32(p);assert(ch<4);
        assert(sri_get_u32(p+4)==s->expected_delay && h->stride==s->expected_stride);
        assert(h->encoding==(s->channel_float?SRI_ENCODING_CHANNEL_F32_VALID:SRI_ENCODING_CHANNEL_IQ16));
        assert(h->payload_bytes==(s->channel_float?SRI_CHANNEL_VALID_PREFIX_BYTES:SRI_CHANNEL_PREFIX_BYTES)+h->sample_count*(s->channel_float?16u:4u));
        if(s->channel_seen[ch])assert(h->first_index==s->channel_next[ch]);
        else assert(h->first_index>=s->expected_delay);
        s->channel_seen[ch]=true;s->channel_next[ch]=h->first_index+(uint64_t)h->sample_count*h->stride;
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
static void test_profile(sri_graph_config c) {
    sri_profile profile=c.profile;
    c.config_id=0x10203040u;
    c.observer.window_samples=64;c.observer.warmup_windows=4;
    c.observer.attack_windows=1;c.observer.release_windows=1;
    c.observer.minimum_power=100;c.observer.threshold_ratio=6;c.observer.release_ratio=2;
    sri_graph g; sink_state s={0}; s.reject_event_once=true;
    s.expected_stride=c.decimation;s.channel_float=c.channel_float_export;
    if(c.stage_count==2 && c.decimation==16)s.expected_delay=144;
    else if(c.stage_count==2 && c.decimation==32)s.expected_delay=272;
    else if(c.stage_count==3 && c.decimation==64)s.expected_delay=592;
    else s.expected_delay=(c.taps-1u)/2u;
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
static void test_stats_bound(void) {
    sri_graph g={0};g.config=sri_graph_defaults(SRI_PROFILE_HYBRID);
    g.spectral_enabled=true;g.band_measurement_valid=true;
    /* Maximum-width identities and eight simultaneous tracks must still fit
     * one bounded record; truncation cannot masquerade as successful JSON. */
    memset(&g.stats,255,sizeof(g.stats));
    g.features.first_index=UINT64_MAX-2048u;g.features.end_index=UINT64_MAX;
    g.features.generation=UINT32_MAX;g.features.epoch=UINT32_MAX;
    g.features.fft_size=2048;g.features.noise_power=FLT_MAX;
    for(unsigned i=0;i<SRI_OBSERVER_REGIONS;i++)g.features.region_occupancy[i]=0.1234567f;
    for(unsigned i=0;i<SRI_OBSERVER_TRACKS;i++) {
        sri_peak_track *t=&g.features.tracks[i];t->active=true;t->bin=2047u;
        t->consecutive=UINT_MAX;t->age=UINT_MAX;t->power=FLT_MAX;
        t->first_index=UINT64_MAX-4096u;t->last_index=UINT64_MAX;
    }
    g.band_measurement.selected_bins=2048;g.band_measurement.peak_bin=2047;
    g.band_measurement.peak_shifted_bin=2047;g.band_measurement.occupied_first_shifted_bin=1024;
    g.band_measurement.occupied_last_shifted_bin=2047;
    g.band_measurement.band_power=FLT_MAX;g.band_measurement.excess_power=FLT_MAX;
    g.band_measurement.peak_power=FLT_MAX;g.band_measurement.signal_present=true;
    g.band_measurement.bin_width_hz=1.234567e-7f;
    g.band_measurement.peak_hz=-1.234567e-7f;g.band_measurement.centroid_hz=-1.234567e-7f;
    g.band_measurement.rms_spread_hz=1.234567e-7f;
    g.band_measurement.occupied_low_hz=-1.234567e-7f;g.band_measurement.occupied_high_hz=-1.234567e-7f;
    g.band_measurement.occupied_width_hz=1.234567e-7f;
    g.interval.first_index=UINT64_MAX-4096u;g.interval.end_index=UINT64_MAX;
    g.interval.fft_size=2048;g.interval.generation=UINT32_MAX;g.interval.epoch=UINT32_MAX;
    g.interval.rows=UINT64_MAX/2048u;g.interval.maximum_total_bins=2047;g.interval.saturated=true;
    for(unsigned i=0;i<SRI_OBSERVER_REGIONS;i++) {
        g.interval.occupied_bins[i]=g.interval.rows*127u;g.interval.maximum_bins[i]=127;
    }
    char json[SRI_GRAPH_JSON_BYTES];size_t n=sri_graph_stats_json(&g,json,sizeof(json));
    assert(n>0 && n<SRI_WIRE_MAX_PAYLOAD && json[n]=='\0');
    assert(strstr(json,"\"spectral_features\"") && strstr(json,"\"band_measurement\"") && strstr(json,"\"track_columns\""));
    assert(sri_graph_stats_json(&g,json,n)==0);
    printf("PASS graph maximal stats payload %zu/%u bytes\n",n,SRI_GRAPH_JSON_BYTES);
}
typedef struct {unsigned refusals,accepted;char latest[SRI_GRAPH_JSON_BYTES];uint32_t epoch;} interval_sink_state;
static bool interval_sink(void *context,const sri_record_header *h,const void *payload) {
    interval_sink_state *s=context;
    if(h->kind!=SRI_RECORD_STATS)return true;
    if(s->refusals){s->refusals--;return false;}
    assert(h->payload_bytes<sizeof(s->latest));
    memcpy(s->latest,payload,h->payload_bytes);s->latest[h->payload_bytes]=0;
    s->epoch=h->epoch;s->accepted++;return true;
}
static void test_interval_retention(void) {
    sri_graph_config c=sri_graph_defaults(SRI_PROFILE_SPECTRAL_FAST);
    c.fft_size=c.hop_size=64;c.averages=1;c.window=SRI_WINDOW_RECT;c.stats_every_samples=256;
    c.sample_rate_hz=64;c.band_low_hz=-10;c.band_high_hz=10;
    sri_graph g;void *a,*b;size_t hn=sri_graph_hot_bytes(&c),cn=sri_graph_cold_bytes(&c);
    void *hot=allocate(hn,&a),*cold=allocate(cn,&b);interval_sink_state state={0};state.refusals=3;
    assert(sri_graph_init(&g,&c,hot,hn,cold,cn,interval_sink,&state));
    assert(g.band_first_shifted_bin==22 && g.band_bin_count==20);
    sri_sample_meta m={0};m.generation=1;m.epoch=1;m.config_id=g.config.config_id;
    m.sample_rate_hz=c.sample_rate_hz;m.count=256;m.flags=SRI_FLAG_SYNTHETIC;
    sri_iq8 x[256]={{0}};for(unsigned i=0;i<64;i++)x[i].i=85;
    assert(sri_graph_feed(&g,&m,x));
    assert(g.interval.rows==4 && g.interval.occupied_bins[0]==1 && g.interval.maximum_total_bins==1);
    assert(g.features.occupied_fraction==0); /* latest row alone missed the transient */
    memset(x,0,sizeof(x));m.first_index=256;
    assert(sri_graph_feed(&g,&m,x));
    assert(g.interval.rows==8 && g.interval.occupied_bins[0]==1 && state.accepted==0);
    m.first_index=1024;m.epoch=2;m.count=64;m.flags|=SRI_FLAG_GAP_BEFORE;
    assert(sri_graph_feed(&g,&m,x));
    assert(g.stats.spectral_interval_rows_discarded_at_gap==8 && !g.interval.rows);
    assert(g.band_first_shifted_bin==22 && g.band_bin_count==20 && g.band_measurement.selected_bins==20);
    assert(state.accepted==1 && state.epoch==2);
    assert(strstr(state.latest,"\"spectral_rows_discarded_at_gap\":8"));
    assert(strstr(state.latest,"\"rows\":1") && strstr(state.latest,"\"first_index\":\"1024\""));
    assert(sri_graph_finish(&g));free(a);free(b);
    puts("PASS interval: transient retained across refused summaries, explicit loss on unexported epoch boundary");
}
int main(void) {
    for(unsigned p=0;p<SRI_PROFILE_COUNT;p++)test_profile(sri_graph_defaults((sri_profile)p));
    sri_graph_config compressed=sri_graph_defaults(SRI_PROFILE_HYBRID);
    compressed.power_backend=SRI_POWER_THRESHOLDS;test_profile(compressed);
    compressed.power_backend=(sri_power_backend)2;assert(!sri_graph_config_valid(&compressed));
    for(unsigned q=0;q<4;q++)for(unsigned f=0;f<2;f++) {
        sri_graph_config c=sri_graph_defaults(SRI_PROFILE_MULTICHANNEL);
        c.stage_count=0;c.decimation=8;c.taps=129;c.channel_backend=(sri_channel_backend)q;
        c.channel_float_export=f!=0;test_profile(c);
        c.stage_count=3;c.stage_factors[0]=4;c.stage_factors[1]=4;c.stage_factors[2]=4;
        c.decimation=64;c.taps=65;test_profile(c);
    }
    test_boundaries();
    test_stats_bound();
    test_interval_retention();
    puts("PASS graph: eight workloads plus sixteen single/cascade/backend/format combinations, exact channel stride/delay, framed records, partitioning, raw/event identity, retries, gaps and admission");
    return 0;
}
