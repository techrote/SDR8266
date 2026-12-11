#include "sri_graph.h"
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>

#ifndef SRI_SOURCE_COMMIT
#define SRI_SOURCE_COMMIT "unrecorded"
#endif
#ifndef SRI_SOURCE_DIRTY
#define SRI_SOURCE_DIRTY 0
#endif

static const char *const profile_names[SRI_PROFILE_COUNT] = {
    "raw-reference", "spectral-fast", "spectral-hires", "channel",
    "multichannel", "event", "hybrid", "diagnostic"
};
static size_t align16(size_t n) { return (n + 15u) & ~(size_t)15u; }
static bool overlaps(const void *a,size_t an,const void *b,size_t bn) {
    if(!an || !bn) return false;
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return x<y ? y-x<an : x-y<bn;
}
static bool has_spectrum(sri_profile p) {
    return p==SRI_PROFILE_SPECTRAL_FAST || p==SRI_PROFILE_SPECTRAL_HIRES ||
           p==SRI_PROFILE_HYBRID || p==SRI_PROFILE_DIAGNOSTIC;
}
static bool has_events(sri_profile p) {
    return p==SRI_PROFILE_EVENT || p==SRI_PROFILE_HYBRID || p==SRI_PROFILE_DIAGNOSTIC;
}
static bool has_channels(sri_profile p) {
    return p==SRI_PROFILE_CHANNEL || p==SRI_PROFILE_MULTICHANNEL;
}
static unsigned channel_prefix(const sri_graph_config *c) {
    return c->channel_float_export?SRI_CHANNEL_VALID_PREFIX_BYTES:SRI_CHANNEL_PREFIX_BYTES;
}
static const char *channel_backend_name(sri_channel_backend backend) {
    switch(backend) {
        case SRI_CHANNEL_F32: return "float32";
        case SRI_CHANNEL_Q15: return "q15";
        case SRI_CHANNEL_F32_SYMMETRIC: return "float32-symmetric";
        case SRI_CHANNEL_Q15_SYMMETRIC: return "q15-symmetric";
        default: return "invalid";
    }
}
const char *sri_profile_name(sri_profile p) {
    return (unsigned)p<SRI_PROFILE_COUNT ? profile_names[p] : "invalid";
}
bool sri_profile_parse(const char *name, sri_profile *p) {
    if(!name || !p) return false;
    for(unsigned i=0;i<SRI_PROFILE_COUNT;i++) {
        if(strcmp(name,profile_names[i])==0) { *p=(sri_profile)i; return true; }
    }
    return false;
}
sri_graph_config sri_graph_defaults(sri_profile p) {
    sri_graph_config c;
    memset(&c,0,sizeof(c));
    c.profile=p; c.sample_rate_hz=125000; c.fft_size=128;
    c.hop_size=128; c.averages=16; c.window=SRI_WINDOW_HANN;
    c.decimation=8; c.taps=129; c.channel_backend=SRI_CHANNEL_F32;
    if(p==SRI_PROFILE_CHANNEL || p==SRI_PROFILE_MULTICHANNEL) {
        c.stage_count=2; c.stage_factors[0]=4;
        c.stage_factors[1]=p==SRI_PROFILE_CHANNEL?4u:8u;
        c.decimation=4u*c.stage_factors[1]; c.taps=p==SRI_PROFILE_CHANNEL?65u:129u;
    }
    c.channels=p==SRI_PROFILE_MULTICHANNEL ? 3u : 1u;
    c.centers_hz[0]=10000; c.centers_hz[1]=-20000; c.centers_hz[2]=30000;
    c.stats_every_samples=c.sample_rate_hz;
    c.occupied_fraction=0.99f;
    c.observer=sri_observer_defaults();
    c.observer.pre_samples=256; c.observer.post_samples=767;
    c.observer.capture_capacity=2048; c.observer.capture_slots=2;
    if(p==SRI_PROFILE_SPECTRAL_HIRES) {
        c.fft_size=1024; c.hop_size=1024; c.averages=8;
    } else if(p==SRI_PROFILE_HYBRID) {
        c.fft_size=256; c.hop_size=128; c.averages=16;
    } else if(p==SRI_PROFILE_DIAGNOSTIC) {
        c.fft_size=512; c.hop_size=256; c.averages=4;
    }
    return c;
}
static sri_spectrum_config spectral_config(const sri_graph_config *c) {
    sri_spectrum_config x={0};
    x.fft_size=c->fft_size; x.hop_size=c->hop_size; x.averages=c->averages;
    x.window=c->window; x.backend=c->fft_backend; x.backend_context=c->fft_context;
    return x;
}
static sri_channel_config channel_config(const sri_graph_config *c,unsigned ch) {
    sri_channel_config x={0};
    x.sample_rate_hz=c->sample_rate_hz; x.center_hz=c->centers_hz[ch];
    x.decimation=c->decimation; x.taps=c->taps; x.backend=c->channel_backend;
    x.demodulate=c->channel_float_export; x.cutoff=c->channel_cutoff;
    return x;
}
static sri_multistage_config multistage_config(const sri_graph_config *c,unsigned ch) {
    sri_multistage_config x={0};
    x.sample_rate_hz=c->sample_rate_hz; x.center_hz=c->centers_hz[ch];
    x.stages=c->stage_count; x.backend=c->channel_backend; x.demodulate=c->channel_float_export;
    unsigned preceding=1;
    for(unsigned i=0;i<c->stage_count && i<SRI_MULTISTAGE_MAX;i++) {
        x.decimation[i]=c->stage_factors[i];
        x.taps[i]=i+1u==c->stage_count?c->taps:(x.decimation[i]==8u?129u:33u);
        if(i+1u==c->stage_count && c->channel_cutoff)
            x.cutoff[i]=c->channel_cutoff*(float)preceding;
        preceding*=x.decimation[i];
    }
    return x;
}
static uint32_t channel_delay(const sri_graph_config *c) {
    if(!c->stage_count) return (c->taps-1u)/2u;
    sri_multistage_config x=multistage_config(c,0);
    uint32_t delay=0,scale=1;
    for(unsigned i=0;i<x.stages;i++) {
        delay+=scale*(x.taps[i]-1u)/2u; scale*=x.decimation[i];
    }
    return delay;
}
static float band_low(const sri_graph_config *c) {
    return c->band_low_hz==0.0f && c->band_high_hz==0.0f ?
        -0.5f*(float)c->sample_rate_hz:c->band_low_hz;
}
static float band_high(const sri_graph_config *c) {
    return c->band_low_hz==0.0f && c->band_high_hz==0.0f ?
        0.5f*(float)c->sample_rate_hz:c->band_high_hz;
}
bool sri_graph_config_valid(const sri_graph_config *c) {
    if(!c || (unsigned)c->profile>=SRI_PROFILE_COUNT ||
       !c->sample_rate_hz || c->sample_rate_hz>1000000u ||
       !c->stats_every_samples || !sri_observer_config_valid(&c->observer) ||
       (c->power_backend!=SRI_POWER_LOG10 && c->power_backend!=SRI_POWER_THRESHOLDS) ||
       !isfinite(c->occupied_fraction) || c->occupied_fraction<=0.0f ||
       c->occupied_fraction>1.0f || !isfinite(c->band_low_hz) ||
       !isfinite(c->band_high_hz)) return false;
    if(c->observer.capture_capacity>65536u || c->observer.pre_samples>65536u) return false;
    if(has_spectrum(c->profile)) {
        sri_spectrum_config s=spectral_config(c);
        unsigned first,count;
        if(!sri_spectrum_workspace_size(&s) ||
           !sri_band_region_hz(c->fft_size,c->sample_rate_hz,band_low(c),band_high(c),&first,&count)) return false;
    }
    if(has_channels(c->profile)) {
        if(c->channels<1u || c->channels>SRI_GRAPH_CHANNELS ||
           c->stage_count>SRI_MULTISTAGE_MAX || !isfinite(c->channel_cutoff) ||
           c->channel_cutoff<0.0f) return false;
        unsigned factor=1;
        for(unsigned i=0;i<c->stage_count;i++) {
            unsigned d=c->stage_factors[i];
            if(d!=2u && d!=4u && d!=8u) return false;
            factor*=d;
        }
        if(c->stage_count && (factor!=c->decimation || factor>64u)) return false;
        for(unsigned i=0;i<c->channels;i++) {
            if(c->stage_count) {
                sri_multistage_config ch=multistage_config(c,i);
                if(!sri_multistage_workspace_size(&ch)) return false;
            } else {
                sri_channel_config ch=channel_config(c,i);
                if(!sri_channel_workspace_size(&ch)) return false;
            }
        }
    }
    return true;
}
size_t sri_graph_hot_bytes(const sri_graph_config *c) {
    if(!sri_graph_config_valid(c)) return 0;
    size_t n=16; /* distinguish a valid no-DSP profile from invalid config */
    if(has_spectrum(c->profile)) {
        sri_spectrum_config s=spectral_config(c);
        n+=align16(sri_spectrum_workspace_size(&s));
    }
    if(has_channels(c->profile)) {
        n+=align16(c->channels*(c->stage_count?sizeof(sri_multistage):sizeof(sri_channel)));
        n+=align16(c->channels*sizeof(sri_graph_channel_output));
        for(unsigned i=0;i<c->channels;i++) {
            if(c->stage_count) {
                sri_multistage_config x=multistage_config(c,i);
                n+=align16(sri_multistage_workspace_size(&x));
            } else {
                sri_channel_config x=channel_config(c,i);
                n+=align16(sri_channel_workspace_size(&x));
            }
            n+=align16(channel_prefix(c)+SRI_CHANNEL_BATCH*(c->channel_float_export?16u:4u));
        }
    }
    return n;
}
size_t sri_graph_cold_bytes(const sri_graph_config *c) {
    if(!sri_graph_config_valid(c)) return 0;
    if(!has_events(c->profile)) return 16;
    return align16(((size_t)c->observer.pre_samples+
        (size_t)c->observer.capture_capacity*c->observer.capture_slots)*sizeof(sri_iq8));
}
size_t sri_graph_config_json(const sri_graph_config *c,char *out,size_t size) {
    if(!sri_graph_config_valid(c) || !out || !size) return 0;
    int n=snprintf(out,size,
        "{\"schema\":\"sri-config/2\",\"source_commit\":\"%s\",\"source_dirty\":%s,"
        "\"profile\":\"%s\",\"config_id\":%" PRIu32 ",\"acquisition_config_id\":%" PRIu32 ","
        "\"sample_rate_hz\":%" PRIu32 ",\"sample_rate_class\":\"workload_nominal\","
        "\"fft\":%u,\"hop\":%u,\"averages\":%u,\"window\":\"%s\","
        "\"power\":\"code-normalized-coherent-amplitude-squared\",\"power_backend\":\"%s\","
        "\"bin_order\":\"unshifted-complex\",\"spectrum_code_db_min\":-100,"
        "\"spectrum_code_db_max\":4,\"channels\":%u,\"decimation\":%u,\"taps\":%u,"
        "\"stage_count\":%u,\"stage_factors\":[%u,%u,%u],"
        "\"channel_cutoff_input_normalized\":%.9g,\"group_delay_input_samples\":%" PRIu32 ","
        "\"centers_hz\":[%.9g,%.9g,%.9g,%.9g],\"channel_backend\":\"%s\","
        "\"channel_format\":\"%s\",\"channel_iq16_scale\":32768,"
        "\"fft_backend\":\"%s\",\"pre\":%" PRIu32 ",\"post\":%" PRIu32 ","
        "\"capture_capacity\":%" PRIu32 ",\"capture_slots\":%u,"
        "\"trigger_window\":%" PRIu32 ",\"attack\":%" PRIu32 ","
        "\"warmup_windows\":%" PRIu32 ",\"release_windows\":%" PRIu32 ","
        "\"trigger_ratio\":%.9g,\"trigger_floor_code_squared\":%.9g,"
        "\"release_ratio\":%.9g,\"noise_alpha\":%.9g,\"retrigger\":\"%s\","
        "\"spectral_ratio\":%.9g,\"peak_persistence\":%" PRIu32 ","
        "\"holdoff\":%" PRIu32 ",\"stats_every_samples\":%" PRIu32 ","
        "\"band_low_hz\":%.9g,\"band_high_hz\":%.9g,\"occupied_fraction\":%.9g,"
        "\"hot_workspace_bytes\":%zu,\"cold_retention_bytes\":%zu,\"graph_state_bytes\":%zu,"
        "\"physical_execution\":\"NOT_ASSERTED_BY_RECORD\"}",
        SRI_SOURCE_COMMIT,SRI_SOURCE_DIRTY?"true":"false",sri_profile_name(c->profile),c->config_id,c->acquisition_config_id,c->sample_rate_hz,
        c->fft_size,c->hop_size,c->averages,c->window==SRI_WINDOW_HANN?"periodic-hann":"rectangular",
        c->power_backend==SRI_POWER_THRESHOLDS?"threshold":"log10",
        has_channels(c->profile)?c->channels:0u,c->decimation,c->taps,
        c->stage_count,c->stage_factors[0],c->stage_factors[1],c->stage_factors[2],
        (double)c->channel_cutoff,has_channels(c->profile)?channel_delay(c):0u,
        (double)c->centers_hz[0],(double)c->centers_hz[1],
        (double)c->centers_hz[2],(double)c->centers_hz[3],
        channel_backend_name(c->channel_backend),
        c->channel_float_export?"f32-demod-per-output-validity":"iq16",
        c->fft_backend?"esp-dsp-selected":"portable-cached",
        c->observer.pre_samples,c->observer.post_samples,c->observer.capture_capacity,
        (unsigned)c->observer.capture_slots,c->observer.window_samples,c->observer.attack_windows,
        c->observer.warmup_windows,c->observer.release_windows,
        (double)c->observer.threshold_ratio,(double)c->observer.minimum_power,
        (double)c->observer.release_ratio,(double)c->observer.noise_alpha,
        c->observer.retrigger==SRI_RETRIGGER_EXTEND?"extend":"ignore",
        (double)c->observer.spectral_ratio,c->observer.peak_persistence,
        c->observer.holdoff_samples,c->stats_every_samples,
        (double)band_low(c),(double)band_high(c),(double)c->occupied_fraction,
        sri_graph_hot_bytes(c),sri_graph_cold_bytes(c),sizeof(sri_graph));
    return n>0 && (size_t)n<size ? (size_t)n : 0;
}
static uint32_t config_identity(sri_graph_config *c) {
    char text[SRI_GRAPH_JSON_BYTES]; size_t n=sri_graph_config_json(c,text,sizeof(text));
    uint32_t h=2166136261u;
    for(size_t i=0;i<n;i++) h=(h^(uint8_t)text[i])*16777619u;
    return h ? h : 1u;
}
static void put_float(uint8_t *p,float f) {
    uint32_t u; memcpy(&u,&f,sizeof(u)); sri_put_u32(p,u);
}
static bool emit(sri_graph *g,sri_record_header *h,const void *payload) {
    if(h->kind<1u || h->kind>8u) return false;
    unsigned k=h->kind;
    g->stats.offered_records[k]++;
    g->stats.offered_bytes[k]+=SRI_WIRE_HEADER_BYTES+h->payload_bytes;
    bool ok=g->sink(g->sink_context,h,payload);
    if(ok) {
        g->stats.accepted_records[k]++;
        g->stats.accepted_bytes[k]+=SRI_WIRE_HEADER_BYTES+h->payload_bytes;
    } else g->stats.refused_records[k]++;
    return ok;
}
static sri_record_header header(const sri_sample_meta *m,uint8_t kind,
                                uint16_t encoding,uint32_t length,uint32_t count) {
    sri_record_header h={0};
    h.kind=kind; h.encoding=encoding; h.payload_bytes=length; h.sample_count=count;
    h.flags=m->flags; h.generation=m->generation; h.epoch=m->epoch;
    h.config_id=m->config_id; h.first_index=m->first_index;
    h.timestamp_us=m->timestamp_us; h.sample_rate_hz=m->sample_rate_hz; h.stride=1;
    return h;
}
static bool emit_config(sri_graph *g,const sri_sample_meta *meta) {
    size_t n=sri_graph_config_json(&g->config,g->json,sizeof(g->json));
    if(!n) { g->faulted=true; return false; }
    sri_record_header h=header(meta,SRI_RECORD_CONFIG,SRI_ENCODING_JSON_UTF8,(uint32_t)n,0);
    h.flags&=SRI_SOURCE_FLAGS;
    return emit(g,&h,g->json);
}
static void flush_channel(sri_graph_channel_output *o) {
    if(!o->count) return;
    sri_graph *g=o->graph;
    sri_put_u32(o->payload,o->channel);
    sri_put_u32(o->payload+4,channel_delay(&g->config));
    put_float(o->payload+8,g->config.centers_hz[o->channel]);
    put_float(o->payload+12,(float)g->config.sample_rate_hz/(float)g->config.decimation);
    sri_put_u32(o->payload+16,o->first_fm_invalid?1u:0u);
    if(g->config.channel_float_export)sri_put_u64(o->payload+20,o->fm_valid_mask);
    unsigned width=g->config.channel_float_export?16u:4u;
    sri_record_header h=header(&o->origin,SRI_RECORD_CHANNEL,
        g->config.channel_float_export?SRI_ENCODING_CHANNEL_F32_VALID:SRI_ENCODING_CHANNEL_IQ16,
        channel_prefix(&g->config)+o->count*width,o->count);
    h.flags&=SRI_SOURCE_FLAGS; h.first_index=o->first_index; h.stride=g->config.decimation;
    if(!emit(g,&h,o->payload)) g->stats.channel_refused_samples+=o->count;
    o->count=0;o->fm_valid_mask=0;
}
static bool channel_sink(void *context,const sri_channel_result *v) {
    sri_graph_channel_output *o=(sri_graph_channel_output*)context;
    sri_graph *g=o->graph;
    if(!o->count) {
        o->origin=g->current; o->origin.generation=v->generation; o->origin.epoch=v->epoch;
        o->first_index=v->input_index; o->first_fm_invalid=!v->fm_valid;
        /* Timestamp the latest contributing input sample. Replay time remains
         * unknown when the source supplies zero; generated time is nominal. */
        if(o->origin.timestamp_us || (o->origin.flags&SRI_FLAG_SYNTHETIC)) {
            uint64_t delta=v->input_index-g->current.first_index;
            uint64_t elapsed=delta*1000000u/g->config.sample_rate_hz;
            o->origin.timestamp_us=UINT64_MAX-o->origin.timestamp_us<elapsed?
                0:o->origin.timestamp_us+elapsed;
        }
    }
    unsigned width=g->config.channel_float_export?16u:4u;
    uint8_t *p=o->payload+channel_prefix(&g->config)+o->count*width;
    if(g->config.channel_float_export) {
        put_float(p,v->i); put_float(p+4,v->q); put_float(p+8,v->envelope);
        put_float(p+12,v->fm_valid?v->fm_hz:0.0f);
        if(v->fm_valid)o->fm_valid_mask|=UINT64_C(1)<<o->count;
    } else {
        int16_t iq[2]; sri_channel_iq16(v,iq,&g->stats.clipped_components);
        sri_put_u16(p,(uint16_t)iq[0]); sri_put_u16(p+2,(uint16_t)iq[1]);
    }
    o->last_envelope=v->envelope; o->last_fm_hz=v->fm_hz; o->last_fm_valid=v->fm_valid;
    o->count++; g->stats.channel_outputs++;
    if(o->count==SRI_CHANNEL_BATCH) flush_channel(o);
    return true; /* accepted into the bounded batch; export has separate counters */
}
static bool spectrum_sink(void *context,const sri_spectrum_result *r) {
    sri_graph *g=(sri_graph*)context;
    g->stats.spectrum_rows++;
    if(g->observer_enabled)
        (void)sri_observer_spectrum(&g->observer,r->power,r->fft_size,
            r->meta.first_index,r->end_index,r->meta.generation,r->meta.epoch,&g->features);
    sri_spectral_interval *v=&g->interval;
    if(!v->rows) {
        v->first_index=r->meta.first_index;v->generation=r->meta.generation;
        v->epoch=r->meta.epoch;v->fft_size=r->fft_size;
    }
    v->end_index=r->end_index;
    if(v->rows>=UINT64_MAX/r->fft_size) v->saturated=true;
    else {
        unsigned total=0,region_bins=r->fft_size/SRI_OBSERVER_REGIONS;
        for(unsigned i=0;i<SRI_OBSERVER_REGIONS;i++) {
            unsigned occupied=(unsigned)(g->features.region_occupancy[i]*(float)region_bins+0.5f);
            if(occupied>region_bins)occupied=region_bins;
            v->occupied_bins[i]+=occupied;total+=occupied;
            if(occupied>v->maximum_bins[i])v->maximum_bins[i]=(uint16_t)occupied;
        }
        if(total>v->maximum_total_bins)v->maximum_total_bins=(uint16_t)total;
        v->rows++;
    }
    sri_band_config measurement={0};
    measurement.noise_floor_power=g->features.noise_power;
    measurement.occupied_fraction=g->config.occupied_fraction;
    measurement.first_shifted_bin=g->band_first_shifted_bin;
    measurement.bin_count=g->band_bin_count;
    g->band_measurement_valid=sri_band_measure(r->power,r->fft_size,g->config.sample_rate_hz,
        &measurement,&g->band_measurement);
    sri_record_header h=header(&r->meta,SRI_RECORD_SPECTRUM,SRI_ENCODING_DB_U8,r->fft_size,r->fft_size);
    h.flags&=SRI_SOURCE_FLAGS; h.stride=r->hop_size;
    return emit(g,&h,r->codes);
}
static bool event_sink(void *context,const sri_event *e) {
    sri_graph *g=(sri_graph*)context;
    if(g->exporting_event_id!=e->event_id || g->exporting_generation!=e->generation ||
       g->exporting_epoch!=e->epoch) {
        g->exporting_event_id=e->event_id; g->exporting_generation=e->generation;
        g->exporting_epoch=e->epoch; g->exporting_offset=0;
    }
    while(g->exporting_offset<e->count) {
        uint32_t count=e->count-g->exporting_offset;
        if(count>SRI_ACQ_MAX_PAIRS) count=SRI_ACQ_MAX_PAIRS;
        uint8_t *p=g->event_payload;
        sri_put_u64(p,e->event_id); sri_put_u64(p+8,e->trigger_index);
        sri_put_u32(p+16,e->count); sri_put_u32(p+20,g->exporting_offset);
        sri_put_u32(p+24,e->flags);
        memcpy(p+SRI_EVENT_PREFIX_BYTES,e->samples+g->exporting_offset,count*sizeof(sri_iq8));
        sri_sample_meta m={0};
        m.generation=e->generation; m.epoch=e->epoch; m.config_id=e->config_id;
        m.first_index=e->first_index+g->exporting_offset; m.timestamp_us=e->timestamp_us;
        m.sample_rate_hz=e->sample_rate_hz; m.flags=e->source_flags;
        sri_record_header h=header(&m,SRI_RECORD_EVENT,SRI_ENCODING_EVENT_IQ8,
            SRI_EVENT_PREFIX_BYTES+count*2u,count);
        if(!emit(g,&h,p)) { g->stats.partial_event_retries++; return false; }
        g->exporting_offset+=count;
    }
    g->stats.fully_enqueued_events++;
    g->exporting_event_id=0; g->exporting_offset=0;
    return true;
}
bool sri_graph_init(sri_graph *g,const sri_graph_config *c,void *hot,size_t hot_bytes,
                   void *cold,size_t cold_bytes,sri_graph_sink sink,void *context) {
    if(!g || !c || !sink || !hot || !cold || !sri_graph_config_valid(c) ||
       ((uintptr_t)hot&15u) || ((uintptr_t)cold&15u) ||
       hot_bytes<sri_graph_hot_bytes(c) || cold_bytes<sri_graph_cold_bytes(c) ||
       overlaps(hot,hot_bytes,cold,cold_bytes) || overlaps(g,sizeof(*g),hot,hot_bytes) ||
       overlaps(g,sizeof(*g),cold,cold_bytes)) return false;
    sri_graph_config copy=*c; c=&copy;
    memset(g,0,sizeof(*g)); g->config=*c;
    if(!g->config.config_id) g->config.config_id=config_identity(&g->config);
    g->sink=sink; g->sink_context=context;
    g->spectral_enabled=has_spectrum(c->profile);
    g->channel_enabled=has_channels(c->profile);
    g->event_enabled=has_events(c->profile);
    g->observer_enabled=g->event_enabled||g->spectral_enabled;
    uint8_t *p=(uint8_t*)hot;
    if(g->spectral_enabled) {
        sri_spectrum_config s=spectral_config(c);
        size_t bytes=sri_spectrum_workspace_size(&s);
        if(!sri_band_region_hz(c->fft_size,c->sample_rate_hz,band_low(c),band_high(c),
            &g->band_first_shifted_bin,&g->band_bin_count)) return false;
        if(!sri_spectrum_init(&g->spectrum,&s,p,bytes) ||
            !sri_spectrum_set_power_backend(&g->spectrum,c->power_backend)) return false;
        p+=align16(bytes);
    }
    if(g->channel_enabled) {
        size_t state_bytes=c->channels*(c->stage_count?sizeof(sri_multistage):sizeof(sri_channel));
        memset(p,0,state_bytes);
        if(c->stage_count) g->multistage=(sri_multistage*)p;
        else g->channel=(sri_channel*)p;
        p+=align16(state_bytes);
        g->output=(sri_graph_channel_output*)p;
        memset(p,0,c->channels*sizeof(sri_graph_channel_output));
        p+=align16(c->channels*sizeof(sri_graph_channel_output));
        for(unsigned i=0;i<c->channels;i++) {
            size_t bytes;
            if(c->stage_count) {
                sri_multistage_config ch=multistage_config(c,i);
                bytes=sri_multistage_workspace_size(&ch);
                if(!sri_multistage_init(&g->multistage[i],&ch,p,bytes)) return false;
            } else {
                sri_channel_config ch=channel_config(c,i);
                bytes=sri_channel_workspace_size(&ch);
                if(!sri_channel_init(&g->channel[i],&ch,p,bytes)) return false;
            }
            p+=align16(bytes); g->output[i].graph=g; g->output[i].channel=i;
            g->output[i].payload=p;
            p+=align16(channel_prefix(c)+SRI_CHANNEL_BATCH*(c->channel_float_export?16u:4u));
        }
    }
    if(g->observer_enabled) {
        sri_observer_config ob=c->observer;
        if(!g->event_enabled) {
            ob.pre_samples=0; ob.post_samples=0; ob.capture_capacity=1; ob.capture_slots=1;
        }
        sri_iq8 *samples=(sri_iq8*)cold;
        if(!sri_observer_init(&g->observer,&ob,samples,ob.pre_samples,
             samples+ob.pre_samples,(size_t)ob.capture_capacity*ob.capture_slots)) return false;
    }
    g->initialized=true; return true;
}
static bool compatible(const sri_graph *g,const sri_sample_meta *m) {
    if(!m || !m->count || m->count>SRI_ACQ_MAX_PAIRS ||
       !sri_source_flag_valid(m->flags) || !m->generation ||
       m->sample_rate_hz!=g->config.sample_rate_hz ||
       m->config_id!=g->config.config_id || UINT64_MAX-m->first_index<m->count) return false;
    if(!g->started) return true;
    if((g->current.flags&SRI_FLAG_END_EPOCH) && !(m->flags&SRI_FLAG_GAP_BEFORE)) return false;
    if(m->generation!=g->identity.generation) return false; /* explicit stopped-owner reinit */
    bool same=m->epoch==g->identity.epoch &&
        (m->flags&SRI_SOURCE_FLAGS)==(g->identity.flags&SRI_SOURCE_FLAGS);
    return (same && m->first_index==g->next_index) || (m->flags&SRI_FLAG_GAP_BEFORE)!=0;
}
static double channel_last(const sri_graph *g,unsigned channel,bool fm) {
    if(!g->channel_enabled || !g->output || channel>=g->config.channels) return 0.0;
    return fm?(double)g->output[channel].last_fm_hz:(double)g->output[channel].last_envelope;
}
static bool append_json(char *out,size_t size,size_t *used,const char *format,...) {
    if(*used>=size) return false;
    va_list arguments; va_start(arguments,format);
    int n=vsnprintf(out+*used,size-*used,format,arguments);
    va_end(arguments);
    if(n<0 || (size_t)n>=size-*used) return false;
    *used+=(size_t)n; return true;
}
size_t sri_graph_stats_json(const sri_graph *g,char *out,size_t size) {
    if(!g || !out || !size) return 0;
    uint64_t bytes=0,refused=0;
    for(unsigned i=1;i<=8;i++) { bytes+=g->stats.accepted_bytes[i]; refused+=g->stats.refused_records[i]; }
    int n=snprintf(out,size,
        "{\"schema\":\"sri-graph-stats/2\",\"input_samples\":%" PRIu64 ","
        "\"input_blocks\":%" PRIu64 ",\"refused_blocks\":%" PRIu64 ","
        "\"gaps\":%" PRIu64 ",\"records_refused_attempts\":%" PRIu64 ","
        "\"framed_bytes_enqueued\":%" PRIu64 ",\"raw_reference_payload_bytes\":%" PRIu64 ","
        "\"raw_refused_samples\":%" PRIu64 ",\"channel_refused_samples\":%" PRIu64 ","
        "\"spectrum_rows\":%" PRIu64 ",\"channel_outputs\":%" PRIu64 ","
        "\"spectral_rows_discarded_at_gap\":%" PRIu64 ","
        "\"spectrum_windows\":%" PRIu64 ",\"spectrum_pending_average_windows\":%u,"
        "\"spectrum_ring_filled\":%u,\"spectrum_samples_since_window\":%u,"
        "\"incomplete_spectral_tail\":\"withheld_without_padding_not_acquisition_loss\","
        "\"clipped_components\":%" PRIu64 ",\"events_enqueued\":%" PRIu64 ","
        "\"event_retry_attempts\":%" PRIu64 ",\"detected_edges\":%" PRIu64 ","
        "\"missed_events_no_slot\":%" PRIu64 ",\"holdoff_suppressed\":%" PRIu64 ","
        "\"truncated_events\":%" PRIu64 ",\"events_pending\":%u,"
        "\"noise_power\":%.9g,\"occupancy\":%.9g,\"peak_bin\":%u,"
        "\"persistent_peaks\":%u,\"last_envelope\":[%.9g,%.9g,%.9g,%.9g],"
        "\"last_fm_hz\":[%.9g,%.9g,%.9g,%.9g],"
        "\"last_fm_valid\":[%s,%s,%s,%s],"
        "\"stage\":\"graph_enqueue_not_transport_delivery\"",
        g->stats.input_samples,g->stats.input_blocks,g->stats.refused_blocks,
        g->stats.explicit_gaps,refused,bytes,g->stats.input_samples*2u,
        g->stats.raw_refused_samples,g->stats.channel_refused_samples,
        g->stats.spectrum_rows,g->stats.channel_outputs,g->stats.spectral_interval_rows_discarded_at_gap,g->spectrum.windows,
        g->spectrum.average_count,g->spectrum.filled,g->spectrum.since_window,g->stats.clipped_components,
        g->stats.fully_enqueued_events,g->stats.partial_event_retries,
        g->observer.stats.detected_edges,g->observer.stats.missed_no_slot,
        g->observer.stats.suppressed_holdoff,g->observer.stats.truncated_events,
        g->observer_enabled?sri_observer_ready(&g->observer):0u,
        (double)g->features.noise_power,(double)g->features.occupied_fraction,
        g->features.peak_bin,g->features.persistent_peaks,
        channel_last(g,0,false),channel_last(g,1,false),
        channel_last(g,2,false),channel_last(g,3,false),
        channel_last(g,0,true),channel_last(g,1,true),
        channel_last(g,2,true),channel_last(g,3,true),
        g->output && g->config.channels>0 && g->output[0].last_fm_valid?"true":"false",
        g->output && g->config.channels>1 && g->output[1].last_fm_valid?"true":"false",
        g->output && g->config.channels>2 && g->output[2].last_fm_valid?"true":"false",
        g->output && g->config.channels>3 && g->output[3].last_fm_valid?"true":"false");
    if(n<=0 || (size_t)n>=size) return 0;
    size_t used=(size_t)n;
    if(g->spectral_enabled && g->features.fft_size) {
        const sri_spectral_features *f=&g->features;
        if(!append_json(out,size,&used,",\"spectral_features\":{"
            "\"first_index\":\"%" PRIu64 "\",\"end_index\":\"%" PRIu64 "\","
            "\"generation\":%" PRIu32 ",\"epoch\":%" PRIu32 ","
            "\"fft_size\":%u,\"sample_rate_hz\":%" PRIu32 ","
            "\"region_bin_order\":\"fft-shifted\",\"region_occupancy\":[",
            f->first_index,f->end_index,f->generation,f->epoch,f->fft_size,
            g->config.sample_rate_hz)) return 0;
        /* Observer regions are unshifted; wire/UI regions run -Fs/2 .. +Fs/2. */
        for(unsigned i=0;i<SRI_OBSERVER_REGIONS;i++)
            if(!append_json(out,size,&used,"%s%.6g",i?",":"",
                (double)f->region_occupancy[(i+SRI_OBSERVER_REGIONS/2u)%SRI_OBSERVER_REGIONS])) return 0;
        if(!append_json(out,size,&used,"],\"track_columns\":[\"bin\",\"consecutive\",\"age\","
            "\"power\",\"first_index\",\"last_index\",\"active\"],\"tracks\":[")) return 0;
        unsigned tracks=0;
        for(unsigned i=0;i<SRI_OBSERVER_TRACKS;i++) {
            const sri_peak_track *t=&f->tracks[i]; if(!t->active) continue;
            if(!append_json(out,size,&used,"%s[%u,%u,%u,%.6g,\"%" PRIu64 "\",\"%" PRIu64 "\",true]",
                tracks++?",":"",t->bin,t->consecutive,t->age,(double)t->power,
                t->first_index,t->last_index)) return 0;
        }
        if(!append_json(out,size,&used,"]}")) return 0;
        if(g->band_measurement_valid) {
            const sri_band_measurement *b=&g->band_measurement;
            if(!append_json(out,size,&used,",\"band_measurement\":{"
                "\"first_index\":\"%" PRIu64 "\",\"end_index\":\"%" PRIu64 "\","
                "\"band_low_hz\":%.6g,\"band_high_hz\":%.6g,\"occupied_fraction\":%.6g,"
                "\"selected_bins\":%u,\"peak_bin\":%u,\"peak_shifted_bin\":%u,"
                "\"occupied_first_shifted_bin\":%u,\"occupied_last_shifted_bin\":%u,"
                "\"bin_width_hz\":%.6g,\"band_power\":%.6g,\"excess_power\":%.6g,"
                "\"peak_power\":%.6g,\"peak_hz\":%.6g,\"centroid_hz\":%.6g,"
                "\"rms_spread_hz\":%.6g,\"occupied_low_hz\":%.6g,"
                "\"occupied_high_hz\":%.6g,\"occupied_width_hz\":%.6g,"
                "\"signal_present\":%s,\"spans_nyquist_seam\":%s}",
                f->first_index,f->end_index,(double)band_low(&g->config),
                (double)band_high(&g->config),(double)g->config.occupied_fraction,
                b->selected_bins,b->peak_bin,b->peak_shifted_bin,
                b->occupied_first_shifted_bin,b->occupied_last_shifted_bin,
                (double)b->bin_width_hz,(double)b->band_power,(double)b->excess_power,
                (double)b->peak_power,(double)b->peak_hz,(double)b->centroid_hz,
                (double)b->rms_spread_hz,(double)b->occupied_low_hz,
                (double)b->occupied_high_hz,(double)b->occupied_width_hz,
                b->signal_present?"true":"false",b->spans_nyquist_seam?"true":"false")) return 0;
        }
    }
    if(g->interval.rows) {
        const sri_spectral_interval *v=&g->interval;
        unsigned region_bins=v->fft_size/SRI_OBSERVER_REGIONS;
        uint64_t total=0;for(unsigned i=0;i<SRI_OBSERVER_REGIONS;i++)total+=v->occupied_bins[i];
        double denominator=(double)v->rows*region_bins;
        if(!region_bins || !append_json(out,size,&used,",\"spectral_interval\":{"
            "\"first_index\":\"%" PRIu64 "\",\"end_index\":\"%" PRIu64 "\","
            "\"generation\":%" PRIu32 ",\"epoch\":%" PRIu32 ",\"fft_size\":%u,"
            "\"rows\":%" PRIu64 ",\"region_bin_order\":\"fft-shifted\",\"mean_region_occupancy\":[",
            v->first_index,v->end_index,v->generation,v->epoch,v->fft_size,v->rows)) return 0;
        for(unsigned i=0;i<SRI_OBSERVER_REGIONS;i++)
            if(!append_json(out,size,&used,"%s%.6g",i?",":"",
                (double)v->occupied_bins[(i+SRI_OBSERVER_REGIONS/2u)%SRI_OBSERVER_REGIONS]/denominator)) return 0;
        if(!append_json(out,size,&used,"],\"max_region_occupancy\":[")) return 0;
        for(unsigned i=0;i<SRI_OBSERVER_REGIONS;i++)
            if(!append_json(out,size,&used,"%s%.6g",i?",":"",
                (double)v->maximum_bins[(i+SRI_OBSERVER_REGIONS/2u)%SRI_OBSERVER_REGIONS]/region_bins)) return 0;
        if(!append_json(out,size,&used,"],\"mean_occupied_fraction\":%.6g,"
            "\"maximum_occupied_fraction\":%.6g,\"saturated\":%s}",
            (double)total/((double)v->rows*v->fft_size),
            (double)v->maximum_total_bins/v->fft_size,v->saturated?"true":"false")) return 0;
    }
    if(!append_json(out,size,&used,"}")) return 0;
    return used;
}
static bool emit_stats(sri_graph *g,bool final) {
    size_t n=sri_graph_stats_json(g,g->json,sizeof(g->json));
    if(!n) {g->faulted=true;return false;}
    sri_sample_meta m=g->current; m.first_index=g->next_index;
    m.flags=(m.flags&SRI_SOURCE_FLAGS)|(final?SRI_FLAG_END_EPOCH:0u);
    sri_record_header h=header(&m,SRI_RECORD_STATS,SRI_ENCODING_JSON_UTF8,(uint32_t)n,0);
    bool accepted=emit(g,&h,g->json);
    if(accepted)memset(&g->interval,0,sizeof(g->interval));
    return accepted;
}
bool sri_graph_feed(sri_graph *g,const sri_sample_meta *m,const sri_iq8 *samples) {
    if(!g || !g->initialized || !samples || g->faulted || g->finish_started) return false;
    if(!compatible(g,m)) {g->stats.refused_blocks++;return false;}
    if(!g->started) {
        g->identity=*m; g->current=*m; g->started=true;
        g->next_stats=UINT64_MAX-m->first_index<g->config.stats_every_samples?
            UINT64_MAX:m->first_index+g->config.stats_every_samples;
    }
    if(!g->config_enqueued) g->config_enqueued=emit_config(g,m);
    if(m->flags&SRI_FLAG_GAP_BEFORE) {
        if(g->interval.rows && !emit_stats(g,false))
            g->stats.spectral_interval_rows_discarded_at_gap+=g->interval.rows;
        memset(&g->interval,0,sizeof(g->interval));
        g->stats.explicit_gaps++;
        if(g->spectral_enabled) {
            sri_spectrum_reset(&g->spectrum);
            memset(&g->features,0,sizeof(g->features));
            g->band_measurement_valid=false;
        }
        if(g->channel_enabled) for(unsigned i=0;i<g->config.channels;i++) {
            flush_channel(&g->output[i]);
            if(g->config.stage_count) sri_multistage_reset(&g->multistage[i]);
            else sri_channel_reset(&g->channel[i]);
            g->output[i].last_envelope=0.0f;g->output[i].last_fm_hz=0.0f;
            g->output[i].last_fm_valid=false;
        }
        int n=snprintf(g->json,sizeof(g->json),
            "{\"previous_next_index\":%" PRIu64 ",\"next_index\":%" PRIu64 ","
            "\"epoch\":%" PRIu32 "}",g->next_index,m->first_index,m->epoch);
        sri_record_header h=header(m,SRI_RECORD_GAP,SRI_ENCODING_JSON_UTF8,(uint32_t)n,0);
        (void)emit(g,&h,g->json);
    }
    g->current=*m; g->identity=*m;
    if(g->event_enabled && !sri_observer_feed(&g->observer,m,samples,event_sink,g)) {
        g->faulted=true; return false;
    }
    if(g->spectral_enabled &&
       sri_spectrum_feed(&g->spectrum,m,samples,spectrum_sink,g)!=SRI_DSP_OK) {
        g->stats.backend_failures++; g->faulted=true; return false;
    }
    if(g->channel_enabled) for(unsigned i=0;i<g->config.channels;i++) {
        sri_dsp_status status=g->config.stage_count?
            sri_multistage_feed(&g->multistage[i],m,samples,channel_sink,&g->output[i]):
            sri_channel_feed(&g->channel[i],m,samples,channel_sink,&g->output[i]);
        if(status!=SRI_DSP_OK) {
            g->stats.backend_failures++; g->faulted=true; return false;
        }
    }
    if(g->config.profile==SRI_PROFILE_RAW) {
        sri_record_header h=header(m,SRI_RECORD_RAW,SRI_ENCODING_IQ8,(uint32_t)m->count*2u,m->count);
        if(!emit(g,&h,samples)) g->stats.raw_refused_samples+=m->count;
    }
    g->stats.input_samples+=m->count; g->stats.input_blocks++;
    g->next_index=m->first_index+m->count;
    if(g->next_index>=g->next_stats) {
        (void)emit_stats(g,false);
        g->next_stats=UINT64_MAX-g->next_index<g->config.stats_every_samples ?
            UINT64_MAX:g->next_index+g->config.stats_every_samples;
    }
    return !g->faulted;
}
bool sri_graph_finish(sri_graph *g) {
    if(!g || !g->initialized || g->faulted) return false;
    if(g->finished) return true;
    if(!g->started) {g->finished=true;return true;}
    if(!g->finish_started) {
        g->finish_started=true;
        if(g->channel_enabled) for(unsigned i=0;i<g->config.channels;i++) flush_channel(&g->output[i]);
        if(g->event_enabled) sri_observer_finish(&g->observer,event_sink,g);
    } else if(g->event_enabled) (void)sri_observer_drain(&g->observer,event_sink,g);
    if(g->event_enabled && sri_observer_ready(&g->observer)) return false;
    if(!g->config_enqueued) g->config_enqueued=emit_config(g,&g->current);
    if(!g->config_enqueued) return false;
    if(!g->final_stats_enqueued) g->final_stats_enqueued=emit_stats(g,true);
    g->finished=g->final_stats_enqueued;
    return g->finished;
}
