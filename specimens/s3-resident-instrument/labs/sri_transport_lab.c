/* Logical-time transport experiment using the actual production graph and
 * bounded exporter. Processing has ZERO modeled duration: this is explicitly
 * not S3 throughput, schedulability, PSRAM timing or hardware USB evidence. */
#include "../common/sri_graph.h"
#include "../common/sri_wire.h"
#ifdef NDEBUG
#undef NDEBUG /* This executable's data/CRC/conservation checks are mandatory. */
#endif
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LINK_BPS 252000u
#define SUMMARY_BYTES 8192u
#define EVENT_BYTES 8192u
typedef struct {
    uint64_t now_us, accepted_bytes, accepted_records, sequence_gaps;
    uint32_t sample_rate, sequence[SRI_LANE_COUNT];
    uint64_t kind_records[9], event_id, event_deliveries, event_latency_us[1024];
    uint32_t event_next, event_total;
    uint8_t frame[SRI_WIRE_HEADER_BYTES+SRI_WIRE_MAX_PAYLOAD];
    size_t fill,wanted;
    bool event_contiguous;
} host_decoder;
typedef struct {
    sri_graph graph;sri_export export_queue;host_decoder host;
    uint64_t now_us, fractional_tokens, background_raw_refused_samples;
    bool stalls, background_raw;
} experiment;

static sri_iq8 sample_at(uint64_t index,uint32_t rate) {
    static const int8_t cosine[16]={127,117,90,49,0,-49,-90,-117,-127,-117,-90,-49,0,49,90,117};
    uint32_t phase=(uint32_t)(index%rate);
    int amplitude=phase>=rate/4u&&phase<rate/4u+rate/50u?100:6;
    unsigned n=(unsigned)(index&15u);
    return (sri_iq8){(int8_t)(cosine[n]*amplitude/127),(int8_t)(cosine[(n+12u)&15u]*amplitude/127)};
}
static void decode_record(host_decoder *d) {
    sri_record_header h;const uint8_t *p=NULL;
    assert(sri_wire_decode(d->frame,d->fill,&h,&p));
    assert(h.generation==1&&(h.flags&SRI_SOURCE_FLAGS)==SRI_FLAG_SYNTHETIC);
    sri_lane lane=sri_record_lane(h.kind);
    uint32_t missing=h.sequence-d->sequence[lane];assert(missing<0x80000000u);
    d->sequence_gaps+=missing;d->sequence[lane]=h.sequence+1u;
    d->accepted_records++;d->kind_records[h.kind]++;
    if(h.kind==SRI_RECORD_RAW||h.kind==SRI_RECORD_EVENT) {
        unsigned prefix=h.kind==SRI_RECORD_EVENT?SRI_EVENT_PREFIX_BYTES:0u;
        for(uint32_t i=0;i<h.sample_count;i++) {
            sri_iq8 expected=sample_at(h.first_index+i,d->sample_rate);
            assert(!memcmp(p+prefix+i*2u,&expected,2));
        }
    }
    if(h.kind==SRI_RECORD_EVENT) {
        uint64_t id=sri_get_u64(p),trigger=sri_get_u64(p+8);
        uint32_t total=sri_get_u32(p+16),offset=sri_get_u32(p+20);
        if(id!=d->event_id) {
            d->event_id=id;d->event_next=0;d->event_total=total;d->event_contiguous=offset==0;
        }
        if(offset!=d->event_next||total!=d->event_total)d->event_contiguous=false;
        d->event_next=offset+h.sample_count;
        if(d->event_next==total&&d->event_contiguous) {
            uint64_t at=trigger*1000000u/d->sample_rate;
            assert(d->now_us>=at&&d->event_deliveries<1024);
            d->event_latency_us[d->event_deliveries++]=d->now_us-at;
        }
    }
}
static size_t write_fragment(void *context,const uint8_t *bytes,size_t count) {
    host_decoder *d=context;
    if(count>64)count=64; /* finite USB packet-sized callback; not USB emulation */
    size_t at=0;
    while(at<count) {
        size_t n=d->wanted-d->fill;if(n>count-at)n=count-at;
        memcpy(d->frame+d->fill,bytes+at,n);d->fill+=n;at+=n;
        if(d->fill==d->wanted) {
            if(d->wanted==SRI_WIRE_HEADER_BYTES) {
                sri_record_header h;assert(sri_wire_header_decode(d->frame,d->fill,&h));
                d->wanted=SRI_WIRE_HEADER_BYTES+h.payload_bytes;
            } else {
                decode_record(d);d->fill=0;d->wanted=SRI_WIRE_HEADER_BYTES;
            }
        }
    }
    d->accepted_bytes+=count;return count;
}
static bool emit(void *context,const sri_record_header *h,const void *p) {
    experiment *e=context;
    return sri_export_emit(&e->export_queue,h,p)==SRI_EXPORT_OK;
}
static uint64_t overlap(uint64_t a,uint64_t b,uint64_t start,uint64_t end) {
    if(a<start)a=start;
    if(b>end)b=end;
    return b>a?b-a:0;
}
static void service(experiment *e,uint64_t target) {
    uint64_t available=target-e->now_us;
    if(e->stalls) {
        /* One short early stall and a longer later interruption. Exact intervals
         * are independent of profile, capacity and block partition. */
        available-=overlap(e->now_us,target,2000000,2250000);
        available-=overlap(e->now_us,target,15000000,16000000);
    }
    uint64_t tokens=available*LINK_BPS+e->fractional_tokens;
    size_t budget=(size_t)(tokens/1000000u);e->fractional_tokens=tokens%1000000u;
    e->now_us=target;e->host.now_us=target;
    (void)sri_export_pump(&e->export_queue,budget,write_fragment,&e->host);
    /* Unused service is discarded. Idle time cannot accumulate an unlimited
     * future burst allowance. Fractional byte precision alone is retained. */
}
static int compare_u64(const void *a,const void *b) {
    uint64_t x=*(const uint64_t *)a,y=*(const uint64_t *)b;return x>y?1:x<y?-1:0;
}
static uint64_t quantile(host_decoder *h,unsigned permille) {
    if(!h->event_deliveries)return 0;
    size_t rank=(size_t)((h->event_deliveries*permille+999u)/1000u);
    return h->event_latency_us[rank?rank-1u:0u];
}
static void histogram(const uint64_t *values,unsigned n) {
    putchar('[');for(unsigned i=0;i<n;i++)printf("%s%" PRIu64,i?",":"",values[i]);putchar(']');
}
static void run(sri_profile profile,uint32_t rate,unsigned seconds,uint32_t raw_capacity,
                unsigned block,bool stalls,bool stress) {
    experiment *e=calloc(1,sizeof(*e));assert(e);
    sri_graph_config config=sri_graph_defaults(profile);
    config.sample_rate_hz=rate;config.stats_every_samples=rate;
    config.centers_hz[0]=(float)rate/16.0f;config.centers_hz[1]=-(float)rate/8.0f;
    config.centers_hz[2]=3.0f*(float)rate/16.0f;
    size_t hot_bytes=sri_graph_hot_bytes(&config),cold_bytes=sri_graph_cold_bytes(&config);
    void *hot_base=malloc(hot_bytes+16),*cold_base=malloc(cold_bytes+16);
    void *hot=(void *)(((uintptr_t)hot_base+15u)&~(uintptr_t)15u);
    void *cold=(void *)(((uintptr_t)cold_base+15u)&~(uintptr_t)15u);
    uint8_t *event=malloc(EVENT_BYTES),*summary=malloc(SUMMARY_BYTES),*raw=malloc(raw_capacity);
    assert(hot_base&&cold_base&&event&&summary&&raw);
    assert(sri_export_init(&e->export_queue,1,event,EVENT_BYTES,summary,SUMMARY_BYTES,raw,raw_capacity));
    assert(sri_graph_init(&e->graph,&config,hot,hot_bytes,cold,cold_bytes,emit,e));
    e->stalls=stalls;e->background_raw=stress;e->host.wanted=SRI_WIRE_HEADER_BYTES;e->host.sample_rate=rate;
    uint64_t total=(uint64_t)rate*seconds;
    for(uint64_t first=0;first<total;) {
        uint16_t count=(uint16_t)(total-first<block?total-first:block);
        sri_iq8 iq[SRI_ACQ_MAX_PAIRS];
        for(unsigned i=0;i<count;i++)iq[i]=sample_at(first+i,rate);
        sri_sample_meta meta={.first_index=first,.timestamp_us=first*1000000u/rate,
            .generation=1,.epoch=1,.config_id=e->graph.config.config_id,
            .sample_rate_hz=rate,.count=count,.flags=SRI_FLAG_SYNTHETIC};
        if(first+count==total)meta.flags|=SRI_FLAG_END_EPOCH;
        assert(sri_graph_feed(&e->graph,&meta,iq));
        if(stress) {
            sri_record_header h={.kind=SRI_RECORD_RAW,.flags=meta.flags,.encoding=SRI_ENCODING_IQ8,
                .payload_bytes=(uint32_t)count*2u,.generation=1,.epoch=1,.config_id=meta.config_id,
                .first_index=first,.timestamp_us=meta.timestamp_us,.sample_rate_hz=rate,.stride=1,.sample_count=count};
            if(sri_export_emit(&e->export_queue,&h,iq)!=SRI_EXPORT_OK)e->background_raw_refused_samples+=count;
        }
        first+=count;service(e,first*1000000u/rate);
    }
    uint64_t delivered_during=e->host.accepted_bytes,source_end=e->now_us;
    bool finished=false;
    while(e->now_us-source_end<2000000) {
        finished=sri_graph_finish(&e->graph);
        if(finished&&sri_export_empty(&e->export_queue))break;
        service(e,e->now_us+1000);
    }
    assert(finished&&sri_export_empty(&e->export_queue)&&!e->host.fill);
    assert(sri_export_accounting_valid(&e->export_queue)&&e->graph.stats.input_samples==total);
    qsort(e->host.event_latency_us,(size_t)e->host.event_deliveries,sizeof(uint64_t),compare_u64);
    uint64_t offered=0,refused=0,accepted=0;
    for(unsigned lane=0;lane<SRI_LANE_COUNT;lane++) {
        offered+=e->export_queue.lanes[lane].producer.offered_bytes;
        refused+=e->export_queue.lanes[lane].producer.refused_records;
        accepted+=e->export_queue.lanes[lane].consumer.accepted_records;
    }
    assert(accepted==e->host.accepted_records);
    printf("{\"profile\":\"%s\",\"sample_rate_hz\":%u,\"seconds\":%u,\"block_pairs\":%u,"
        "\"raw_lane_bytes\":%u,\"event_lane_bytes\":%u,\"summary_lane_bytes\":%u,\"stalls\":%s,"
        "\"link_framed_bytes_per_second\":%u,\"input_samples\":%" PRIu64 ",\"raw_reference_payload_bytes\":%" PRIu64 ","
        "\"offered_framed_bytes_including_retries\":%" PRIu64 ",\"delivered_framed_bytes\":%" PRIu64 ","
        "\"delivered_during_source_bytes\":%" PRIu64 ",\"refused_record_attempts\":%" PRIu64 ","
        "\"raw_refused_samples\":%" PRIu64 ",\"channel_refused_samples\":%" PRIu64 ","
        "\"background_raw_refused_samples\":%" PRIu64 ",\"detected_edges\":%" PRIu64 ","
        "\"event_deliveries\":%" PRIu64 ",\"missed_events_no_slot\":%" PRIu64 ","
        "\"logical_event_latency_p50_us\":%" PRIu64 ",\"logical_event_latency_p95_us\":%" PRIu64 ","
        "\"logical_event_latency_p99_us\":%" PRIu64 ","
        "\"logical_event_latency_max_us\":%" PRIu64 ",\"host_observed_sequence_gaps\":%" PRIu64 ","
        "\"finish_drain_us\":%" PRIu64 ",\"DSP_workspace_bytes\":%zu,\"cold_history_bytes\":%zu,"
        "\"configured_lane_bytes\":%u,\"fft_size\":%u,\"fft_hop\":%u,\"fft_averages\":%u,"
        "\"channel_count\":%u,\"decimation\":%u,\"trigger_pre_pairs\":%u,\"trigger_post_pairs\":%u,"
        "\"processing_config_id\":%u,\"complete_drain\":true,\"accounting_valid\":true,\"lanes\":[",
        stress?"hybrid-with-background-raw":sri_profile_name(profile),rate,seconds,block,raw_capacity,
        EVENT_BYTES,SUMMARY_BYTES,stalls?"true":"false",LINK_BPS,total,total*2u,offered,e->host.accepted_bytes,
        delivered_during,refused,e->graph.stats.raw_refused_samples,e->graph.stats.channel_refused_samples,
        e->background_raw_refused_samples,e->graph.observer.stats.detected_edges,e->host.event_deliveries,
        e->graph.observer.stats.missed_no_slot,quantile(&e->host,500),quantile(&e->host,950),quantile(&e->host,990),quantile(&e->host,1000),
        e->host.sequence_gaps,e->now_us-source_end,hot_bytes,cold_bytes,raw_capacity+EVENT_BYTES+SUMMARY_BYTES,
        e->graph.spectral_enabled?config.fft_size:0u,e->graph.spectral_enabled?config.hop_size:0u,
        e->graph.spectral_enabled?config.averages:0u,e->graph.channel_enabled?config.channels:0u,
        e->graph.channel_enabled?config.decimation:0u,e->graph.event_enabled?config.observer.pre_samples:0u,
        e->graph.event_enabled?config.observer.post_samples:0u,e->graph.config.config_id);
    for(unsigned i=0;i<SRI_LANE_COUNT;i++) {
        const sri_export_producer_stats *p=&e->export_queue.lanes[i].producer;
        printf("%s{\"lane\":%u,\"offered_records\":%" PRIu64 ",\"enqueued_records\":%" PRIu64
            ",\"refused_records\":%" PRIu64 ",\"high_water_bytes\":%u,\"occupancy_histogram\":",
            i?",":"",i,p->offered_records,p->enqueued_records,p->refused_records,p->high_water_bytes);
        histogram(p->occupancy_histogram,32);putchar('}');
    }
    printf("]}\n");fflush(stdout);
    free(raw);free(summary);free(event);free(cold_base);free(hot_base);free(e);
}
int main(int argc,char **argv) {
    unsigned seconds=30;
    if(argc==2){char *end=NULL;unsigned long value=strtoul(argv[1],&end,10);assert(end&&!*end&&value>=1&&value<=120);seconds=(unsigned)value;}
    else assert(argc==1);
    uint32_t rates[]={32000,64000,125000,250000,500000};
    sri_profile profiles[]={SRI_PROFILE_RAW,SRI_PROFILE_SPECTRAL_FAST,SRI_PROFILE_SPECTRAL_HIRES,
        SRI_PROFILE_CHANNEL,SRI_PROFILE_MULTICHANNEL,SRI_PROFILE_EVENT,SRI_PROFILE_HYBRID};
    for(unsigned r=0;r<5;r++)for(unsigned p=0;p<7;p++)run(profiles[p],rates[r],seconds,32768,256,false,false);
    for(unsigned capacity=16384;capacity<=32768;capacity*=2)for(unsigned stalls=0;stalls<2;stalls++) {
        for(unsigned block=256;block<=512;block*=2)run(SRI_PROFILE_RAW,125000,seconds,capacity,block,stalls!=0,false);
        run(SRI_PROFILE_HYBRID,125000,seconds,capacity,256,stalls!=0,true);
    }
    return 0;
}
