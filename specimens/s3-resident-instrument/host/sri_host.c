#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include "sri_graph.h"
#include "sri_signal.h"
#include <errno.h>
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif
#ifndef SRI_SOURCE_COMMIT
#define SRI_SOURCE_COMMIT "unrecorded"
#endif

typedef struct {
    sri_export transport;
    FILE *file;
    bool write_failed;
    uint64_t bytes_written;
} host_sink;

static double now_us(void) {
#ifdef _WIN32
    LARGE_INTEGER q,f;QueryPerformanceCounter(&q);QueryPerformanceFrequency(&f);
    return 1000000.0*(double)q.QuadPart/(double)f.QuadPart;
#else
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return 1000000.0*(double)t.tv_sec+(double)t.tv_nsec/1000.0;
#endif
}
static int fail(const char *s){fprintf(stderr,"sri_host: %s\n",s);return 2;}
static void *allocate(size_t n,void **base){
    *base=calloc(1,n+15u);
    return *base?(void*)(((uintptr_t)*base+15u)&~(uintptr_t)15u):NULL;
}
static bool sink_record(void *v,const sri_record_header *h,const void *p){
    host_sink *s=v;
    return sri_export_emit(&s->transport,h,p)==SRI_EXPORT_OK;
}
static size_t write_record(void *v,const uint8_t *p,size_t n){
    host_sink *s=v;if(s->write_failed)return 0;
    size_t done=fwrite(p,1,n,s->file);s->bytes_written+=done;
    if(done<n)s->write_failed=true;
    return done;
}
static uint64_t number(const char *p,uint64_t maximum,bool *ok){
    char *end=NULL;errno=0;
    unsigned long long n=strtoull(p,&end,10);
    if(errno||!p[0]||p[0]=='-'||!end||*end||n>maximum){*ok=false;return 0;}
    return (uint64_t)n;
}
static float real(const char *p,bool *ok){
    char *end=NULL;errno=0;float n=strtof(p,&end);
    if(errno||!p[0]||!end||*end||!isfinite(n)){*ok=false;return 0;}
    return n;
}
static bool stages(const char *text,sri_graph_config *c) {
    unsigned factors[SRI_MULTISTAGE_MAX]={0},n=0,total=1;
    const char *p=text;
    while(*p) {
        if(n==SRI_MULTISTAGE_MAX || (*p!='2' && *p!='4' && *p!='8')) return false;
        unsigned d=(unsigned)(*p-'0'); factors[n++]=d; total*=d; p++;
        if(*p==',') {p++;if(!*p)return false;}
        else if(*p) return false;
    }
    if(!n || total>64u)return false;
    c->stage_count=n;c->decimation=total;
    memcpy(c->stage_factors,factors,sizeof(factors));return true;
}
static int compare_double(const void *a,const void *b){
    double x=*(const double*)a,y=*(const double*)b;return (x>y)-(x<y);
}
static double quantile(double *v,size_t n,double p){
    if(!n)return 0;
    size_t k=(size_t)ceil(p*(double)n);if(k==0)k=1;if(k>n)k=n;
    return v[k-1];
}
static void usage(void){
    puts("sri_host --profile raw-reference|spectral-fast|spectral-hires|channel|multichannel|event|hybrid|diagnostic");
    puts("  --output recording.sri [--report report.json] [--input authorized.iq8] [--generated-input]");
    puts("  --rate 125000 --samples 125000 --block 256 --signal event --seed 8266");
    puts("  --fft 128 --hop 128 --average 16 --factor 8 --taps 129 --center-hz 10000");
    puts("  --channel-format iq16|f32 --channel-backend float|q15 --stages 4,4 --channel-cutoff 0");
    puts("  --factor selects single FIR; --stages selects a cascade (last selector wins); --taps is final-stage taps.");
    puts("  --first-index 0 --epoch 1 --generation 1 --source-config-id 0 (preserved replay identity)");
    puts("  --pre 256 --post 767 --capture-capacity 2048 --capture-slots 2");
    puts("  --trigger-ratio 6 --trigger-floor 100 --trigger-window 64 --attack 1 --holdoff 2048");
    puts("  --warmup-windows 8 --release-windows 2 --release-ratio 2 --noise-alpha 0.05");
    puts("  --retrigger ignore|extend --spectral-ratio 6 --peak-persistence 3");
    puts("  --export-budget 65536 --stall-every 0 --stall-blocks 0 --memory sram|hybrid|psram");
    puts("  --gap-at 0 --gap-size 0 (explicit generated workload discontinuity)");
}
int main(int argc,char **argv){
    sri_profile profile=SRI_PROFILE_HYBRID;
    for(int i=1;i<argc;i++){
        if(strcmp(argv[i],"--help")==0){usage();return 0;}
        if(strcmp(argv[i],"--profile")==0){
            if(++i==argc||!sri_profile_parse(argv[i],&profile))return fail("invalid profile");
        }
    }
    sri_graph_config cfg=sri_graph_defaults(profile);
    const char *input=NULL,*output=NULL,*report=NULL,*memory="sram";
    sri_signal_kind signal=SRI_SIGNAL_EVENT;
    uint64_t total=125000,gap_at=0,gap_size=0,first_index=0;
    uint32_t first_epoch=1,generation=1;
    uint32_t seed=8266,block=256,budget=65536,stall_every=0,stall_blocks=0;
    bool ok=true,generated_input=false,samples_explicit=false,hop_explicit=false;
    unsigned centers=0;
    for(int i=1;i<argc;i++){
        const char *key=argv[i];
        if(strcmp(key,"--generated-input")==0){generated_input=true;continue;}
        if(i+1==argc)return fail("missing option value");
        const char *v=argv[++i];
        if(strcmp(key,"--profile")==0)continue;
        else if(strcmp(key,"--input")==0)input=v;
        else if(strcmp(key,"--output")==0)output=v;
        else if(strcmp(key,"--report")==0)report=v;
        else if(strcmp(key,"--memory")==0)memory=v;
        else if(strcmp(key,"--samples")==0){total=number(v,4000000,&ok);samples_explicit=true;}
        else if(strcmp(key,"--rate")==0)cfg.sample_rate_hz=(uint32_t)number(v,1000000,&ok);
        else if(strcmp(key,"--seed")==0)seed=(uint32_t)number(v,UINT32_MAX,&ok);
        else if(strcmp(key,"--block")==0)block=(uint32_t)number(v,512,&ok);
        else if(strcmp(key,"--fft")==0)cfg.fft_size=(unsigned)number(v,2048,&ok);
        else if(strcmp(key,"--hop")==0){cfg.hop_size=(unsigned)number(v,2048,&ok);hop_explicit=true;}
        else if(strcmp(key,"--average")==0)cfg.averages=(unsigned)number(v,65536,&ok);
        else if(strcmp(key,"--factor")==0){cfg.decimation=(unsigned)number(v,64,&ok);cfg.stage_count=0;}
        else if(strcmp(key,"--stages")==0)ok=stages(v,&cfg)&&ok;
        else if(strcmp(key,"--channel-cutoff")==0)cfg.channel_cutoff=real(v,&ok);
        else if(strcmp(key,"--first-index")==0)first_index=number(v,UINT64_MAX,&ok);
        else if(strcmp(key,"--epoch")==0)first_epoch=(uint32_t)number(v,UINT32_MAX,&ok);
        else if(strcmp(key,"--generation")==0)generation=(uint32_t)number(v,UINT32_MAX,&ok);
        else if(strcmp(key,"--source-config-id")==0)cfg.acquisition_config_id=(uint32_t)number(v,UINT32_MAX,&ok);
        else if(strcmp(key,"--taps")==0)cfg.taps=(unsigned)number(v,129,&ok);
        else if(strcmp(key,"--center-hz")==0){
            if(centers>=SRI_GRAPH_CHANNELS)return fail("at most four selected channels");
            cfg.centers_hz[centers++]=real(v,&ok);
        }else if(strcmp(key,"--channel-format")==0){
            if(strcmp(v,"iq16")==0)cfg.channel_float_export=false;
            else if(strcmp(v,"f32")==0)cfg.channel_float_export=true;
            else ok=false;
        }else if(strcmp(key,"--channel-backend")==0){
            if(strcmp(v,"q15")==0)cfg.channel_backend=SRI_CHANNEL_Q15;
            else if(strcmp(v,"float")==0)cfg.channel_backend=SRI_CHANNEL_F32;
            else ok=false;
        }else if(strcmp(key,"--signal")==0)ok=sri_signal_parse(v,&signal)&&ok;
        else if(strcmp(key,"--window")==0){
            if(strcmp(v,"hann")==0)cfg.window=SRI_WINDOW_HANN;
            else if(strcmp(v,"rect")==0)cfg.window=SRI_WINDOW_RECT;
            else ok=false;
        }else if(strcmp(key,"--pre")==0)cfg.observer.pre_samples=(uint32_t)number(v,65536,&ok);
        else if(strcmp(key,"--post")==0)cfg.observer.post_samples=(uint32_t)number(v,65535,&ok);
        else if(strcmp(key,"--capture-capacity")==0)cfg.observer.capture_capacity=(uint32_t)number(v,65536,&ok);
        else if(strcmp(key,"--capture-slots")==0)cfg.observer.capture_slots=(uint8_t)number(v,4,&ok);
        else if(strcmp(key,"--trigger-ratio")==0)cfg.observer.threshold_ratio=real(v,&ok);
        else if(strcmp(key,"--trigger-floor")==0)cfg.observer.minimum_power=real(v,&ok);
        else if(strcmp(key,"--trigger-window")==0)cfg.observer.window_samples=(uint32_t)number(v,4096,&ok);
        else if(strcmp(key,"--attack")==0)cfg.observer.attack_windows=(uint32_t)number(v,65536,&ok);
        else if(strcmp(key,"--warmup-windows")==0)cfg.observer.warmup_windows=(uint32_t)number(v,65536,&ok);
        else if(strcmp(key,"--release-windows")==0)cfg.observer.release_windows=(uint32_t)number(v,65536,&ok);
        else if(strcmp(key,"--release-ratio")==0)cfg.observer.release_ratio=real(v,&ok);
        else if(strcmp(key,"--noise-alpha")==0)cfg.observer.noise_alpha=real(v,&ok);
        else if(strcmp(key,"--spectral-ratio")==0)cfg.observer.spectral_ratio=real(v,&ok);
        else if(strcmp(key,"--peak-persistence")==0)cfg.observer.peak_persistence=(uint32_t)number(v,65536,&ok);
        else if(strcmp(key,"--retrigger")==0){
            if(!strcmp(v,"ignore"))cfg.observer.retrigger=SRI_RETRIGGER_IGNORE;
            else if(!strcmp(v,"extend"))cfg.observer.retrigger=SRI_RETRIGGER_EXTEND;
            else ok=false;
        }
        else if(strcmp(key,"--holdoff")==0)cfg.observer.holdoff_samples=(uint32_t)number(v,10000000,&ok);
        else if(strcmp(key,"--export-budget")==0)budget=(uint32_t)number(v,1048576,&ok);
        else if(strcmp(key,"--stall-every")==0)stall_every=(uint32_t)number(v,1000000,&ok);
        else if(strcmp(key,"--stall-blocks")==0)stall_blocks=(uint32_t)number(v,1000000,&ok);
        else if(strcmp(key,"--gap-at")==0)gap_at=number(v,4000000,&ok);
        else if(strcmp(key,"--gap-size")==0)gap_size=number(v,4000000,&ok);
        else return fail("unknown option; run --help");
    }
    if(centers)cfg.channels=centers;
    if(!hop_explicit && cfg.hop_size>cfg.fft_size)cfg.hop_size=cfg.fft_size;
    cfg.stats_every_samples=cfg.sample_rate_hz;
    if(cfg.observer.pre_samples+cfg.observer.post_samples+1u>cfg.observer.capture_capacity)
        cfg.observer.capture_capacity=cfg.observer.pre_samples+cfg.observer.post_samples+1u;
    if(!ok||!output||!block||!total||!generation||!sri_graph_config_valid(&cfg))
        return fail("invalid configuration or missing --output");
    if(generated_input&&!input)return fail("--generated-input requires an input fixture");
    if(strcmp(memory,"sram")&&strcmp(memory,"hybrid")&&strcmp(memory,"psram"))return fail("invalid memory profile");
    if(input&&(!strcmp(input,output)||(report&&!strcmp(input,report))))return fail("input and output must differ");
    if(report&&!strcmp(report,output))return fail("report and record output must differ");
    FILE *in=NULL;
    if(input){
        in=fopen(input,"rb");if(!in)return fail("cannot open input");
        if(fseek(in,0,SEEK_END)!=0){fclose(in);return fail("input must be a finite regular IQ8 file");}
        long bytes=ftell(in);rewind(in);
        if(bytes<0||bytes%2||bytes/2>4000000){fclose(in);return fail("input bound is 4,000,000 complete IQ8 pairs");}
        uint64_t pairs=(uint64_t)bytes/2u;
        if(!samples_explicit)total=pairs;
        if(!total||total>pairs){fclose(in);return fail("requested sample count exceeds input");}
    }
    if(total>UINT64_MAX-first_index || gap_size>UINT64_MAX-first_index-total ||
       (gap_at && gap_at<total && first_epoch==UINT32_MAX)) {
        if(in)fclose(in);
        return fail("original sample index or epoch would overflow");
    }
    char default_report[4096];
    if(!report){int n=snprintf(default_report,sizeof(default_report),"%s.json",output);
        if(n<0||(size_t)n>=sizeof(default_report)){if(in)fclose(in);return fail("output name too long");}
        report=default_report;
    }
    host_sink hs;memset(&hs,0,sizeof(hs));hs.file=fopen(output,"wbx");
    if(!hs.file){if(in)fclose(in);return fail("cannot open output");}
    uint32_t event_size=16384,summary_size=8192,raw_size=strcmp(memory,"sram")==0?16384:32768;
    uint8_t *event=malloc(event_size),*summary=malloc(summary_size),*raw=malloc(raw_size);
    sri_graph *g=calloc(1,sizeof(*g));void *hb=NULL,*cb=NULL;
    size_t hn=sri_graph_hot_bytes(&cfg),cn=sri_graph_cold_bytes(&cfg);
    void *hot=allocate(hn,&hb),*cold=allocate(cn,&cb);
    size_t latency_capacity=(size_t)((total+block-1u)/block)+2u;
    double *latencies=malloc(latency_capacity*sizeof(double));
    bool admitted=event&&summary&&raw&&g&&hot&&cold&&latencies&&
        sri_export_init(&hs.transport,generation,event,event_size,summary,summary_size,raw,raw_size)&&
        sri_graph_init(g,&cfg,hot,hn,cold,cn,sink_record,&hs);
    if(!admitted){
        if(in) fclose(in);
        fclose(hs.file);free(event);free(summary);free(raw);free(g);
        free(hb);free(cb);free(latencies);return fail("allocation or graph admission refused");
    }
    uint64_t consumed=0,offset=0,blocks=0;uint32_t epoch=first_epoch;bool failed=false,gap_done=false;
    double source_us=0,processing_us=0,wall_start=now_us();
    size_t latency_count=0;
    while(consumed<total){
        unsigned count=(unsigned)((total-consumed)<block?(total-consumed):block);
        if(gap_at&&!gap_done&&consumed<gap_at&&consumed+count>gap_at)count=(unsigned)(gap_at-consumed);
        bool gap=gap_at&&!gap_done&&consumed==gap_at;
        if(gap){offset+=gap_size;epoch++;gap_done=true;}
        uint64_t index=first_index+consumed+offset;
        sri_iq8 samples[512];
        double start=now_us();
        if(in){
            if(fread(samples,sizeof(sri_iq8),count,in)!=count){failed=true;break;}
        }else sri_signal_generate(signal,seed,cfg.sample_rate_hz,index,samples,count);
        source_us+=now_us()-start;
        sri_sample_meta m={0};m.first_index=index;
        /* Imported raw has no authenticated acquisition clock. Generated time
         * is finite workload-relative time, never an absolute physical timestamp. */
        m.timestamp_us=(!in||generated_input)?((consumed+offset)*1000000u)/cfg.sample_rate_hz:0;
        m.generation=generation;m.epoch=epoch;m.config_id=g->config.config_id;
        m.sample_rate_hz=cfg.sample_rate_hz;m.count=(uint16_t)count;
        m.flags=(!in||generated_input)?SRI_FLAG_SYNTHETIC:SRI_FLAG_REPLAY;
        if(gap)m.flags|=SRI_FLAG_GAP_BEFORE;
        if(consumed+count==total)m.flags|=SRI_FLAG_END_EPOCH;
        start=now_us();bool processed=sri_graph_feed(g,&m,samples);double elapsed=now_us()-start;
        processing_us+=elapsed;if(latency_count<latency_capacity)latencies[latency_count++]=elapsed;
        if(!processed){failed=true;break;}
        consumed+=count;blocks++;
        bool stalled=stall_every && blocks%stall_every<stall_blocks;
        if(!stalled)(void)sri_export_pump(&hs.transport,budget,write_record,&hs);
        if(hs.write_failed){failed=true;break;}
    }
    if(in)fclose(in);
    bool finished=false;
    for(unsigned tries=0;tries<4096u&&!failed;tries++){
        finished=sri_graph_finish(g);
        (void)sri_export_pump(&hs.transport,65536,write_record,&hs);
        if(finished&&sri_export_empty(&hs.transport))break;
        if(hs.write_failed){failed=true;break;}
    }
    double wall_us=now_us()-wall_start;
    if(fflush(hs.file)!=0)failed=true;
    if(fclose(hs.file)!=0)failed=true;
    bool accounted=sri_export_accounting_valid(&hs.transport);
    bool drained=sri_export_empty(&hs.transport);
    qsort(latencies,latency_count,sizeof(double),compare_double);
    char graph_json[3072];size_t graph_n=sri_graph_stats_json(g,graph_json,sizeof(graph_json));
    FILE *rf=fopen(report,"wbx");if(!rf)failed=true;
    if(rf){
        fprintf(rf,"{\n\"schema\":\"sri-host-report/1\",\"classification\":\"HOST_EXECUTION\","
            "\"source_commit\":\"%s\",\"profile\":\"%s\",\"source_kind\":\"%s\","
            "\"sample_rate_hz\":%" PRIu32 ",\"input_samples\":%" PRIu64 ","
            "\"first_index\":\"%" PRIu64 "\",\"epoch\":%" PRIu32 ",\"generation\":%" PRIu32 ","
            "\"timestamp_class\":\"%s\","
            "\"processing_us\":{\"median\":%.9g,\"p95\":%.9g,\"p99\":%.9g,\"max\":%.9g,\"total\":%.9g},"
            "\"source_us\":%.9g,\"wall_us\":%.9g,\"graph\":%s,\n"
            "\"transport\":{\"classification\":\"deterministic_service_budget_not_USB_measurement\","
            "\"budget_bytes_per_block\":%" PRIu32 ",\"stall_every_blocks\":%" PRIu32 ","
            "\"stall_blocks\":%" PRIu32 ",\"delivered_bytes\":%" PRIu64 ",\"accounting_valid\":%s,\"lanes\":[",
            SRI_SOURCE_COMMIT,sri_profile_name(profile),(!input||generated_input)?"GENERATED":"ARCHIVED_REPLAY",
            cfg.sample_rate_hz,consumed,first_index,first_epoch,generation,
            (!input||generated_input)?"nominal-workload-relative":"unknown-zero",
            quantile(latencies,latency_count,.5),
            quantile(latencies,latency_count,.95),quantile(latencies,latency_count,.99),
            quantile(latencies,latency_count,1),processing_us,source_us,wall_us,graph_n?graph_json:"{}",
            budget,stall_every,stall_blocks,hs.bytes_written,accounted?"true":"false");
        for(unsigned lane=0;lane<SRI_LANE_COUNT;lane++){
            const sri_export_ring *r=&hs.transport.lanes[lane];
            fprintf(rf,"%s{\"lane\":%u,\"capacity_bytes\":%" PRIu32 ","
                "\"offered_records\":%" PRIu64 ",\"enqueued_records\":%" PRIu64 ","
                "\"refused_records\":%" PRIu64 ",\"refused_bytes\":%" PRIu64 ","
                "\"delivered_records\":%" PRIu64 ",\"delivered_bytes\":%" PRIu64 ","
                "\"high_water_bytes\":%" PRIu32 ",\"pending_bytes\":%" PRIu32 "}",
                lane?",":"",lane,r->capacity,r->producer.offered_records,r->producer.enqueued_records,
                r->producer.refused_records,r->producer.refused_bytes,r->consumer.accepted_records,
                r->consumer.accepted_bytes,r->producer.high_water_bytes,sri_export_occupancy(&hs.transport,(sri_lane)lane));
        }
        fprintf(rf,"]},\"memory\":{\"placement_label\":\"%s_HOST_RAM_ONLY\","
            "\"hot_workspace_bytes\":%zu,\"cold_retention_bytes\":%zu,\"graph_state_bytes\":%zu},"
            "\"status\":\"%s\",\"physical_execution\":\"NOT_RUN\"}\n",
            memory,hn,cn,sizeof(*g),(!failed&&finished&&accounted&&drained)?"PASS":"FAIL");
        if(fclose(rf)!=0)failed=true;
    }
    printf("SRI host %s: %" PRIu64 " input samples; %" PRIu64 " framed bytes; %.3f ms processing; no target timing\n",
        (!failed&&finished&&accounted&&drained)?"PASS":"FAIL",consumed,hs.bytes_written,processing_us/1000.0);
    free(event);free(summary);free(raw);free(hb);free(cb);free(latencies);free(g);
    return (!failed&&finished&&accounted&&drained)?0:1;
}
